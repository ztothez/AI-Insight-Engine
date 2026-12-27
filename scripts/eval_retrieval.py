import argparse
import asyncio
import json
import subprocess
from pathlib import Path

from sqlalchemy import func, select

from app.db.database import async_session
from app.db.models import CodeEmbedding
from app.services.embedding_service import _EMBED_MODEL_NAME, retrieve
from app.services.query_rewrite import PROMPT_VERSION, looks_like_code, rewrite_query
from eval.retrieval.metrics import recall_at_k, reciprocal_rank

HELDOUT = Path("eval/retrieval/heldout.jsonl")
OUTPUT = Path("eval/retrieval/results/baseline.json")
ROUTED_OUTPUT = Path("eval/retrieval/results/routed_v2.json")
KS = (1, 3, 5)


async def evaluate_query(row, db, routed: bool = False) -> dict:
    relevant = {(c["doc_id"], c["chunk_index"]) for c in row["relevant"]}
    raw_query = row["query"]
    if routed and looks_like_code(raw_query):
        query_text = rewrite_query(raw_query) + "\n" + raw_query
        diversify = True
    elif routed:
        query_text = raw_query
        diversify = False
    else:
        query_text = raw_query
        diversify = True

    scores = {"id": row["id"]}
    for k in KS:
        results = await retrieve(query_text, db, top_k=k, diversify=diversify)
        retrieved = [(r.doc_id, r.chunk_index) for r in results]
        scores[f"recall@{k}"] = recall_at_k(retrieved, relevant, k)
        scores[f"hit@{k}"] = 1.0 if any(r in relevant for r in retrieved) else 0.0
    scores["rr"] = reciprocal_rank(retrieved, relevant)
    return scores


async def main(output: Path = OUTPUT, routed: bool = False):
    rows = [json.loads(l) for l in HELDOUT.read_text().splitlines() if l.strip()]
    async with async_session() as db:
        corpus = await db.scalar(select(func.count()).select_from(CodeEmbedding))
        per_query = [await evaluate_query(row, db, routed=routed) for row in rows]

    means = {}
    for key in per_query[0].keys():
        if key != "id":
            means[key] = sum(q[key] for q in per_query) / len(per_query)

    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    report = {
        "model": _EMBED_MODEL_NAME,
        "mode": "routed" if routed else "baseline",
        "corpus_rows": corpus,
        "commit": commit,
        "queries": len(rows),
        "means": means,
        "per_query": per_query,
    }
    if routed:
        report["prompt_version"] = PROMPT_VERSION
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(means, indent=2))
    return means


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run held-out retrieval benchmark.")
    parser.add_argument(
        "--routed",
        action="store_true",
        help="Use routed mode (rewrite+code with diversify=True for code, diversify=False for prose).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Output JSON path (defaults to baseline.json or routed_v2.json).",
    )
    args = parser.parse_args()
    out_path = args.output or (ROUTED_OUTPUT if args.routed else OUTPUT)
    asyncio.run(main(output=out_path, routed=args.routed))
