Chunk = tuple[str, int]  # (doc_id, chunk_index)


def recall_at_k(retrieved: list[Chunk], relevant: set[Chunk], k: int) -> float:
    """Share of the relevant chunks that appear in the first k results."""
    if not relevant:
        raise ValueError("relevant cannot be empty")
    count = sum(1 for chunk in retrieved[:k] if chunk in relevant)
    return count / len(relevant)


def reciprocal_rank(retrieved: list[Chunk], relevant: set[Chunk]) -> float:
    """1 / rank of the first relevant result, or 0.0 if there is none."""
    for rank, chunk in enumerate(retrieved, start=1):
        if chunk in relevant:
            return 1.0 / rank
    return 0.0