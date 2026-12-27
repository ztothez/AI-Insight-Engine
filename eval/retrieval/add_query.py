import json
import sys
from pathlib import Path

PATH = Path(__file__).parent / "heldout.jsonl"

def main():
    query_id, snippet_file = sys.argv[1], sys.argv[2]
    rows = [json.loads(l) for l in PATH.read_text().splitlines() if l.strip()]

    snippet = Path(snippet_file).read_text()

    if any(row["id"] == query_id for row in rows):
        sys.exit("Query ID already exists")

    rows.append({
        "id": query_id,
        "query": snippet,
        "relevant": []
    })
    PATH.write_text("\n".join(json.dumps(row) for row in rows) + "\n")

main()