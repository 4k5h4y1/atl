"""Reranker for retrieved knowledge chunks.

NOT YET INTEGRATED — interface defined for future implementation.
Requires: cross-encoder reranking model or LLM-based relevance scoring.

This module applies a second-stage reranking pass over candidate chunks
retrieved by KnowledgeRetriever to improve result quality.
"""


class KnowledgeReranker:
    """Reranks retrieved knowledge chunks by relevance to the query.

    NOT YET INTEGRATED — interface defined for future implementation.

    Planned reranking approach:
        Option A: Cross-encoder model (e.g., ms-marco-MiniLM) for fast reranking
        Option B: LLM-based relevance scoring (higher quality, higher latency)
        Option C: Hybrid — cross-encoder for top-20, LLM for top-5 verification

    The reranker takes candidate chunks from KnowledgeRetriever and returns
    a refined, ordered list of the most relevant chunks for LLM context.
    """

    async def rerank(
        self,
        query: str,
        candidates: list[dict],
        top_k: int = 5,
    ) -> list[dict]:
        """Rerank candidate chunks and return the top-k most relevant.

        Args:
            query: Original natural language query string.
            candidates: Candidate chunks from KnowledgeRetriever, each with
                id, content, source_ref, and retrieval scores.
            top_k: Number of top chunks to return after reranking.

        Returns:
            list[dict]: Top-k chunks sorted by reranking score, each with:
                - id (str)
                - content (str)
                - source_ref (str)
                - rerank_score (float)

        Raises:
            NotImplementedError: Always — not yet implemented.
        """
        raise NotImplementedError(
            "Unstructured knowledge reranker not yet integrated. Phase: future"
        )

    async def rerank_for_context(
        self,
        query: str,
        candidates: list[dict],
        session_context: dict,
        top_k: int = 5,
    ) -> list[dict]:
        """Rerank chunks with additional session context for relevance scoring.

        Uses session context (issue_mode, ike_version, etc.) to apply
        context-aware relevance adjustments during reranking.

        Raises:
            NotImplementedError: Always — not yet implemented.
        """
        raise NotImplementedError(
            "Unstructured knowledge reranker not yet integrated. Phase: future"
        )
