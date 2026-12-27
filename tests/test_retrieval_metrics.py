from eval.retrieval.metrics import recall_at_k, reciprocal_rank

A, B, C, D = ("x", 1), ("x", 2), ("x", 3), ("x", 4)


def test_recall_counts_only_top_k():
    assert recall_at_k([A, B, C], {A, C}, k=2) == 0.5


def test_reciprocal_rank_uses_first_match():
    assert reciprocal_rank([D, B, A], {A, B}) == 1 / 2


def test_reciprocal_rank_no_relevant():
    assert reciprocal_rank([A, B, C], {D}) == 0.0