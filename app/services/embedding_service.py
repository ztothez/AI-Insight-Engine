from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text
from app.db.models import CodeEmbedding
from dotenv import load_dotenv
from functools import lru_cache
import os

load_dotenv()

# e5-large-instruct allows 512 tokens; ~3 chars/token for code keeps us safe.
_EMBED_MAX_CHARS = 1400
_EMBED_MAX_SLICES = 3
_EMBED_MODEL_NAME = os.getenv("EMBED_MODEL", "intfloat/multilingual-e5-large-instruct")


@lru_cache(maxsize=1)
def _get_local_embedder():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(_EMBED_MODEL_NAME)


def _slices_for_embedding(text: str) -> list[str]:
    """Split long text so each slice fits the embedding model token limit."""
    text = text.strip()
    if not text:
        return [""]
    if len(text) <= _EMBED_MAX_CHARS:
        return [text]

    if len(text) <= _EMBED_MAX_CHARS * _EMBED_MAX_SLICES:
        slices = []
        start = 0
        while start < len(text) and len(slices) < _EMBED_MAX_SLICES:
            slices.append(text[start : start + _EMBED_MAX_CHARS])
            start += _EMBED_MAX_CHARS
        return slices

    mid = max(0, len(text) // 2 - _EMBED_MAX_CHARS // 2)
    return [
        text[:_EMBED_MAX_CHARS],
        text[mid : mid + _EMBED_MAX_CHARS],
        text[-_EMBED_MAX_CHARS:],
    ]


def _average_vectors(vectors: list[list[float]]) -> list[float]:
    if len(vectors) == 1:
        return vectors[0]
    dim = len(vectors[0])
    return [sum(v[i] for v in vectors) / len(vectors) for i in range(dim)]


def get_embedding(text: str) -> list[float]:
    # Function logic: convert text into the vector format used for similarity search.
    # Uses local intfloat/multilingual-e5-large-instruct to match the 1024-dim pgvector index.
    model = _get_local_embedder()
    slices = _slices_for_embedding(text)
    encoded = model.encode(slices, normalize_embeddings=True)
    vectors = [vec.tolist() for vec in encoded]
    return _average_vectors(vectors)


async def store_embedding(text: str, doc_id: str, chunk_index: int, db: AsyncSession) -> CodeEmbedding:
    # Function logic: embed one chunk and persist its source identity.
    embedding_vector = get_embedding(text)
    code_embedding = CodeEmbedding(
        text=text,
        embedding=embedding_vector,
        doc_id=doc_id,
        chunk_index=chunk_index
    )
    db.add(code_embedding)
    await db.commit()
    await db.refresh(code_embedding)
    return code_embedding

async def ingest_document(text: str, doc_id: str, db: AsyncSession) -> list[CodeEmbedding]:
    # STEP 1: Split a reference document into searchable sections.
    from app.services.chunker_service import chunk_text
    chunks = chunk_text(text)
    embeddings = []
    # STEP 2: Store each section with its document and position metadata.
    for idx, chunk in enumerate(chunks):
        embedding = await store_embedding(chunk, doc_id, idx, db)
        embeddings.append(embedding)
    return embeddings

async def retrieve(
    query: str,
    db: AsyncSession,
    top_k: int = 5,
    diversify: bool = True,
) -> list[CodeEmbedding]:
    # STEP 1: Embed the submitted code with E5 query instruction for cross-modal
    # code-to-prose retrieval across security, threat-modeling, and clean-code books.
    instruct_query = (
        "Instruct: Given a code snippet, retrieve relevant security, threat modeling, "
        "and clean code engineering passages\nQuery: " + query
    )
    query_vector = get_embedding(instruct_query)
    # STEP 2: Fetch top candidates and diversify across reference books (doc_id)
    # so one reference does not crowd out other relevant security/clean-code books.
    result = await db.execute(
        select(CodeEmbedding)
        .order_by(CodeEmbedding.embedding.op("<=>")(query_vector))
        .limit(top_k * 20)
    )
    candidates = result.scalars().all()
    if not diversify:
        return list(candidates[:top_k])
    selected: list[CodeEmbedding] = []
    seen_docs: set[str] = set()
    remainder: list[CodeEmbedding] = []
    for chunk in candidates:
        if chunk.doc_id not in seen_docs and len(selected) < top_k:
            selected.append(chunk)
            seen_docs.add(chunk.doc_id)
        else:
            remainder.append(chunk)
    for chunk in remainder:
        if len(selected) >= top_k:
            break
        selected.append(chunk)
    return selected
