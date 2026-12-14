"""From-scratch BM25, TF-IDF cosine vector index, RRF fusion, and ACL filtering."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
import math
import re
from typing import Iterable, Literal, Sequence

from labs.lab03_hybrid_rag.chunker import Chunk

# Preserve hyphenated identifiers like ERR-4209, SKU-GW-900X, FIN-POOL-A88 intact
_CODE_OR_WORD_RE = re.compile(r"[A-Za-z0-9]+(?:[-_.][A-Za-z0-9]+)*")
_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")

# Lightweight semantic concept projection used ONLY by the offline TF-IDF cosine index
# to approximate dense embedding synonymy without external weights. In production,
# replace TFIDFVectorIndex with a neural embedding model (e.g., bge-m3 / text-embedding-3).
_CONCEPT_MAP: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("concept:auth_mfa", ("二次验证", "动态口令", "恢复码", "换手机", "更换手机", "遗失设备", "解绑", "mfa", "验证码")),
    ("concept:key_rotation", ("轮换", "定期更换", "密钥", "令牌", "双活", "api key", "过期")),
    ("concept:refund_window", ("退货", "退款", "无理由", "原路返还", "退钱", "返款", "撤单", "签收")),
    ("concept:refund_limit", ("上限", "限额", "额度", "二级审批", "财务审批", "幂等")),
    ("concept:warranty_swap", ("换新", "更换", "故障", "质量问题", "坏了", "折旧", "整备")),
    ("concept:sla_uptime", ("可用性", "停机", "宕机", "承诺", "赔付", "赔偿", "抵扣", "代金券", "sla", "中断")),
    ("concept:hardware_power", ("供电", "电源", "功耗", "耗电", "宽温", "工作温度", "防水", "防护", "无风扇")),
    ("concept:discount_secret", ("底价", "折扣", "打折", "押金", "准备金", "年框", "cfo", "机密")),
    ("concept:tls_cert", ("证书", "握手", "指纹", "mtls", "tls", "ca")),
    ("concept:conn_limit", ("并发", "连接池", "长连接", "槽位", "耗尽", "扩容", "keep-alive")),
    ("concept:timeout_ttft", ("超时", "首字", "响应慢", "摘除", "健康探测")),
)


@dataclass(frozen=True, slots=True)
class AccessContext:
    """Caller identity enforced on every retrieval query."""

    tenant_id: str
    roles: tuple[str, ...]

    def can_read(self, chunk: Chunk) -> bool:
        if chunk.tenant_id != self.tenant_id:
            return False
        return bool(set(self.roles).intersection(chunk.acl_roles))


@dataclass(frozen=True, slots=True)
class SearchHit:
    """Single ranked retrieval result."""

    chunk: Chunk
    score: float
    rank: int
    source: str
    bm25_score: float = 0.0
    vector_score: float = 0.0


def tokenize_lexical(text: str) -> list[str]:
    """CJK bigram + intact alphanumeric/error-code tokenizer for exact BM25 matching."""
    lowered = text.lower()
    tokens: list[str] = []

    for match in _CODE_OR_WORD_RE.finditer(lowered):
        tok = match.group(0)
        tokens.append(tok)

    for run in _CJK_RUN_RE.findall(text):
        if len(run) == 1:
            tokens.append(run)
        else:
            for i in range(len(run) - 1):
                tokens.append(run[i : i + 2])
    return tokens


def tokenize_semantic(text: str) -> dict[str, float]:
    """Build weighted semantic-proxy term bag (char unigrams/bigrams + concept buckets).

    Unlike lexical BM25, exact opaque codes are down-weighted slightly while
    concept projections carry strong weight — mimicking dense embedding behavior
    where paraphrases score high but rare error/SKU IDs benefit from BM25.
    """
    lowered = text.lower()
    weights: dict[str, float] = defaultdict(float)

    for run in _CJK_RUN_RE.findall(text):
        for i in range(len(run)):
            weights[f"c1:{run[i]}"] += 0.35
            if i + 1 < len(run):
                weights[f"c2:{run[i:i+2]}"] += 0.65

    for match in _CODE_OR_WORD_RE.finditer(lowered):
        tok = match.group(0)
        # Alpha words get moderate weight; opaque digit-heavy codes get lower weight
        # to reflect how dense encoders under-index exact serial/error codes.
        has_digits = any(ch.isdigit() for ch in tok)
        weights[f"w:{tok}"] += 0.25 if has_digits else 0.7

    for concept, triggers in _CONCEPT_MAP:
        hits = sum(1 for trig in triggers if trig in lowered)
        if hits > 0:
            weights[concept] += 2.2 * (1.0 + math.log1p(hits))

    return dict(weights)


class BM25Index:
    """Okapi BM25 lexical index implemented from scratch (`k1=1.5, b=0.75`)."""

    def __init__(self, chunks: Sequence[Chunk], *, k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self.chunks: list[Chunk] = list(chunks)
        self._chunk_tfs: list[Counter[str]] = []
        self._doc_lens: list[int] = []
        self._df: Counter[str] = Counter()

        for chunk in self.chunks:
            toks = tokenize_lexical(chunk.text)
            tf = Counter(toks)
            self._chunk_tfs.append(tf)
            self._doc_lens.append(len(toks))
            for term in tf.keys():
                self._df[term] += 1

        self.n_docs = len(self.chunks)
        self.avg_dl = (sum(self._doc_lens) / self.n_docs) if self.n_docs else 0.0

    def _idf(self, term: str) -> float:
        df = self._df.get(term, 0)
        if df == 0:
            return 0.0
        # Standard Lucene/BM25+ safe IDF >= 0
        return math.log(1.0 + (self.n_docs - df + 0.5) / (df + 0.5))

    def score_index(self, query_tokens: Sequence[str], doc_idx: int) -> float:
        tf_map = self._chunk_tfs[doc_idx]
        dl = self._doc_lens[doc_idx]
        if dl == 0 or self.avg_dl == 0:
            return 0.0
        score = 0.0
        for term in query_tokens:
            tf = tf_map.get(term, 0)
            if tf == 0:
                continue
            idf = self._idf(term)
            denom = tf + self.k1 * (1.0 - self.b + self.b * (dl / self.avg_dl))
            score += idf * (tf * (self.k1 + 1.0)) / denom
        return score

    def search(
        self,
        query: str,
        *,
        top_k: int = 5,
        allowed_indices: Iterable[int] | None = None,
    ) -> list[SearchHit]:
        q_tokens = tokenize_lexical(query)
        indices = range(self.n_docs) if allowed_indices is None else allowed_indices
        scored: list[tuple[float, int]] = []
        for idx in indices:
            s = self.score_index(q_tokens, idx)
            if s > 0.0:
                scored.append((s, idx))
        scored.sort(key=lambda pair: (-pair[0], self.chunks[pair[1]].chunk_id))
        return [
            SearchHit(
                chunk=self.chunks[idx],
                score=round(score, 6),
                rank=rank,
                source="bm25",
                bm25_score=round(score, 6),
            )
            for rank, (score, idx) in enumerate(scored[:top_k], start=1)
        ]


class TFIDFVectorIndex:
    """Sublinear TF-IDF cosine similarity index acting as zero-dependency vector retriever."""

    def __init__(self, chunks: Sequence[Chunk]) -> None:
        self.chunks: list[Chunk] = list(chunks)
        self.n_docs = len(self.chunks)
        raw_bags = [tokenize_semantic(c.text) for c in self.chunks]
        df: Counter[str] = Counter()
        for bag in raw_bags:
            for term in bag.keys():
                df[term] += 1

        self._idf: dict[str, float] = {
            term: math.log((self.n_docs + 1.0) / (freq + 1.0)) + 1.0
            for term, freq in df.items()
        }
        self._vectors: list[dict[str, float]] = [self._to_unit_vec(bag) for bag in raw_bags]

    def _to_unit_vec(self, bag: dict[str, float]) -> dict[str, float]:
        vec: dict[str, float] = {}
        norm_sq = 0.0
        for term, weight in bag.items():
            idf = self._idf.get(term)
            if idf is None or weight <= 0.0:
                continue
            val = (1.0 + math.log(weight)) * idf if weight >= 1.0 else weight * idf
            vec[term] = val
            norm_sq += val * val
        if norm_sq <= 0.0:
            return {}
        inv_norm = 1.0 / math.sqrt(norm_sq)
        return {t: v * inv_norm for t, v in vec.items()}

    @staticmethod
    def _dot(a: dict[str, float], b: dict[str, float]) -> float:
        if len(a) > len(b):
            a, b = b, a
        return sum(val * b[t] for t, val in a.items() if t in b)

    def search(
        self,
        query: str,
        *,
        top_k: int = 5,
        allowed_indices: Iterable[int] | None = None,
    ) -> list[SearchHit]:
        q_vec = self._to_unit_vec(tokenize_semantic(query))
        if not q_vec:
            return []
        indices = range(self.n_docs) if allowed_indices is None else allowed_indices
        scored: list[tuple[float, int]] = []
        for idx in indices:
            sim = self._dot(q_vec, self._vectors[idx])
            if sim > 0.0:
                scored.append((sim, idx))
        scored.sort(key=lambda pair: (-pair[0], self.chunks[pair[1]].chunk_id))
        return [
            SearchHit(
                chunk=self.chunks[idx],
                score=round(score, 6),
                rank=rank,
                source="vector",
                vector_score=round(score, 6),
            )
            for rank, (score, idx) in enumerate(scored[:top_k], start=1)
        ]


def reciprocal_rank_fusion(
    ranked_lists: Sequence[Sequence[SearchHit]],
    *,
    k: int = 60,
    top_k: int = 5,
) -> list[SearchHit]:
    """Merge ranked hit lists using Reciprocal Rank Fusion: `sum(1 / (k + rank))`."""
    fused_scores: dict[str, float] = defaultdict(float)
    chunk_by_id: dict[str, Chunk] = {}
    bm25_by_id: dict[str, float] = defaultdict(float)
    vec_by_id: dict[str, float] = defaultdict(float)

    for hits in ranked_lists:
        for hit in hits:
            cid = hit.chunk.chunk_id
            chunk_by_id[cid] = hit.chunk
            fused_scores[cid] += 1.0 / (k + hit.rank)
            if hit.bm25_score > bm25_by_id[cid]:
                bm25_by_id[cid] = hit.bm25_score
            if hit.vector_score > vec_by_id[cid]:
                vec_by_id[cid] = hit.vector_score

    ordered = sorted(fused_scores.items(), key=lambda kv: (-kv[1], kv[0]))
    return [
        SearchHit(
            chunk=chunk_by_id[cid],
            score=round(score, 6),
            rank=rank,
            source="hybrid_rrf",
            bm25_score=bm25_by_id[cid],
            vector_score=vec_by_id[cid],
        )
        for rank, (cid, score) in enumerate(ordered[:top_k], start=1)
    ]


class HybridRetriever:
    """Unified retriever supporting BM25, Vector, Hybrid RRF, and pre/post ACL filtering."""

    def __init__(
        self,
        chunks: Sequence[Chunk],
        *,
        bm25_k1: float = 1.5,
        bm25_b: float = 0.75,
        rrf_k: int = 60,
    ) -> None:
        self.chunks = list(chunks)
        self.rrf_k = rrf_k
        self.bm25 = BM25Index(self.chunks, k1=bm25_k1, b=bm25_b)
        self.vector = TFIDFVectorIndex(self.chunks)

    def _authorized_indices(self, access: AccessContext) -> list[int]:
        return [i for i, chunk in enumerate(self.chunks) if access.can_read(chunk)]

    def search(
        self,
        query: str,
        *,
        access: AccessContext,
        mode: Literal["bm25", "vector", "hybrid"] = "hybrid",
        top_k: int = 3,
        filter_mode: Literal["pre", "post"] = "pre",
    ) -> list[SearchHit]:
        """Retrieve ranked chunks under strict tenant + role authorization.

        - `pre`: filter index candidates BEFORE Top-K scoring (preserves Top-K recall).
        - `post`: run global Top-K scoring FIRST, then drop unauthorized hits
          (demonstrates how post-filtering starves recall under tight ACLs).
        """
        if filter_mode == "pre":
            allowed = self._authorized_indices(access)
            if not allowed:
                return []
            if mode == "bm25":
                return self.bm25.search(query, top_k=top_k, allowed_indices=allowed)
            if mode == "vector":
                return self.vector.search(query, top_k=top_k, allowed_indices=allowed)
            candidate_k = max(top_k * 3, 8)
            bm25_hits = self.bm25.search(query, top_k=candidate_k, allowed_indices=allowed)
            vec_hits = self.vector.search(query, top_k=candidate_k, allowed_indices=allowed)
            return reciprocal_rank_fusion([bm25_hits, vec_hits], k=self.rrf_k, top_k=top_k)

        # Post-filter: take global Top-K first, then discard unauthorized entries
        if mode == "bm25":
            raw_hits = self.bm25.search(query, top_k=top_k, allowed_indices=None)
        elif mode == "vector":
            raw_hits = self.vector.search(query, top_k=top_k, allowed_indices=None)
        else:
            bm25_hits = self.bm25.search(query, top_k=top_k, allowed_indices=None)
            vec_hits = self.vector.search(query, top_k=top_k, allowed_indices=None)
            raw_hits = reciprocal_rank_fusion([bm25_hits, vec_hits], k=self.rrf_k, top_k=top_k)

        filtered = [h for h in raw_hits if access.can_read(h.chunk)]
        return [
            SearchHit(
                chunk=h.chunk,
                score=h.score,
                rank=idx,
                source=h.source,
                bm25_score=h.bm25_score,
                vector_score=h.vector_score,
            )
            for idx, h in enumerate(filtered, start=1)
        ]
