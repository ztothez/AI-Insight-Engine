# Held-out retrieval benchmark

Measures retrieval only, with no LLM generation. Separate from the 18-case dev/regression suite.
Do not tune the retriever against these queries.

## Baseline

Model: `intfloat/multilingual-e5-large-instruct`, multi-book diversification, 20,874 chunks, 10 code-snippet queries (`heldout.jsonl`, saved in `results/baseline.json`).

| Metric | @1 | @3 | @5 |
|---|---|---|---|
| Recall | 0.00 | 0.05 | 0.05 |
| Hit rate | 0.00 | 0.10 | 0.10 |

MRR (top 5): `0.05`

## Diagnosis and experiment summary

To diagnose the low baseline without tuning on the held-out set, we ran three checks:

| Experiment | Dataset | Metric summary | Outcome |
|---|---|---|---|
| Self-retrieval sanity check (`scripts/sanity_self_retrieval.py`) | 20 random chunks (`seed=0.42`) | Full text `@1`: 20/20 (MRR@10 1.00); first 200 chars `@1`: 19/20 (MRR@10 0.97) | Pipeline, embeddings, and `(doc_id, chunk_index)` mapping are sound |
| Dev set (`scripts/score_dev.py`, `dev_queries.jsonl`) | 14 prose + 10 code queries | Baseline (`filter_on`): prose Hit@5 1.00 / Recall@5 0.66, code Hit@5 0.30 / Recall@5 0.07. Routed (`v2-question` rewrite+code for code, `diversify=False` for prose): prose Hit@5 1.00 / Recall@5 0.90, code Hit@5 0.80 / Recall@5 0.31 (MRR@5 0.43) | Query style (code vs. prose) drives misses on dev; 0.40 strict recall bar not met |
| Held-out v1 `--routed` (`results/routed_v2.json`) | 10 held-out code queries (unchanged) | Recall@1 0.00, Recall@3 0.025, Recall@5 0.025, Hit@5 0.10, MRR@5 0.05 | Negative result: did not improve over baseline on independent labels |

Because the held-out run did not improve over baseline, query rewriting (`app/services/query_rewrite.py`) is **not** wired into `app/services/llm_service.py`.

## Limitations

- **Small held-out set:** 10 queries means one query moves Hit@5 by 0.10 and Recall@5 by a fraction of one query.
- **Dev label pooling bias:** Dev labels were pooled from the vector retriever's prose-twin outputs, so chunks labeled on the dev set are retrievable by construction. Dev metrics are for comparing variants only, not for comparing against held-out scores.
- **Non-exhaustive labels:** Unjudged relevant chunks in the 20,874-chunk corpus count as misses.
- **Held-out v1 status:** `heldout.jsonl` has now been evaluated against `--routed` and should be treated as used. Future evaluation requires a larger, independently labeled `heldout_v2` (~30 queries, including uncovered topics) before revisiting hybrid (keyword + vector) retrieval.

## Run

    PYTHONPATH=. python scripts/eval_retrieval.py
    PYTHONPATH=. python scripts/eval_retrieval.py --routed
    PYTHONPATH=. python scripts/sanity_self_retrieval.py
    PYTHONPATH=. python scripts/score_dev.py
    RUN_RETRIEVAL_BENCHMARK=1 pytest tests/test_retrieval_benchmark.py

All scripts need the populated database and matching `DB_HOST` / `DB_PORT_CONTAINER` values (`DB_PORT_CONTAINER=5433` when running on the host against the local Docker container).
`eval_retrieval.py` writes to `results/baseline.json` by default, or `results/routed_v2.json` with `--routed`.
