"""
Self-retrieval sanity check.

Idea: if we search with a chunk's own text, that exact (doc_id, chunk_index)
should come back at rank 1. If it does not, the issue is the embedding/query
pipeline, ID mapping, or retrieval logic rather than query difficulty.

Run (with Postgres container running on DB_PORT_HOST=5433):
    PYTHONPATH=. DB_PORT_CONTAINER=5433 ./venv/bin/python scripts/sanity_self_retrieval.py
"""
import asyncio
import statistics
from typing import Callable

from sqlalchemy import text

from app.db.database import async_session
from app.services.embedding_service import retrieve

N_SAMPLES = 20
K = 10
SEED = 0.42  # PostgreSQL setseed value, must be in [-1, 1]


async def load_chunks(db, n: int) -> list[tuple[str, int, str]]:
    """Return n repeatable random (doc_id, chunk_index, text) rows."""
    await db.execute(text("SELECT setseed(:seed)"), {"seed": SEED})
    rows = await db.execute(
        text(
            "SELECT doc_id, chunk_index, text "
            "FROM code_embeddings "
            "ORDER BY random() "
            "LIMIT :n"
        ),
        {"n": n},
    )
    return [(r.doc_id, r.chunk_index, r.text) for r in rows.fetchall()]


async def duplicate_count(db, doc_id: str, chunk_index: int, chunk_text: str) -> int:
    """Count other rows with identical chunk text (e.g. repeated headers/TOC)."""
    res = await db.execute(
        text(
            "SELECT count(*) FROM code_embeddings "
            "WHERE text = :t AND NOT (doc_id = :d AND chunk_index = :c)"
        ),
        {"t": chunk_text, "d": doc_id, "c": chunk_index},
    )
    return int(res.scalar_one())


async def run_variant(
    db,
    samples: list[tuple[str, int, str]],
    variant_name: str,
    make_query: Callable[[str], str],
    diversify: bool = True,
) -> None:
    ranks: list[int | None] = []
    print(f"\n=== {variant_name} ===")

    for doc_id, chunk_index, chunk_text in samples:
        target = (doc_id, chunk_index)
        results = await retrieve(make_query(chunk_text), db, top_k=K, diversify=diversify)
        retrieved = [(r.doc_id, r.chunk_index) for r in results]

        rank = retrieved.index(target) + 1 if target in retrieved else None
        ranks.append(rank)
        if rank != 1:
            dups = await duplicate_count(db, doc_id, chunk_index, chunk_text)
            print(
                f"  miss target={target} rank={rank} dup_copies={dups} "
                f"top3={retrieved[:3]}"
            )

    at1 = sum(1 for r in ranks if r == 1)
    at5 = sum(1 for r in ranks if r is not None and r <= 5)
    at10 = sum(1 for r in ranks if r is not None and r <= K)
    mrr = statistics.mean((1.0 / r) if r is not None else 0.0 for r in ranks)
    print(
        f"@1: {at1}/{len(ranks)}   @5: {at5}/{len(ranks)}   "
        f"@{K}: {at10}/{len(ranks)}   MRR@{K}: {mrr:.2f}"
    )


async def main() -> None:
    async with async_session() as db:
        samples = await load_chunks(db, N_SAMPLES)
        if not samples:
            print("No rows found in code_embeddings.")
            return

        await run_variant(db, samples, "Variant A: full text (diversify=True)", lambda t: t, diversify=True)
        await run_variant(db, samples, "Variant B: first 200 chars (diversify=True)", lambda t: t[:200], diversify=True)
        await run_variant(db, samples, "Variant C: full text (diversify=False)", lambda t: t, diversify=False)
        await run_variant(db, samples, "Variant C2: first 200 chars (diversify=False)", lambda t: t[:200], diversify=False)


if __name__ == "__main__":
    asyncio.run(main())
