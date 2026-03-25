"""Retriever for unstructured knowledge chunks.

NOT YET INTEGRATED — interface defined for future implementation.
Requires: embedding model, KnowledgeChunkStore.

This module handles query-time retrieval using hybrid search (dense + sparse),
returning candidate chunks before reranking.
"""


class KnowledgeRetriever:
    """Retrieves relevant knowledge chunks for a given query.

    NOT YET INTEGRATED — interface defined for future implementation.

    Planned retrieval strategy:
        1. Generate query embedding via embedding model
        2. Run dense (vector cosine similarity) search in pgvector
        3. Run sparse (BM25 keyword) search in parallel
        4. Merge results with Reciprocal Rank Fusion (RRF)
        5. Return top-N candidates for reranking
    """

    async def retrieve(
        self,
        query: str,
        session_context: dict | None = None,
        limit: int = 20,
    ) -> list[dict]:
        """Retrieve candidate knowledge chunks for a query.

        Args:
            query: Natural language query string.
            session_context: Optional session context for metadata filtering
                (e.g., issue_mode, ike_version, product_version).
            limit: Number of candidates to return before reranking.

        Returns:
            list[dict]: Candidate chunks sorted by RRF score, each with:
                - id (str)
                - content (str)
                - source_ref (str)
                - dense_score (float)
                - sparse_score (float)
                - rrf_score (float)

        Raises:
            NotImplementedError: Always — not yet implemented.
        """
        raise NotImplementedError(
            "Unstructured knowledge retriever not yet integrated. Phase: future"
        )

    async def retrieve_for_entry(
        self,
        entry_id: str,
        limit: int = 10,
    ) -> list[dict]:
        """Retrieve chunks specifically relevant to a structured entry.

        Used to augment structured entry guidance with related SK articles.

        Raises:
            NotImplementedError: Always — not yet implemented.
        """
        raise NotImplementedError(
            "Unstructured knowledge retriever not yet integrated. Phase: future"
        )
