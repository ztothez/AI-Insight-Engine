import asyncio
import json
from pathlib import Path

from app.db.database import async_session
from app.services.embedding_service import retrieve

PATH = Path(__file__).parent / "heldout.jsonl"


async def main():
    rows = [json.loads(l) for l in PATH.read_text().splitlines() if l.strip()]
    async with async_session() as db:
        for row in rows:
            labelled = {(c["doc_id"], c["chunk_index"]) for c in row["relevant"]}
            results = await retrieve(row["query"], db, top_k=5)
            print(f"\n=== {row['id']}")
            for rank, chunk in enumerate(results, start=1):
                key = (chunk.doc_id, chunk.chunk_index)
                mark = "LABELLED" if key in labelled else "judge"
                preview = " ".join(chunk.text.split())[:200]
                print(f"{rank}. [{mark}] {chunk.doc_id} {chunk.chunk_index}: {preview}")

asyncio.run(main())