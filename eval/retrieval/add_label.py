import json
import sys
from pathlib import Path

PATH = Path(__file__).parent / "heldout.jsonl"

# usage: add_label.py QUERY_ID DOC_ID CHUNK_INDEX [CHUNK_INDEX ...]
query_id, doc_id, *chunks = sys.argv[1:]
rows = [json.loads(l) for l in PATH.read_text().splitlines() if l.strip()]
row = next(r for r in rows if r["id"] == query_id)

for chunk in chunks:
    label = {"doc_id": doc_id, "chunk_index": int(chunk)}
    if label not in row["relevant"]:
        row["relevant"].append(label)

PATH.write_text("".join(json.dumps(r) + "\n" for r in rows))
print(query_id, row["relevant"])