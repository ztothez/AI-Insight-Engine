import asyncio
import json
import os
from pathlib import Path

import pytest

BASELINE = Path("eval/retrieval/results/baseline.json")


@pytest.mark.retrieval_benchmark
@pytest.mark.skipif(
    os.getenv("RUN_RETRIEVAL_BENCHMARK") != "1",
    reason="Retrieval benchmark is disabled",
)
def test_retrieval_has_not_regressed(tmp_path):
    from scripts.eval_retrieval import main  # imported here to keep CI light

    means = asyncio.run(main(tmp_path / "current.json"))
    baseline = json.loads(BASELINE.read_text())["means"]

    assert means["hit@5"] >= baseline["hit@5"], "Hit@5 has regressed"
    assert means["rr"] >= baseline["rr"], "Reciprocal Rank has regressed"