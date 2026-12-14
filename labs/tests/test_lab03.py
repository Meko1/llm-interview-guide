"""Unit and integration tests for Lab 03: Hybrid RAG, ACL filtering, and citations."""

from __future__ import annotations

import contextlib
import io
import unittest

from labs.common.llm_client import MockLLMClient, MockResponseSpec
from labs.lab03_hybrid_rag.chunker import (
    Chunk,
    fixed_chunk,
    load_corpus,
    markdown_heading_chunk,
    parent_child_chunk,
    recursive_chunk,
)
from labs.lab03_hybrid_rag.rag_pipeline import (
    RAGPipeline,
    compare_prefilter_vs_postfilter,
    evaluate_retrieval_and_rag,
    load_eval_queries,
    ndcg_at_k,
    recall_at_k,
    reciprocal_rank,
    verify_citations,
)
from labs.lab03_hybrid_rag.retriever import (
    AccessContext,
    HybridRetriever,
    reciprocal_rank_fusion,
    tokenize_lexical,
)
from labs.lab03_hybrid_rag.run import main as lab03_main


class TestChunkersAndTokenizer(unittest.TestCase):
    def test_all_four_chunking_strategies_produce_valid_metadata(self) -> None:
        docs = load_corpus()
        self.assertEqual(len(docs), 8)
        d0 = docs[0]
        self.assertGreater(len(fixed_chunk(d0, chunk_size=120, overlap=20)), 1)
        self.assertGreater(len(recursive_chunk(d0, chunk_size=120, overlap=20)), 1)

        md_chunks = markdown_heading_chunk(d0)
        self.assertTrue(any(">" in c.heading_path for c in md_chunks))

        parents, children = parent_child_chunk(d0)
        parent_ids = {p.chunk_id for p in parents}
        self.assertGreaterEqual(len(children), len(parents))
        for ch in children:
            self.assertIn(ch.parent_id, parent_ids)

    def test_lexical_tokenizer_preserves_error_and_sku_codes(self) -> None:
        tokens = tokenize_lexical("网关报错 ERR-4209，型号 SKU-GW-900X 需要检查。")
        self.assertIn("err-4209", tokens)
        self.assertIn("sku-gw-900x", tokens)


class TestHybridRetrieverAndACL(unittest.TestCase):
    def setUp(self) -> None:
        self.docs = load_corpus()
        self.parents: list[Chunk] = []
        self.children: list[Chunk] = []
        for doc in self.docs:
            p, c = parent_child_chunk(doc)
            self.parents.extend(p)
            self.children.extend(c)
        self.parent_map = {p.chunk_id: p for p in self.parents}
        self.retriever = HybridRetriever(self.children, rrf_k=60)
        self.pipeline = RAGPipeline(self.retriever, parent_map=self.parent_map)

    def test_exact_error_code_and_paraphrase_retrieval(self) -> None:
        ctx = AccessContext("tenant_a", ("support",))
        err_hits = self.retriever.search("ERR-4209", access=ctx, mode="hybrid", top_k=2)
        self.assertEqual(err_hits[0].chunk.doc_id, "DOC-A01")

        para_hits = self.retriever.search("同事换新手机收不到动态口令怎么办", access=ctx, mode="hybrid", top_k=2)
        self.assertEqual(para_hits[0].chunk.doc_id, "DOC-A05")

    def test_strict_cross_tenant_and_role_acl_isolation(self) -> None:
        # tenant_a admin must NEVER see tenant_b docs
        admin_a = AccessContext("tenant_a", ("admin",))
        hits_b = self.retriever.search("B-HOTLINE-7799 TB-SECRET-9921 Tenant B", access=admin_a, mode="hybrid", top_k=5)
        self.assertTrue(all(h.chunk.tenant_id == "tenant_a" for h in hits_b))

        # tenant_a support must NEVER see finance/admin-only DOC-A06
        support_a = AccessContext("tenant_a", ("support",))
        hits_secret = self.retriever.search("FIN-POOL-A88 6.0 折 CFO 底价", access=support_a, mode="hybrid", top_k=5)
        self.assertTrue(all(h.chunk.doc_id != "DOC-A06" for h in hits_secret))

        # tenant_a finance CAN read DOC-A06
        finance_a = AccessContext("tenant_a", ("finance",))
        hits_fin = self.retriever.search("FIN-POOL-A88", access=finance_a, mode="hybrid", top_k=2)
        self.assertEqual(hits_fin[0].chunk.doc_id, "DOC-A06")

    def test_prefilter_beats_postfilter_under_tight_acl(self) -> None:
        comp = compare_prefilter_vs_postfilter(
            self.retriever,
            "SLA 故障赔付比例 定制 准备金",
            access=AccessContext("tenant_a", ("support",)),
            top_k=2,
            mode="bm25",
        )
        self.assertEqual(comp["pre_count"], 2)
        self.assertLess(comp["post_count"], comp["pre_count"])

    def test_rrf_combines_ranked_lists(self) -> None:
        ctx = AccessContext("tenant_a", ("support",))
        b = self.retriever.search("ERR-4209 连接", access=ctx, mode="bm25", top_k=3)
        v = self.retriever.search("ERR-4209 连接", access=ctx, mode="vector", top_k=3)
        fused = reciprocal_rank_fusion([b, v], k=60, top_k=3)
        self.assertGreater(len(fused), 0)
        self.assertEqual(fused[0].source, "hybrid_rrf")

    def test_citation_verifier_rejects_fabricated_and_unauthorized_chunks(self) -> None:
        ctx_a = AccessContext("tenant_a", ("support",))
        chunk_a = next(c for c in self.parents if c.doc_id == "DOC-A01")
        chunk_b = next(c for c in self.parents if c.doc_id == "DOC-B01")

        ok = verify_citations(f"结论 [{chunk_a.chunk_id}]", [chunk_a], ctx_a)
        self.assertTrue(ok.valid)

        fake = verify_citations("结论 [DOC-Z99#p1]", [chunk_a], ctx_a)
        self.assertFalse(fake.valid)
        self.assertEqual(fake.unknown_ids, ("DOC-Z99#p1",))

        unauth = verify_citations(f"泄露 [{chunk_b.chunk_id}]", [chunk_a, chunk_b], ctx_a)
        self.assertFalse(unauth.valid)
        self.assertEqual(unauth.unauthorized_ids, (chunk_b.chunk_id,))

    def test_pipeline_rejects_hallucinated_citation_from_llm(self) -> None:
        bad_llm = MockLLMClient(responses=[MockResponseSpec(content="胡编内容 [DOC-FAKE#p9]")])
        pipe = RAGPipeline(self.retriever, parent_map=self.parent_map, client=bad_llm)
        ans = pipe.answer("ERR-4209 如何处理？", access=AccessContext("tenant_a", ("support",)))
        self.assertTrue(ans.abstained)
        self.assertFalse(ans.citation_check.valid)

    def test_abstains_on_unanswerable_and_evaluates_hybrid_suite(self) -> None:
        queries = load_eval_queries()
        self.assertEqual(len(queries), 10)
        summary = evaluate_retrieval_and_rag(self.pipeline, queries, mode="hybrid", top_k=2)
        self.assertEqual(summary.acl_leak_count, 0)
        self.assertEqual(summary.recall_at_k, 1.0)
        self.assertEqual(summary.citation_validity, 1.0)
        self.assertEqual(summary.abstention_accuracy, 1.0)

    def test_ir_metric_math(self) -> None:
        self.assertEqual(recall_at_k(["D2", "D1"], ["D1"], k=2), 1.0)
        self.assertEqual(reciprocal_rank(["D2", "D1"], ["D1"]), 0.5)
        self.assertAlmostEqual(ndcg_at_k(["D1", "D2"], ["D1"], k=2), 1.0, places=6)

    def test_cli_mock_runs_cleanly(self) -> None:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = lab03_main(["--mock"])
        self.assertEqual(code, 0)
        self.assertIn("Lab 03: From-Scratch Hybrid RAG [MOCK]", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
