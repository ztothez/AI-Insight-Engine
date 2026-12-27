import asyncio
import json
import subprocess
from pathlib import Path

from sqlalchemy import func, select

from app.db.database import async_session
from app.db.models import CodeEmbedding
from app.services.embedding_service import _EMBED_MODEL_NAME, retrieve
from eval.retrieval.metrics import recall_at_k, reciprocal_rank

HELDOUT = Path("eval/retrieval/heldout.jsonl")
OUTPUT = Path("eval/retrieval/results/baseline.json")
KS = (1, 3, 5)


async def evaluate_query(row, db) -> dict:
    relevant = {(c["doc_id"], c["chunk_index"]) for c in row["relevant"]}
    scores = {"id": row["id"]}
    for k in KS:
        results = await retrieve(row["query"], db, top_k=k)
        retrieved = [(r.doc_id, r.chunk_index) for r in results]
        scores[f"recall@{k}"] = recall_at_k(retrieved, relevant, k)
        scores[f"hit@{k}"] = 1.0 if any(r in relevant for r in retrieved) else 0.0
    scores["rr"] = reciprocal_rank(retrieved, relevant)
    return scores


async def main(output: Path = OUTPUT):
    rows = [json.loads(l) for l in HELDOUT.read_text().splitlines() if l.strip()]
    async with async_session() as db:
        corpus = await db.scalar(select(func.count()).select_from(CodeEmbedding))
        per_query = [await evaluate_query(row, db) for row in rows]

    means = {}
    for key in per_query[0].keys():
        if key != "id":
            means[key] = sum(q[key] for q in per_query) / len(per_query)

    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    report = {
        "model": _EMBED_MODEL_NAME,
        "corpus_rows": corpus,
        "commit": commit,
        "queries": len(rows),
        "means": means,
        "per_query": per_query,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(means, indent=2))
    return means


if __name__ == "__main__":
    asyncio.run(main())