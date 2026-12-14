"""CLI entry point for Lab 03: From-scratch Hybrid RAG.

Run offline:
    python -m labs.lab03_hybrid_rag.run --mock

Run against any OpenAI-compatible endpoint:
    OPENAI_API_KEY=... python -m labs.lab03_hybrid_rag.run --live
"""

from __future__ import annotations

import argparse
from typing import Sequence

from labs.common.llm_client import build_client_from_args, configure_utf8_stdout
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
    create_rag_mock_client,
    evaluate_retrieval_and_rag,
    load_eval_queries,
)
from labs.lab03_hybrid_rag.retriever import AccessContext, HybridRetriever


def main(argv: Sequence[str] | None = None) -> int:
    configure_utf8_stdout()
    parser = argparse.ArgumentParser(description="Lab 03: From-scratch Hybrid RAG")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--mock", action="store_true", help="Run deterministic offline mock mode (default)")
    mode.add_argument("--live", action="store_true", help="Call live OpenAI-compatible API via env vars")
    parser.add_argument("--top-k", type=int, default=2, help="Top-K chunks for retrieval evaluation")
    parser.add_argument("--rrf-k", type=int, default=60, help="RRF smoothing constant k")
    args = parser.parse_args(argv)

    docs = load_corpus()
    queries = load_eval_queries()
    client = build_client_from_args(live=args.live, mock_client=create_rag_mock_client())
    mode_label = "LIVE" if args.live else "MOCK"

    print(f"=== Lab 03: From-Scratch Hybrid RAG [{mode_label}] ===")
    print(f"Corpus: {len(docs)} documents | Eval Queries: {len(queries)} | Top-K: {args.top_k} | RRF k: {args.rrf_k}")
    print()

    # 1. Compare 4 chunking strategies
    fixed_all = [c for d in docs for c in fixed_chunk(d)]
    rec_all = [c for d in docs for c in recursive_chunk(d)]
    md_all = [c for d in docs for c in markdown_heading_chunk(d)]
    parents: list[Chunk] = []
    children: list[Chunk] = []
    for d in docs:
        p_list, c_list = parent_child_chunk(d)
        parents.extend(p_list)
        children.extend(c_list)

    print("[1] Chunking Strategy Comparison")
    print(f"  {'Strategy':<20} | {'Chunks':>7} | {'Avg Chars':>9}")
    print(f"  {'-'*20}-+-{'-'*7}-+-{'-'*9}")
    for name, items in (
        ("fixed", fixed_all),
        ("recursive", rec_all),
        ("markdown_heading", md_all),
        ("parent (context)", parents),
        ("child (retrieval)", children),
    ):
        avg_len = sum(len(c.text) for c in items) / len(items) if items else 0.0
        print(f"  {name:<20} | {len(items):>7d} | {avg_len:>9.1f}")
    print()

    # Build HybridRetriever on small child chunks + parent expansion map
    parent_map = {p.chunk_id: p for p in parents}
    retriever = HybridRetriever(children, rrf_k=args.rrf_k)
    pipeline = RAGPipeline(retriever, parent_map=parent_map, client=client)

    # 2. BM25 vs Vector vs Hybrid RRF evaluation
    print(f"[2] Retrieval & Grounding Evaluation (Top-K={args.top_k}, Pre-Filter ACL)")
    print(
        f"  {'Mode':<8} | {'Recall@K':>8} | {'MRR':>7} | {'nDCG@K':>7} | "
        f"{'CiteValid':>9} | {'AbstainAcc':>10} | {'ACL Leaks':>9}"
    )
    print(
        f"  {'-'*8}-+-{'-'*8}-+-{'-'*7}-+-{'-'*7}-+-{'-'*9}-+-{'-'*10}-+-{'-'*9}"
    )
    summaries = {}
    for ret_mode in ("bm25", "vector", "hybrid"):
        s = evaluate_retrieval_and_rag(pipeline, queries, mode=ret_mode, top_k=args.top_k)
        summaries[ret_mode] = s
        print(
            f"  {s.mode:<8} | {s.recall_at_k*100:>7.1f}% | {s.mrr:>7.3f} | {s.ndcg_at_k:>7.3f} | "
            f"{s.citation_validity*100:>8.1f}% | {s.abstention_accuracy*100:>9.1f}% | {s.acl_leak_count:>9d}"
        )
    print()

    # 3. Pre-filtering vs Post-filtering ACL demonstration
    print("[3] Pre-Filter vs Post-Filter Under Tight Multi-Tenant ACL")
    acl_demo = compare_prefilter_vs_postfilter(
        retriever,
        "SLA 故障赔付比例 定制 准备金",
        access=AccessContext(tenant_id="tenant_a", roles=("support",)),
        top_k=2,
        mode="bm25",
    )
    print(f"  Caller: tenant={acl_demo['tenant_id']}, roles={acl_demo['roles']}, requested_top_k={acl_demo['requested_top_k']}")
    print(f"  Pre-Filter  returned {acl_demo['pre_count']}/{acl_demo['requested_top_k']} -> {acl_demo['pre_chunk_ids']}")
    print(f"  Post-Filter returned {acl_demo['post_count']}/{acl_demo['requested_top_k']} -> {acl_demo['post_chunk_ids']}")
    print()

    # 4. Sample grounded answer vs abstention
    print("[4] Sample Grounded Answers & Abstention")
    samples = [
        ("ERR-4209 报错如何处理？", AccessContext("tenant_a", ("support",))),
        ("查询 FIN-POOL-A88 准备金账户余额", AccessContext("tenant_a", ("support",))),
        ("公司食堂每周三晚餐菜单是什么？", AccessContext("tenant_a", ("support",))),
    ]
    for q_text, ctx in samples:
        ans = pipeline.answer(q_text, access=ctx, mode="hybrid", top_k=args.top_k)
        status = "ABSTAIN" if ans.abstained else "GROUNDED"
        print(f"  [{status}] Q: {q_text}")
        print(f"           A: {ans.answer}")
        print(f"           citations={list(ans.citation_check.cited_ids)} valid={ans.citation_check.valid} reason={ans.reason}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
