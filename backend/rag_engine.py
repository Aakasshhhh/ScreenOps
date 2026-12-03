"""Hybrid dense (ChromaDB) + sparse (BM25) retrieval engine with pre-retrieval RBAC."""

from __future__ import annotations

import hashlib
import io
import logging
import re
import threading
from pathlib import Path
from typing import Any

import chromadb
import torch
import yaml
from pydantic import BaseModel
from pypdf import PdfReader
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer

logger = logging.getLogger("screenops.rag")

EMBEDDING_MODEL_NAME = "all-MiniLM-L6-v2"
COLLECTION_NAME = "screenops_runbooks"
CHUNK_MAX_CHARS = 800
CHUNK_OVERLAP_CHARS = 100
DENSE_WEIGHT = 0.6
BM25_WEIGHT = 0.4
RRF_K = 60
MIN_DENSE_SIMILARITY = 0.30

DEFAULT_ACCESS_LEVELS: dict[str, str] = {
    "SOP-DOCKER-01.md": "employee",
    "SOP-PYTHON-02.md": "employee",
    "SOP-AWS-03.md": "it_support",
    "SOP-NETWORK-04.md": "employee",
    "SOP-GIT-05.md": "employee",
}

VALID_ACCESS_LEVELS = {"employee", "it_support"}
_TOKEN_PATTERN = re.compile(r"[a-z0-9][a-z0-9_.:/-]*[a-z0-9]|[a-z0-9]+")
_FRONT_MATTER_PATTERN = re.compile(r"^---\s*\n(.*?)\n---\s*\n?", re.DOTALL)
_HEADING_SPLIT_PATTERN = re.compile(r"(?m)^(?=#{1,6}\s+)")


class RetrievedChunk(BaseModel):
    """Single fused retrieval result returned by HybridRAGEngine.retrieve."""

    chunk_id: str
    source: str
    access_level: str
    text: str
    score: float
    dense_rank: int | None = None
    bm25_rank: int | None = None
    dense_similarity: float | None = None
    bm25_score: float | None = None


def tokenize_for_bm25(text: str) -> list[str]:
    """Lowercase text while preserving exact error codes, hex tokens, and underscored symbols."""
    lowered = text.lower()
    raw_tokens = _TOKEN_PATTERN.findall(lowered)
    tokens: list[str] = []
    for tok in raw_tokens:
        cleaned = tok.strip(".:/-")
        if cleaned:
            tokens.append(cleaned)
    return tokens


def _parse_front_matter(raw_text: str) -> tuple[dict[str, Any], str]:
    """Extract optional YAML front matter and return (metadata, body)."""
    match = _FRONT_MATTER_PATTERN.match(raw_text)
    if not match:
        return {}, raw_text
    try:
        meta = yaml.safe_load(match.group(1)) or {}
        if not isinstance(meta, dict):
            meta = {}
    except yaml.YAMLError:
        meta = {}
    body = raw_text[match.end() :]
    return meta, body


def _extract_pdf_text(content: bytes) -> str:
    """Extract UTF-8 text from PDF bytes using pypdf."""
    reader = PdfReader(io.BytesIO(content))
    pages = [(page.extract_text() or "").strip() for page in reader.pages]
    return "\n\n".join(page for page in pages if page)


def _chunk_text(text: str, max_chars: int = CHUNK_MAX_CHARS, overlap: int = CHUNK_OVERLAP_CHARS) -> list[str]:
    """Split text along Markdown headings, then cap chunks around max_chars with overlap."""
    normalized = text.replace("\r\n", "\n").strip()
    if not normalized:
        return []

    sections = [sec.strip() for sec in _HEADING_SPLIT_PATTERN.split(normalized) if sec.strip()]
    if not sections:
        sections = [normalized]

    chunks: list[str] = []
    for section in sections:
        if len(section) <= max_chars:
            chunks.append(section)
            continue

        lines = section.split("\n", 1)
        heading_prefix = lines[0].strip() + "\n" if lines[0].startswith("#") else ""
        start = 0
        step = max(1, max_chars - overlap)
        while start < len(section):
            end = min(len(section), start + max_chars)
            if end < len(section):
                split_at = section.rfind("\n", start + step // 2, end)
                if split_at == -1:
                    split_at = section.rfind(" ", start + step // 2, end)
                if split_at > start:
                    end = split_at
            piece = section[start:end].strip()
            if piece:
                if start > 0 and heading_prefix and not piece.startswith("#"):
                    piece = f"{heading_prefix}{piece}"
                chunks.append(piece)
            if end >= len(section):
                break
            start = max(start + 1, end - overlap)

    return chunks


def _deterministic_chunk_id(source: str, index: int) -> str:
    """Generate a stable chunk ID for idempotent ChromaDB upserts."""
    digest = hashlib.sha256(f"{source}::{index}".encode("utf-8")).hexdigest()[:16]
    return f"{source}::{index:03d}::{digest}"


class HybridRAGEngine:
    """Thread-safe hybrid ChromaDB + BM25 retriever enforcing RBAC prior to scoring."""

    def __init__(self, chroma_path: Path | str = "data/chroma_db") -> None:
        self.chroma_path = Path(chroma_path)
        self.chroma_path.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        logger.info("Loading embedding model %s on device=%s", EMBEDDING_MODEL_NAME, self.device)
        self._embedder = SentenceTransformer(EMBEDDING_MODEL_NAME, device=self.device)

        self._client = chromadb.PersistentClient(path=str(self.chroma_path))
        self._collection = self._client.get_or_create_collection(
            name=COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )

        self._all_chunks: list[dict[str, str]] = []
        self._bm25_by_scope: dict[tuple[str, ...], tuple[BM25Okapi, list[dict[str, str]]]] = {}
        self.rebuild_bm25()

    def _embed(self, texts: list[str]) -> list[list[float]]:
        """Encode texts into normalized dense vectors."""
        vectors = self._embedder.encode(
            texts,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return vectors.tolist()

    def ingest_directory(self, directory: Path | str) -> int:
        """Idempotently ingest all .md and .pdf runbooks in a directory."""
        dir_path = Path(directory)
        if not dir_path.exists():
            logger.warning("Runbook directory does not exist: %s", dir_path)
            return 0

        total_chunks = 0
        files = sorted(
            p for p in dir_path.iterdir() if p.is_file() and p.suffix.lower() in {".md", ".pdf"}
        )
        with self._lock:
            for file_path in files:
                raw_bytes = file_path.read_bytes()
                total_chunks += self._ingest_file_unlocked(
                    filename=file_path.name,
                    content=raw_bytes,
                    access_level=None,
                )
            self._rebuild_bm25_unlocked()
        logger.info("Indexed %d files (%d chunks) from %s", len(files), total_chunks, dir_path)
        return total_chunks

    def ingest_file(
        self,
        filename: str,
        content: bytes | str,
        access_level: str | None = None,
    ) -> int:
        """Ingest or update a single .md or .pdf document and rebuild BM25 indices."""
        with self._lock:
            count = self._ingest_file_unlocked(
                filename=filename,
                content=content,
                access_level=access_level,
            )
            self._rebuild_bm25_unlocked()
            return count

    def _ingest_file_unlocked(
        self,
        filename: str,
        content: bytes | str,
        access_level: str | None,
    ) -> int:
        """Internal ingestion helper; caller must hold self._lock."""
        ext = Path(filename).suffix.lower()
        if ext not in {".md", ".pdf"}:
            raise ValueError("Only .md and .pdf documents are supported.")

        meta: dict[str, Any] = {}
        if ext == ".pdf":
            raw_bytes = content if isinstance(content, bytes) else content.encode("utf-8")
            body = _extract_pdf_text(raw_bytes)
        else:
            raw_text = content.decode("utf-8", errors="replace") if isinstance(content, bytes) else content
            meta, body = _parse_front_matter(raw_text)

        resolved_level = (
            access_level
            or str(meta.get("access_level", "")).strip().lower()
            or DEFAULT_ACCESS_LEVELS.get(filename, "employee")
        )
        if resolved_level not in VALID_ACCESS_LEVELS:
            raise ValueError(f"Invalid access_level '{resolved_level}'. Must be employee or it_support.")

        title = str(meta.get("title", "")).strip()
        if title and title not in body[:200]:
            body = f"# {title}\n\n{body}"

        chunks = _chunk_text(body)
        if not chunks:
            raise ValueError(f"Document '{filename}' produced no extractable text.")

        ids = [_deterministic_chunk_id(filename, idx) for idx in range(len(chunks))]
        metadatas = [
            {
                "source": filename,
                "access_level": resolved_level,
                "chunk_index": idx,
            }
            for idx in range(len(chunks))
        ]
        embeddings = self._embed(chunks)

        existing = self._collection.get(where={"source": filename}, include=[])
        stale_ids = [cid for cid in existing.get("ids", []) if cid not in set(ids)]
        if stale_ids:
            self._collection.delete(ids=stale_ids)

        self._collection.upsert(
            ids=ids,
            documents=chunks,
            metadatas=metadatas,
            embeddings=embeddings,
        )
        return len(chunks)

    def delete_source(self, source: str) -> bool:
        """Delete all chunks for a given source filename and rebuild BM25."""
        with self._lock:
            existing = self._collection.get(where={"source": source}, include=[])
            ids = existing.get("ids", [])
            if not ids:
                return False
            self._collection.delete(ids=ids)
            self._rebuild_bm25_unlocked()
            return True

    def rebuild_bm25(self) -> None:
        """Synchronize in-memory scoped BM25 indices from persisted ChromaDB state."""
        with self._lock:
            self._rebuild_bm25_unlocked()

    def _rebuild_bm25_unlocked(self) -> None:
        """Build isolated BM25Okapi indices per RBAC access scope."""
        data = self._collection.get(include=["documents", "metadatas"])
        ids = data.get("ids") or []
        docs = data.get("documents") or []
        metas = data.get("metadatas") or []

        chunks: list[dict[str, str]] = []
        for cid, doc, meta in zip(ids, docs, metas):
            if not doc or not meta:
                continue
            chunks.append(
                {
                    "chunk_id": str(cid),
                    "text": str(doc),
                    "source": str(meta.get("source", "")),
                    "access_level": str(meta.get("access_level", "employee")),
                }
            )
        self._all_chunks = chunks

        scopes: list[tuple[str, ...]] = [
            ("employee",),
            ("employee", "it_support"),
        ]
        new_indices: dict[tuple[str, ...], tuple[BM25Okapi, list[dict[str, str]]]] = {}
        for scope in scopes:
            allowed_set = set(scope)
            scoped_chunks = [c for c in chunks if c["access_level"] in allowed_set]
            if not scoped_chunks:
                continue
            tokenized_corpus = [tokenize_for_bm25(c["text"]) for c in scoped_chunks]
            if any(tokenized_corpus):
                new_indices[scope] = (BM25Okapi(tokenized_corpus), scoped_chunks)
        self._bm25_by_scope = new_indices

    def list_sources(self) -> list[dict[str, Any]]:
        """Return indexed sources with access_level and chunk counts."""
        with self._lock:
            summary: dict[str, dict[str, Any]] = {}
            for chunk in self._all_chunks:
                src = chunk["source"]
                if src not in summary:
                    summary[src] = {
                        "source": src,
                        "access_level": chunk["access_level"],
                        "chunk_count": 0,
                    }
                summary[src]["chunk_count"] += 1
            return sorted(summary.values(), key=lambda item: item["source"])

    def total_chunks(self) -> int:
        """Return total indexed chunk count."""
        with self._lock:
            return len(self._all_chunks)

    def retrieve(
        self,
        query: str,
        allowed_roles: list[str],
        top_k: int = 3,
    ) -> list[RetrievedChunk]:
        """Run pre-filtered ChromaDB dense + BM25 lexical search fused via weighted RRF."""
        cleaned_query = query.strip()
        scope = tuple(sorted({r for r in allowed_roles if r in VALID_ACCESS_LEVELS}))
        if not cleaned_query or not scope:
            return []

        with self._lock:
            scoped_count = sum(1 for c in self._all_chunks if c["access_level"] in scope)
            if scoped_count == 0:
                return []

            candidate_k = min(max(top_k * 4, 10), scoped_count)

            where_filter: dict[str, Any] = (
                {"access_level": scope[0]}
                if len(scope) == 1
                else {"access_level": {"$in": list(scope)}}
            )
            query_embedding = self._embed([cleaned_query])[0]
            dense_res = self._collection.query(
                query_embeddings=[query_embedding],
                n_results=candidate_k,
                where=where_filter,
                include=["documents", "metadatas", "distances"],
            )

            dense_ranks: dict[str, tuple[int, float]] = {}
            chunk_lookup: dict[str, dict[str, str]] = {}

            d_ids = (dense_res.get("ids") or [[]])[0]
            d_docs = (dense_res.get("documents") or [[]])[0]
            d_metas = (dense_res.get("metadatas") or [[]])[0]
            d_dists = (dense_res.get("distances") or [[]])[0]

            rank_counter = 0
            for cid, doc, meta, dist in zip(d_ids, d_docs, d_metas, d_dists):
                access_level = str(meta.get("access_level", ""))
                if access_level not in scope:
                    continue
                similarity = max(0.0, 1.0 - float(dist))
                if similarity < MIN_DENSE_SIMILARITY:
                    continue
                rank_counter += 1
                dense_ranks[str(cid)] = (rank_counter, similarity)
                chunk_lookup[str(cid)] = {
                    "chunk_id": str(cid),
                    "source": str(meta.get("source", "")),
                    "access_level": access_level,
                    "text": str(doc),
                }

            bm25_ranks: dict[str, tuple[int, float]] = {}
            bm25_entry = self._bm25_by_scope.get(scope)
            query_tokens = tokenize_for_bm25(cleaned_query)
            if bm25_entry and query_tokens:
                bm25_model, scoped_chunks = bm25_entry
                scores = bm25_model.get_scores(query_tokens)
                scored_pairs = [
                    (idx, float(score))
                    for idx, score in enumerate(scores)
                    if float(score) > 0.0
                ]
                scored_pairs.sort(key=lambda pair: pair[1], reverse=True)
                for rank_idx, (chunk_idx, score_val) in enumerate(scored_pairs[:candidate_k], start=1):
                    chunk_obj = scoped_chunks[chunk_idx]
                    cid = chunk_obj["chunk_id"]
                    bm25_ranks[cid] = (rank_idx, score_val)
                    chunk_lookup[cid] = chunk_obj

            fused_ids = set(dense_ranks.keys()) | set(bm25_ranks.keys())
            results: list[RetrievedChunk] = []
            for cid in fused_ids:
                rrf_score = 0.0
                d_rank: int | None = None
                d_sim: float | None = None
                b_rank: int | None = None
                b_score: float | None = None

                if cid in dense_ranks:
                    d_rank, d_sim = dense_ranks[cid]
                    rrf_score += DENSE_WEIGHT / (RRF_K + d_rank)
                if cid in bm25_ranks:
                    b_rank, b_score = bm25_ranks[cid]
                    rrf_score += BM25_WEIGHT / (RRF_K + b_rank)

                chunk_obj = chunk_lookup[cid]
                results.append(
                    RetrievedChunk(
                        chunk_id=cid,
                        source=chunk_obj["source"],
                        access_level=chunk_obj["access_level"],
                        text=chunk_obj["text"],
                        score=round(rrf_score, 6),
                        dense_rank=d_rank,
                        bm25_rank=b_rank,
                        dense_similarity=round(d_sim, 4) if d_sim is not None else None,
                        bm25_score=round(b_score, 4) if b_score is not None else None,
                    )
                )

            results.sort(key=lambda item: item.score, reverse=True)
            return results[:top_k]