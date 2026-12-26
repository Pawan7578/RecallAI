"""Sentence-Transformer embeddings + persistent ChromaDB accessed through LangChain."""
from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from functools import lru_cache
from typing import Optional

from chromadb.config import Settings as ChromaSettings
from langchain_chroma import Chroma
from langchain_core.embeddings import Embeddings

from app.config import get_settings

log = logging.getLogger(__name__)


class SentenceTransformerEmbeddings(Embeddings):
    """Hugging Face multilingual embeddings (E5 models get the required query:/passage: prefixes)."""

    def __init__(self, model_name: str, device: str = "cpu", batch_size: int = 16):
        self.model_name, self.device, self.batch_size = model_name, device, batch_size
        self._model = None
        self._prefix = "e5" in model_name.lower()
        self._query_cache: dict[str, list[float]] = {}

    def _load(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            log.info("Loading embedding model %s on %s", self.model_name, self.device)
            try:
                # Skip HuggingFace network checks when the model is already cached locally.
                self._model = SentenceTransformer(self.model_name, device=self.device, local_files_only=True)
            except OSError:
                self._model = SentenceTransformer(self.model_name, device=self.device)
        return self._model

    def warmup(self) -> None:
        """Load the model and run two encodes so CPU kernels are warm before the first query."""
        self._encode(["query: warmup 1"])
        self._encode(["query: warmup 2"])

    def _encode(self, texts: list[str]) -> list[list[float]]:
        import torch

        with torch.inference_mode():
            vecs = self._load().encode(texts, batch_size=self.batch_size, normalize_embeddings=True, show_progress_bar=False)
        return vecs.tolist()

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._encode([f"passage: {t}" if self._prefix else t for t in texts])

    def embed_query(self, text: str) -> list[float]:
        cached = self._query_cache.get(text)
        if cached is not None:
            return cached
        vec = self._encode([f"query: {text}" if self._prefix else text])[0]
        if len(self._query_cache) >= 256:
            self._query_cache.pop(next(iter(self._query_cache)))
        self._query_cache[text] = vec
        return vec


@lru_cache
def get_embeddings() -> Embeddings:
    s = get_settings()
    return SentenceTransformerEmbeddings(s.embedding_model, s.embedding_device)


@dataclass
class ChunkRecord:
    id: str
    text: str
    metadata: dict


@dataclass
class Retrieved:
    id: str
    text: str
    metadata: dict
    score: float  # cosine relevance in [0, 1]; higher = more similar


def content_hash(text: str, model_name: str) -> str:
    return hashlib.sha256(f"{model_name}\n{text}".encode("utf-8")).hexdigest()[:32]


class RecallVectorStore:
    def __init__(self, embeddings: Embeddings, collection_name: str = "recallai_chunks", persist_directory: Optional[str] = None):
        self.embeddings = embeddings
        self.model_name = getattr(embeddings, "model_name", embeddings.__class__.__name__)
        self.db = Chroma(
            collection_name=collection_name,
            embedding_function=embeddings,
            persist_directory=persist_directory,
            collection_metadata={"hnsw:space": "cosine"},
            client_settings=(
                ChromaSettings(anonymized_telemetry=False, is_persistent=True, persist_directory=persist_directory)
                if persist_directory
                else ChromaSettings(anonymized_telemetry=False, is_persistent=False)  # in-memory (tests)
            ),
        )

    @property
    def _col(self):
        return self.db._collection

    def add_chunks(self, chunks: list[ChunkRecord]) -> int:
        """Upsert chunks, skipping ones already embedded with identical content + model. Returns #newly embedded."""
        if not chunks:
            return 0
        for c in chunks:
            c.metadata["content_hash"] = content_hash(c.text, self.model_name)
        existing = self._col.get(ids=[c.id for c in chunks], include=["metadatas"])
        have = {i: (m or {}).get("content_hash") for i, m in zip(existing["ids"], existing["metadatas"])}
        todo = [c for c in chunks if have.get(c.id) != c.metadata["content_hash"]]
        if todo:
            self.db.add_texts([c.text for c in todo], metadatas=[c.metadata for c in todo], ids=[c.id for c in todo])
        return len(todo)

    def delete_transcript(self, transcript_id: str) -> None:
        self._col.delete(where={"transcript_id": transcript_id})

    def count(self, transcript_id: Optional[str] = None) -> int:
        if transcript_id is None:
            return self._col.count()
        return len(self._col.get(where={"transcript_id": transcript_id}, include=[])["ids"])

    def search(self, query: str, k: int = 5, threshold: float = 0.0, transcript_ids: Optional[list[str]] = None) -> list[Retrieved]:
        """LangChain similarity search with optional metadata filter and relevance threshold."""
        flt = None
        if transcript_ids:
            flt = {"transcript_id": transcript_ids[0]} if len(transcript_ids) == 1 else {"transcript_id": {"$in": list(transcript_ids)}}
        pairs = self.db.similarity_search_with_score(query, k=k, filter=flt)
        out = [
            Retrieved(id=(d.id or d.metadata.get("chunk_id", "")), text=d.page_content, metadata=d.metadata, score=round(1.0 - float(dist), 4))
            for d, dist in pairs
        ]
        return sorted([r for r in out if r.score >= threshold], key=lambda r: r.score, reverse=True)


@lru_cache
def get_store() -> RecallVectorStore:
    return RecallVectorStore(get_embeddings(), persist_directory=str(get_settings().chroma_dir))


def build_chunk_records(transcript_id: str, filename: str, language: str | None, chunks) -> list[ChunkRecord]:
    """Attach the required metadata: filename, chunk id, start/end, language, transcript id."""
    return [
        ChunkRecord(
            id=f"{transcript_id}:{c.index}",
            text=c.text,
            metadata={
                "transcript_id": transcript_id,
                "source_filename": filename,
                "chunk_id": f"{transcript_id}:{c.index}",
                "chunk_index": c.index,
                "start": float(c.start),
                "end": float(c.end),
                "language": language or "unknown",
            },
        )
        for c in chunks
    ]
