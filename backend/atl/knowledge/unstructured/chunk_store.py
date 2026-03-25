"""pgvector-backed store for unstructured knowledge chunks.

NOT YET INTEGRATED — schema and interface defined for future implementation.
Requires: pgvector PostgreSQL extension, embedding model (e.g., text-embedding-ada-002).

This module defines the interface that will be used once the unstructured
knowledge layer is fully integrated. All methods raise NotImplementedError.
"""


class KnowledgeChunkStore:
    """pgvector-backed store for unstructured knowledge chunks.

    NOT YET INTEGRATED — schema and interface defined for future implementation.
    Requires: pgvector extension, embedding model.

    Planned schema (PostgreSQL):
        CREATE TABLE knowledge_chunks (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            source_ref TEXT NOT NULL,          -- e.g. "sk108600", "RFC 7296"
            chunk_index INTEGER NOT NULL,       -- position within source
            content TEXT NOT NULL,
            embedding VECTOR(1536),            -- text-embedding-ada-002 dimension
            metadata JSONB,                    -- tags, issue_mode, versions, etc.
            created_at TIMESTAMPTZ DEFAULT NOW()
        );
        CREATE INDEX ON knowledge_chunks USING ivfflat (embedding vector_cosine_ops);
    """

    async def add_chunk(self, chunk: dict) -> str:
        """Add a knowledge chunk. Returns chunk ID.

        Args:
            chunk: dict with keys:
                - source_ref (str): e.g. "sk108600"
                - content (str): raw text content
                - metadata (dict): optional tags, issue_modes, versions

        Returns:
            str: UUID of the newly created chunk.

        Raises:
            NotImplementedError: Always — not yet implemented.
        """
        raise NotImplementedError(
            "Unstructured knowledge store not yet integrated. Phase: future"
        )

    async def search(self, query: str, filters: dict, limit: int = 10) -> list[dict]:
        """Hybrid search: BM25 + dense retrieval + reranking.

        Args:
            query: Natural language query string.
            filters: Dict of filter conditions (e.g., {"issue_mode": "tunnel_down"}).
            limit: Maximum number of results to return.

        Returns:
            list[dict]: Ranked chunks with keys: id, content, source_ref, score.

        Raises:
            NotImplementedError: Always — not yet implemented.
        """
        raise NotImplementedError(
            "Unstructured knowledge store not yet integrated. Phase: future"
        )

    async def delete_chunk(self, chunk_id: str) -> None:
        """Delete a knowledge chunk by ID.

        Raises:
            NotImplementedError: Always — not yet implemented.
        """
        raise NotImplementedError(
            "Unstructured knowledge store not yet integrated. Phase: future"
        )

    async def get_chunk(self, chunk_id: str) -> dict | None:
        """Retrieve a single chunk by ID.

        Raises:
            NotImplementedError: Always — not yet implemented.
        """
        raise NotImplementedError(
            "Unstructured knowledge store not yet integrated. Phase: future"
        )
