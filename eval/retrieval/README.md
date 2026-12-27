# Held-out retrieval benchmark

Measures retrieval only, with no LLM generation. Separate from the 18-case dev/regression suite.
Do not tune the retriever against these queries.

## Baseline

Model: intfloat/multilingual-e5-large-instruct, multi-book diversification, 20,874 chunks, 10 queries.

| Metric | @1 | @3 | @5 |
|---|---|---|---|
| Recall | 0.00 | 0.05 | 0.05 |
| Hit rate | 0.00 | 0.10 | 0.10 |

MRR (top 5): 0.05

## Limits

- Small set: one query moves the hit rate by 0.10.
- Labels are not exhaustive; unjudged chunks count as misses.

## Run

    PYTHONPATH=. python scripts/eval_retrieval.py
    RUN_RETRIEVAL_BENCHMARK=1 pytest tests/test_retrieval_benchmark.py

Both need the populated database and matching DB_HOST / DB_PORT_CONTAINER values.
The script overwrites results/baseline.json.
