"""L2 five-tier memory — Vector Store (Phase 1 W2).

Layer 2 of the 8-layer novel-fusion architecture.
See docs/novel-fusion-design.md §2.2 and adr/0002-novel-fusion-phase1-implementation.md §3.

This module is the Phase 1 W2 implementation:
- Qdrant / Chroma abstraction
- W2 implementation: JSON-file based, no actual embeddings
- W4+ will integrate Qdrant client when AI-tic match_rate stub is replaced
- Substring-based search for W2 (deterministic and zero-dep)
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

__version__ = "1.0.0"


class VectorStore:
    """Vector Store with JSON-file fallback backend.

    For Phase 1 W2, we use a JSON-file based store with substring search.
    W4+ will integrate Qdrant client when AI-tic match_rate stub is replaced.

    Attributes:
        store_path: Path to the vector store directory (containing vectors.json)
    """

    def __init__(self, store_path: Path) -> None:
        self.store_path = Path(store_path)
        self.store_path.mkdir(parents=True, exist_ok=True)
        self.vectors_file = self.store_path / "vectors.json"
        if not self.vectors_file.exists():
            self._write_all({})

    def _read_all(self) -> dict[str, dict[str, Any]]:
        """Load the entire vector store from disk."""
        if not self.vectors_file.exists():
            return {}
        try:
            with self.vectors_file.open("r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                return {}
            return data
        except (json.JSONDecodeError, OSError):
            # Corrupt or unreadable; return empty
            return {}

    def _write_all(self, data: dict[str, dict[str, Any]]) -> None:
        """Write the entire vector store to disk atomically."""
        dir_path = self.vectors_file.parent
        fd, tmp_path = tempfile.mkstemp(
            prefix=f".{self.vectors_file.name}.",
            suffix=".tmp",
            dir=str(dir_path),
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2, sort_keys=True)
                f.flush()
                try:
                    os.fsync(f.fileno())
                except OSError:
                    pass
            os.replace(tmp_path, self.vectors_file)
        except Exception:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise

    def add(
        self,
        id: str,
        text: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Add or update a document in the vector store.

        Args:
            id: Unique document id
            text: Document text content
            metadata: Optional metadata dict
        """
        data = self._read_all()
        data[id] = {
            "id": id,
            "text": text,
            "metadata": metadata or {},
        }
        self._write_all(data)

    def search(self, query: str, top_k: int = 5) -> list[dict]:
        """Search for documents matching the query.

        For W2, this is a simple case-insensitive substring match scored by
        frequency. W4+ will replace with embedding-based similarity.

        Args:
            query: Search query string
            top_k: Maximum number of results to return

        Returns:
            list[dict]: List of {id, text, metadata, score} dicts, sorted by score DESC
        """
        if not query:
            return []
        data = self._read_all()
        if not data:
            return []

        query_lower = query.lower()
        # Split into terms for simple TF scoring
        terms = [t for t in query_lower.split() if t]
        if not terms:
            return []

        scored: list[tuple[float, dict]] = []
        for doc_id, doc in data.items():
            text_lower = doc.get("text", "").lower()
            if not text_lower:
                continue
            # Score: count of term occurrences across all terms
            score = 0.0
            for term in terms:
                if term in text_lower:
                    # Count occurrences
                    score += float(text_lower.count(term))
            if score > 0:
                scored.append((score, {
                    "id": doc.get("id", doc_id),
                    "text": doc.get("text", ""),
                    "metadata": doc.get("metadata", {}),
                    "score": score,
                }))

        # Sort by score DESC, then by id ASC for stability
        scored.sort(key=lambda x: (-x[0], x[1]["id"]))
        return [item[1] for item in scored[:top_k]]

    def delete(self, id: str) -> bool:
        """Delete a document by ID.

        Args:
            id: Document id to delete

        Returns:
            bool: True if a document was deleted, False if not found
        """
        data = self._read_all()
        if id in data:
            del data[id]
            self._write_all(data)
            return True
        return False

    def count(self) -> int:
        """Return the number of documents in the store."""
        return len(self._read_all())

    def clear(self) -> None:
        """Remove all documents from the store."""
        self._write_all({})
