"""Indexer for unstructured knowledge sources (SK articles, RFCs, etc.).

NOT YET INTEGRATED — interface defined for future implementation.
Requires: embedding model, KnowledgeChunkStore, document parser.

This module will handle ingestion of raw documents into the chunk store,
including text extraction, chunking, embedding generation, and storage.
"""


class KnowledgeIndexer:
    """Indexes raw documents into the unstructured knowledge chunk store.

    NOT YET INTEGRATED — interface defined for future implementation.

    Planned workflow:
        1. Accept raw document (text, URL, or file path)
        2. Extract clean text (PDF, HTML, plain text)
        3. Chunk text into overlapping windows (e.g., 512 tokens, 64 overlap)
        4. Generate embeddings for each chunk
        5. Store chunks with embeddings in KnowledgeChunkStore
        6. Update BM25 index for keyword search
    """

    async def index_document(
        self,
        source_ref: str,
        content: str,
        metadata: dict | None = None,
    ) -> list[str]:
        """Index a document into the chunk store.

        Args:
            source_ref: Identifier for the source (e.g., "sk108600", "RFC 7296 §2.3").
            content: Raw text content to index.
            metadata: Optional metadata (issue_mode, versions, tags).

        Returns:
            list[str]: List of chunk IDs created.

        Raises:
            NotImplementedError: Always — not yet implemented.
        """
        raise NotImplementedError(
            "Unstructured knowledge indexer not yet integrated. Phase: future"
        )

    async def index_url(self, url: str, metadata: dict | None = None) -> list[str]:
        """Fetch and index a document from a URL.

        Raises:
            NotImplementedError: Always — not yet implemented.
        """
        raise NotImplementedError(
            "Unstructured knowledge indexer not yet integrated. Phase: future"
        )

    async def reindex_all(self) -> int:
        """Rebuild the entire index from stored source documents.

        Returns:
            int: Number of chunks indexed.

        Raises:
            NotImplementedError: Always — not yet implemented.
        """
        raise NotImplementedError(
            "Unstructured knowledge indexer not yet integrated. Phase: future"
        )
