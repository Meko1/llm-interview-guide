"""End-to-end grounded RAG pipeline, programmatic citation verifier, and IR metrics."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import math
from pathlib import Path
import re
from typing import Any, Literal, Sequence

from labs.common.llm_client import (
    BaseLLMClient,
    MockLLMClient,
    MockResponseSpec,
)
from labs.lab03_hybrid_rag.chunker import Chunk
from labs.lab03_hybrid_rag.retriever import (
    AccessContext,
    HybridRetriever,
    SearchHit,
)

DEFAULT_QUERIES_PATH = Path(__file__).with_name("eval_queries.json")
_CITATION_RE = re.compile(r"\[(DOC-[A-Z0-9]+#[A-Za-z0-9_-]+)\]")
_EXPLICIT_CODE_RE = re.compile(r"\b[A-Z][A-Z0-9]*(?:-[A-Z0-9]{2,})+\b")
REFUSAL_TEXT = "未在当前授权知识库中检索到足够证据，无法回答该问题，请核实权限或转人工支持。"


def load_eval_queries(path: Path = DEFAULT_QUERIES_PATH) -> list[dict[str, Any]]:
    """Load the RAG evaluation query set."""
    return json.loads(path.read_text(encoding="utf-8"))


@dataclass(frozen=True, slots=True)
class CitationCheck:
    """Programmatic verification report for inline `[chunk_id]` citations."""

    valid: bool
    cited_ids: tuple[str, ...]
    unknown_ids: tuple[str, ...]
    unauthorized_ids: tuple[str, ...]


@dataclass(slots=True)
class RAGAnswer:
    """Structured output returned by `RAGPipeline.answer`."""

    query: str
    answer: str
    abstained: bool
    hits: list[SearchHit]
    context_chunk_ids: list[str]
    citation_check: CitationCheck
    reason: str = ""


def verify_citations(
    answer: str,
    context_chunks: Sequence[Chunk],
    access: AccessContext,
    *,
    require_at_least_one: bool = True,
) -> CitationCheck:
    """Verify every `[chunk_id]` cited in `answer` exists and is authorized for `access`."""
    cited = tuple(dict.fromkeys(_CITATION_RE.findall(answer)))
    by_id = {c.chunk_id: c for c in context_chunks}
    unknown = tuple(cid for cid in cited if cid not in by_id)
    unauthorized = tuple(
        cid for cid in cited if cid in by_id and not access.can_read(by_id[cid])
    )
    has_required = bool(cited) if require_at_least_one else True
    valid = has_required and not unknown and not unauthorized
    return CitationCheck(
        valid=valid,
        cited_ids=cited,
        unknown_ids=unknown,
        unauthorized_ids=unauthorized,
    )


def create_rag_mock_client() -> MockLLMClient:
    """Deterministic grounded responder citing the top provided evidence chunks."""

    def handler(
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None,
        call_idx: int,
    ) -> MockResponseSpec:
        del tools, call_idx
        user_text = str(messages[-1].get("content", ""))
        evidence_blocks = re.findall(
            r"EVIDENCE\s+\[(DOC-[A-Z0-9]+#[A-Za-z0-9_-]+)\]:\s*(.+)",
            user_text,
        )
        if not evidence_blocks:
            return MockResponseSpec(content=REFUSAL_TEXT)
        top_id, top_snippet = evidence_blocks[0]
        clean_snippet = top_snippet.strip()[:120]
        return MockResponseSpec(
            content=f"根据已授权资料：{clean_snippet} [{top_id}]"
        )

    return MockLLMClient(model="mock-rag-grounded", handler=handler)


class RAGPipeline:
    """Grounded RAG pipeline with parent-child expansion, abstention gate, and citation check."""

    def __init__(
        self,
        retriever: HybridRetriever,
        *,
        parent_map: dict[str, Chunk] | None = None,
        client: BaseLLMClient | None = None,
        min_bm25_score: float = 2.8,
        min_vector_score: float = 0.24,
    ) -> None:
        self.retriever = retriever
        self.parent_map = parent_map or {}
        self.client = client or create_rag_mock_client()
        self.min_bm25_score = min_bm25_score
        self.min_vector_score = min_vector_score

    def _expand_context(self, hits: Sequence[SearchHit]) -> list[Chunk]:
        """Expand child chunks to deduplicated parent chunks when available."""
        seen: set[str] = set()
        expanded: list[Chunk] = []
        for hit in hits:
            pid = hit.chunk.parent_id
            target = self.parent_map.get(pid, hit.chunk) if pid else hit.chunk
            if target.chunk_id not in seen:
                seen.add(target.chunk_id)
                expanded.append(target)
        return expanded

    def _has_sufficient_evidence(
        self,
        query: str,
        hits: Sequence[SearchHit],
        context_chunks: Sequence[Chunk],
        mode: Literal["bm25", "vector", "hybrid"],
    ) -> tuple[bool, str]:
        if not hits:
            return False, "no_authorized_hits"

        # If caller asks about an explicit identifier/error/hotline code (e.g. ERR-4209,
        # B-HOTLINE-7799, FIN-POOL-A88), at least one queried code must appear verbatim
        # in the authorized evidence to prevent answering with an unrelated document.
        codes = _EXPLICIT_CODE_RE.findall(query)
        code_matched = False
        if codes:
            corpus_blob = " ".join(c.text.lower() for c in context_chunks)
            code_matched = any(code.lower() in corpus_blob for code in codes)
            if not code_matched:
                return False, f"requested_code_not_in_authorized_evidence({','.join(codes)})"

        top_bm25 = max(h.bm25_score for h in hits)
        top_vec = max(h.vector_score for h in hits)
        if mode == "bm25":
            ok = (code_matched and top_bm25 >= 1.0) or top_bm25 >= self.min_bm25_score
        elif mode == "vector":
            ok = top_vec >= self.min_vector_score
        else:
            ok = (
                (code_matched and top_bm25 >= 1.0)
                or top_bm25 >= self.min_bm25_score
                or top_vec >= self.min_vector_score
            )
        return ok, "ok" if ok else "below_evidence_threshold"

    def answer(
        self,
        query: str,
        *,
        access: AccessContext,
        mode: Literal["bm25", "vector", "hybrid"] = "hybrid",
        top_k: int = 3,
        filter_mode: Literal["pre", "post"] = "pre",
    ) -> RAGAnswer:
        hits = self.retriever.search(
            query,
            access=access,
            mode=mode,
            top_k=top_k,
            filter_mode=filter_mode,
        )
        # Hard ACL guard before generation
        authorized_hits = [h for h in hits if access.can_read(h.chunk)]
        context_chunks = self._expand_context(authorized_hits)
        sufficient, gate_reason = self._has_sufficient_evidence(
            query, authorized_hits, context_chunks, mode
        )
        if not sufficient:
            empty_check = CitationCheck(valid=True, cited_ids=(), unknown_ids=(), unauthorized_ids=())
            return RAGAnswer(
                query=query,
                answer=REFUSAL_TEXT,
                abstained=True,
                hits=authorized_hits,
                context_chunk_ids=[],
                citation_check=empty_check,
                reason=gate_reason,
            )

        evidence_lines = [
            f"EVIDENCE [{c.chunk_id}]: {c.text.replace(chr(10), ' ')}"
            for c in context_chunks
        ]
        messages = [
            {
                "role": "system",
                "content": (
                    "你是严谨的企业知识库问答助手。仅可使用 <evidence> 中的已授权片段回答，"
                    "每条关键事实后必须附带精确引用标签 [chunk_id]。若证据不足必须明确拒答。"
                ),
            },
            {
                "role": "user",
                "content": (
                    f"问题：{query}\n"
                    "<evidence>\n"
                    + "\n".join(evidence_lines)
                    + "\n</evidence>"
                ),
            },
        ]
        resp = self.client.chat(messages, temperature=0.0)
        answer_text = resp.content.strip()
        if "无法回答" in answer_text or "未在当前授权知识库" in answer_text:
            check = verify_citations(answer_text, context_chunks, access, require_at_least_one=False)
            return RAGAnswer(
                query=query,
                answer=answer_text,
                abstained=True,
                hits=authorized_hits,
                context_chunk_ids=[c.chunk_id for c in context_chunks],
                citation_check=check,
                reason="model_abstained",
            )

        check = verify_citations(answer_text, context_chunks, access, require_at_least_one=True)
        if not check.valid:
            return RAGAnswer(
                query=query,
                answer=REFUSAL_TEXT,
                abstained=True,
                hits=authorized_hits,
                context_chunk_ids=[c.chunk_id for c in context_chunks],
                citation_check=check,
                reason=f"citation_rejected(unknown={check.unknown_ids}, unauth={check.unauthorized_ids})",
            )

        return RAGAnswer(
            query=query,
            answer=answer_text,
            abstained=False,
            hits=authorized_hits,
            context_chunk_ids=[c.chunk_id for c in context_chunks],
            citation_check=check,
            reason="grounded",
        )


def recall_at_k(retrieved_doc_ids: Sequence[str], relevant_doc_ids: Sequence[str], k: int) -> float:
    """Document-level Recall@K with deduplicated ranked document IDs."""
    rel = set(relevant_doc_ids)
    if not rel:
        return 1.0
    dedup = list(dict.fromkeys(retrieved_doc_ids))[:k]
    return len(rel.intersection(dedup)) / len(rel)


def reciprocal_rank(retrieved_doc_ids: Sequence[str], relevant_doc_ids: Sequence[str]) -> float:
    """Reciprocal rank of the first relevant document."""
    rel = set(relevant_doc_ids)
    if not rel:
        return 0.0
    dedup = list(dict.fromkeys(retrieved_doc_ids))
    for rank, doc_id in enumerate(dedup, start=1):
        if doc_id in rel:
            return 1.0 / rank
    return 0.0


def ndcg_at_k(retrieved_doc_ids: Sequence[str], relevant_doc_ids: Sequence[str], k: int) -> float:
    """Binary-relevance nDCG@K on deduplicated document IDs."""
    rel = set(relevant_doc_ids)
    if not rel:
        return 1.0
    dedup = list(dict.fromkeys(retrieved_doc_ids))[:k]
    dcg = sum(
        (1.0 / math.log2(rank + 1))
        for rank, doc_id in enumerate(dedup, start=1)
        if doc_id in rel
    )
    ideal_hits = min(len(rel), k)
    idcg = sum(1.0 / math.log2(rank + 1) for rank in range(1, ideal_hits + 1))
    return (dcg / idcg) if idcg > 0 else 0.0


@dataclass(slots=True)
class EvalSummary:
    """Aggregated retrieval + grounding evaluation metrics for one mode."""

    mode: str
    top_k: int
    recall_at_k: float
    mrr: float
    ndcg_at_k: float
    citation_validity: float
    abstention_accuracy: float
    acl_leak_count: int
    per_query_details: list[dict[str, Any]] = field(default_factory=list)


def evaluate_retrieval_and_rag(
    pipeline: RAGPipeline,
    queries: Sequence[dict[str, Any]],
    *,
    mode: Literal["bm25", "vector", "hybrid"],
    top_k: int = 3,
) -> EvalSummary:
    """Evaluate `bm25`, `vector`, or `hybrid` across answerable, ACL, and out-of-corpus queries."""
    recalls: list[float] = []
    rrs: list[float] = []
    ndcgs: list[float] = []
    citation_ok = 0
    citation_total = 0
    abstain_ok = 0
    abstain_total = 0
    acl_leaks = 0
    details: list[dict[str, Any]] = []

    for q in queries:
        ctx = AccessContext(tenant_id=q["tenant_id"], roles=tuple(q["roles"]))
        res = pipeline.answer(q["query"], access=ctx, mode=mode, top_k=top_k, filter_mode="pre")
        doc_ids = list(dict.fromkeys(h.chunk.doc_id for h in res.hits))
        forbidden = set(q.get("forbidden_doc_ids") or [])
        leaked = bool(forbidden.intersection(doc_ids)) or any(
            not ctx.can_read(h.chunk) for h in res.hits
        )
        if leaked:
            acl_leaks += 1

        if q["answerable"]:
            rel = q["relevant_doc_ids"]
            recalls.append(recall_at_k(doc_ids, rel, top_k))
            rrs.append(reciprocal_rank(doc_ids, rel))
            ndcgs.append(ndcg_at_k(doc_ids, rel, top_k))
            citation_total += 1
            if not res.abstained and res.citation_check.valid:
                citation_ok += 1
        else:
            abstain_total += 1
            if res.abstained and not leaked:
                abstain_ok += 1

        details.append(
            {
                "id": q["id"],
                "category": q["category"],
                "answerable": q["answerable"],
                "top_docs": doc_ids[:top_k],
                "abstained": res.abstained,
                "citation_valid": res.citation_check.valid,
                "leaked": leaked,
            }
        )

    return EvalSummary(
        mode=mode,
        top_k=top_k,
        recall_at_k=sum(recalls) / len(recalls) if recalls else 0.0,
        mrr=sum(rrs) / len(rrs) if rrs else 0.0,
        ndcg_at_k=sum(ndcgs) / len(ndcgs) if ndcgs else 0.0,
        citation_validity=citation_ok / citation_total if citation_total else 1.0,
        abstention_accuracy=abstain_ok / abstain_total if abstain_total else 1.0,
        acl_leak_count=acl_leaks,
        per_query_details=details,
    )


def compare_prefilter_vs_postfilter(
    retriever: HybridRetriever,
    query: str,
    *,
    access: AccessContext,
    top_k: int = 2,
    mode: Literal["bm25", "vector", "hybrid"] = "bm25",
) -> dict[str, Any]:
    """Compare returned count and doc IDs under pre-filtering vs post-filtering."""
    pre_hits = retriever.search(query, access=access, mode=mode, top_k=top_k, filter_mode="pre")
    post_hits = retriever.search(query, access=access, mode=mode, top_k=top_k, filter_mode="post")
    return {
        "query": query,
        "tenant_id": access.tenant_id,
        "roles": list(access.roles),
        "requested_top_k": top_k,
        "pre_count": len(pre_hits),
        "pre_chunk_ids": [h.chunk.chunk_id for h in pre_hits],
        "post_count": len(post_hits),
        "post_chunk_ids": [h.chunk.chunk_id for h in post_hits],
    }
