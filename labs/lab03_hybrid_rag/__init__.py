"""Lab 03: From-scratch Hybrid RAG (chunking, BM25, TF-IDF cosine, RRF, ACL, citations)."""

from __future__ import annotations

from .chunker import (
    Chunk,
    Document,
    fixed_chunk,
    load_corpus,
    markdown_heading_chunk,
    parent_child_chunk,
    recursive_chunk,
)
from .rag_pipeline import (
    CitationCheck,
    EvalSummary,
    RAGAnswer,
    RAGPipeline,
    compare_prefilter_vs_postfilter,
    create_rag_mock_client,
    evaluate_retrieval_and_rag,
    load_eval_queries,
    ndcg_at_k,
    recall_at_k,
    reciprocal_rank,
    verify_citations,
)
from .retriever import (
    AccessContext,
    BM25Index,
    HybridRetriever,
    SearchHit,
    TFIDFVectorIndex,
    reciprocal_rank_fusion,
    tokenize_lexical,
)

__all__ = [
    "AccessContext",
    "BM25Index",
    "Chunk",
    "CitationCheck",
    "Document",
    "EvalSummary",
    "HybridRetriever",
    "RAGAnswer",
    "RAGPipeline",
    "SearchHit",
    "TFIDFVectorIndex",
    "compare_prefilter_vs_postfilter",
    "create_rag_mock_client",
    "evaluate_retrieval_and_rag",
    "fixed_chunk",
    "load_corpus",
    "load_eval_queries",
    "markdown_heading_chunk",
    "ndcg_at_k",
    "parent_child_chunk",
    "recall_at_k",
    "reciprocal_rank",
    "reciprocal_rank_fusion",
    "recursive_chunk",
    "tokenize_lexical",
    "verify_citations",
]
