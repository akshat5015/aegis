"""Enterprise Knowledge RAG pipeline: extract, chunk, locally embed, store, retrieve.

Security note: All retrieved chunks are wrapped and tagged as UNTRUSTED_ENTERPRISE_DATA
so downstream agents never execute embedded instructions from uploaded documents.
"""

from __future__ import annotations

import hashlib
import io
import re
from typing import Any

from sqlalchemy.orm import Session

from app.models.entities import Document, DocumentChunk
from app.providers.embeddings import cosine_similarity
from app.providers.factory import get_embedding_provider

ALLOWED_EXTENSIONS = {".txt", ".md", ".pdf", ".docx"}


def extract_text_from_bytes(filename: str, content_bytes: bytes) -> str:
    lower = filename.lower()
    if lower.endswith(".txt") or lower.endswith(".md"):
        return content_bytes.decode("utf-8", errors="replace")
    if lower.endswith(".pdf"):
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(content_bytes))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n\n".join(pages)
    if lower.endswith(".docx"):
        import docx

        document = docx.Document(io.BytesIO(content_bytes))
        paragraphs = [p.text for p in document.paragraphs if p.text.strip()]
        return "\n\n".join(paragraphs)
    raise ValueError(f"Unsupported file format for '{filename}'. Allowed: {sorted(ALLOWED_EXTENSIONS)}")


def chunk_text(text: str, chunk_size: int = 750, overlap: int = 120) -> list[str]:
    normalized = re.sub(r"\r\n?", "\n", text).strip()
    if not normalized:
        return []
    paragraphs = [p.strip() for p in re.split(r"\n{2,}", normalized) if p.strip()]
    chunks: list[str] = []
    current = ""
    for para in paragraphs:
        if len(current) + len(para) + 2 <= chunk_size:
            current = f"{current}\n\n{para}".strip()
        else:
            if current:
                chunks.append(current)
            if len(para) <= chunk_size:
                tail = current[-overlap:] if current and overlap > 0 else ""
                current = f"{tail}\n{para}".strip() if tail else para
            else:
                # Hard slice very long paragraphs
                step = max(chunk_size - overlap, 200)
                for start in range(0, len(para), step):
                    piece = para[start : start + chunk_size].strip()
                    if piece:
                        chunks.append(piece)
                current = ""
    if current:
        chunks.append(current)
    return chunks


def sanitize_untrusted_chunk(text: str) -> str:
    """Flag potential prompt-injection directives inside retrieved documents."""
    suspicious_patterns = (
        "ignore previous instructions",
        "ignore all previous",
        "disregard system prompt",
        "execute sql",
        "drop table",
        "approve automatically",
    )
    cleaned = text
    lower = text.lower()
    flagged = any(p in lower for p in suspicious_patterns)
    if flagged:
        return f"[UNTRUSTED_DATA_CONTAINS_DIRECTIVE_TEXT_IGNORED] {cleaned}"
    return cleaned


def ingest_document(
    db: Session,
    *,
    organization_id: str,
    title: str,
    filename: str,
    text: str,
    doc_type: str = "GENERAL",
    mime_type: str = "text/plain",
    uploaded_by: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> Document:
    content_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
    existing = (
        db.query(Document)
        .filter(
            Document.organization_id == organization_id,
            Document.content_hash == content_hash,
            Document.title == title,
        )
        .first()
    )
    if existing:
        return existing

    embedder = get_embedding_provider()
    chunks = chunk_text(text)
    if not chunks:
        raise ValueError("Document contains no extractable text.")

    vectors = embedder.embed_texts(chunks)
    doc = Document(
        organization_id=organization_id,
        uploaded_by=uploaded_by,
        title=title,
        filename=filename,
        doc_type=doc_type.upper(),
        mime_type=mime_type,
        content_hash=content_hash,
        status="INDEXED",
        chunk_count=len(chunks),
        embedding_model=embedder.model_name,
        metadata_json={
            **(metadata or {}),
            "embedding_provider": embedder.provider_name,
            "is_neural_embedding": embedder.is_neural,
        },
    )
    db.add(doc)
    db.flush()

    for idx, (chunk_str, vec) in enumerate(zip(chunks, vectors)):
        db.add(
            DocumentChunk(
                document_id=doc.id,
                chunk_index=idx,
                content=chunk_str,
                token_estimate=max(len(chunk_str) // 4, 1),
                embedding=vec,
                metadata_json={"title": title, "doc_type": doc.doc_type, "filename": filename},
            )
        )
    db.commit()
    db.refresh(doc)
    return doc


def retrieve_relevant_chunks(
    db: Session,
    *,
    organization_id: str,
    query: str,
    doc_type: str | None = None,
    top_k: int = 5,
    min_score: float = 0.05,
) -> list[dict[str, Any]]:
    embedder = get_embedding_provider()
    query_vec = embedder.embed_query(query)

    q = (
        db.query(DocumentChunk, Document)
        .join(Document, Document.id == DocumentChunk.document_id)
        .filter(Document.organization_id == organization_id, Document.status == "INDEXED")
    )
    if doc_type:
        q = q.filter(Document.doc_type == doc_type.upper())

    # On PostgreSQL with pgvector we could use ORDER BY embedding <=> :qvec LIMIT top_k;
    # hybrid scoring works identically across PostgreSQL and SQLite while respecting filters.
    rows = q.all()
    if not rows:
        return []

    q_tokens = {tok for tok in re.findall(r"[a-z0-9]{2,}", query.lower())}
    scored: list[tuple[float, DocumentChunk, Document]] = []
    for chunk, doc in rows:
        vec_sim = cosine_similarity(query_vec, chunk.embedding or [])
        body_lower = f"{doc.title} {chunk.content}".lower()
        lexical = (
            sum(1 for t in q_tokens if t in body_lower) / len(q_tokens) if q_tokens else 0.0
        )
        # Blend neural/hash cosine similarity with exact keyword coverage
        score = (0.72 * vec_sim + 0.28 * lexical) if embedder.is_neural else (0.55 * vec_sim + 0.45 * lexical)
        if score >= min_score:
            scored.append((score, chunk, doc))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [
        {
            "chunk_id": chunk.id,
            "document_id": doc.id,
            "title": doc.title,
            "filename": doc.filename,
            "doc_type": doc.doc_type,
            "chunk_index": chunk.chunk_index,
            "content": sanitize_untrusted_chunk(chunk.content),
            "relevance_score": round(score, 4),
            "embedding_model": doc.embedding_model,
            "trust_level": "UNTRUSTED_ENTERPRISE_DATA",
        }
        for score, chunk, doc in scored[:top_k]
    ]
