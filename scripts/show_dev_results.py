# scripts/show_dev_results.py
import asyncio
import json

from app.db.database import async_session
from app.services.embedding_service import retrieve


async def main() -> None:
    async with async_session() as db:
        with open("eval/retrieval/dev_queries.jsonl") as f:
            rows = [json.loads(line) for line in f if line.strip()]

        for row in rows:
            for diversify in (True, False):
                results = await retrieve(row["query"], db, top_k=5, diversify=diversify)
                preview_q = row["query"].replace("\n", " ")[:100]
                print(f"\n{row['id']} diversify={diversify}: {preview_q}")
                for rank, r in enumerate(results, 1):
                    snippet = r.text[:150].replace("\n", " ")
                    print(f"  {rank}. {r.doc_id} [{r.chunk_index}]: {snippet}")


if __name__ == "__main__":
    asyncio.run(main())
