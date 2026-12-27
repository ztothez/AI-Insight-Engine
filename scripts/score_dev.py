# scripts/score_dev.py
"""
Score retrieval variants on the dev set (eval/retrieval/dev_queries.jsonl + dev_labels.jsonl),
reporting prose queries and code queries separately, plus per-query best ranks for code queries.

Run (with Postgres container running on DB_PORT_HOST=5433):
    PYTHONPATH=. DB_PORT_CONTAINER=5433 ./venv/bin/python scripts/score_dev.py
"""
import asyncio
import json
import statistics

from app.db.database import async_session
from app.services.embedding_service import retrieve
from app.services.query_rewrite import PROMPT_VERSION, looks_like_code, rewrite_query

K = 5
CODE_IDS = {"d06", "d07", "d08", "d09", "d10", "d15", "d16", "d17", "d18", "d19"}


def load(path: str) -> list[dict]:
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def to_key(r) -> tuple[str, int]:
    return (r.doc_id, r.chunk_index)


def strict_match(got: tuple[str, int], label: dict) -> bool:
    return got == (label["doc_id"], label["chunk_index"])


def loose_match(got: tuple[str, int], label: dict) -> bool:
    return got[0] == label["doc_id"] and abs(got[1] - label["chunk_index"]) <= 2


def best_rank(results: list[tuple[str, int]], labels: list[dict], match) -> int | None:
    for rank, res in enumerate(results, 1):
        if any(match(res, lbl) for lbl in labels):
            return rank
    return None


def score(results: list[tuple[str, int]], labels: list[dict], match) -> tuple[float, float, float]:
    """Return (hit, recall, rr) for one query."""
    matched_labels = sum(
        1 for lbl in labels if any(match(res, lbl) for res in results)
    )
    hit = 1.0 if matched_labels > 0 else 0.0
    recall = matched_labels / len(labels)
    rank = best_rank(results, labels, match)
    rr = (1.0 / rank) if rank is not None else 0.0
    return hit, recall, rr


def q_rewrite(q: str) -> str:
    return rewrite_query(q) if looks_like_code(q) else q


def q_both(q: str) -> str:
    return (rewrite_query(q) + "\n" + q) if looks_like_code(q) else q


def routed(q: str, db):
    if looks_like_code(q):
        return retrieve(q_both(q), db, top_k=K, diversify=True)
    return retrieve(q, db, top_k=K, diversify=False)


VARIANTS = {
    "filter_on": lambda q, db: retrieve(q, db, top_k=K, diversify=True),
    "filter_off": lambda q, db: retrieve(q, db, top_k=K, diversify=False),
    "rewrite+code": lambda q, db: retrieve(q_both(q), db, top_k=K, diversify=True),
    "routed": routed,
}


async def main() -> None:
    queries = {r["id"]: r["query"] for r in load("eval/retrieval/dev_queries.jsonl")}
    labels = {r["id"]: r["relevant"] for r in load("eval/retrieval/dev_labels.jsonl")}

    async with async_session() as db:
        cached: dict[str, dict[str, list[tuple[str, int]]]] = {}
        for name, fn in VARIANTS.items():
            cached[name] = {}
            for qid, q in queries.items():
                if not labels.get(qid):
                    continue
                results = await fn(q, db)
                cached[name][qid] = [to_key(r) for r in results]

    print(f"Prompt version: {PROMPT_VERSION}")
    print(
        f"{'Variant':<12} {'Match':<7} {'Group':<6} {'N':>2}  "
        f"{'Hit@5':>6}  {'Recall@5':>8}  {'MRR@5':>6}"
    )
    print("-" * 58)
    for name in VARIANTS:
        for match_name, match in (("strict", strict_match), ("loose", loose_match)):
            for group_name, pred in (
                ("prose", lambda qid: qid not in CODE_IDS),
                ("code", lambda qid: qid in CODE_IDS),
            ):
                rows = [
                    score(cached[name][qid], labels[qid], match)
                    for qid in queries
                    if labels.get(qid) and pred(qid)
                ]
                mean_hit = statistics.mean(r[0] for r in rows)
                mean_rec = statistics.mean(r[1] for r in rows)
                mean_rr = statistics.mean(r[2] for r in rows)
                print(
                    f"{name:<12} {match_name:<7} {group_name:<6} {len(rows):>2}  "
                    f"{mean_hit:>6.2f}  {mean_rec:>8.2f}  {mean_rr:>6.2f}"
                )

    print("\nPer-query best strict rank (code queries):")
    header = f"{'ID':<5} " + " ".join(f"{v:<12}" for v in VARIANTS)
    print(header)
    print("-" * len(header))
    code_qids = [qid for qid in queries if qid in CODE_IDS and labels.get(qid)]
    for qid in code_qids:
        ranks = []
        for name in VARIANTS:
            r = best_rank(cached[name][qid], labels[qid], strict_match)
            ranks.append(str(r) if r is not None else "-")
        print(f"{qid:<5} " + " ".join(f"{val:<12}" for val in ranks))

    print("\nRewrites for code queries that missed (strict) in routed:")
    for qid in code_qids:
        r = best_rank(cached["routed"][qid], labels[qid], strict_match)
        if r is None:
            print(f"  {qid}: {rewrite_query(queries[qid])}")


if __name__ == "__main__":
    asyncio.run(main())
