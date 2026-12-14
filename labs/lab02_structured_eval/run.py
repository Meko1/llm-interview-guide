"""CLI entry point for Lab 02: Structured Output & EDD Evaluation.

Run offline:
    python -m labs.lab02_structured_eval.run --mock

Run against any OpenAI-compatible endpoint:
    OPENAI_API_KEY=... python -m labs.lab02_structured_eval.run --live
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Sequence

from labs.common.llm_client import (
    DEFAULT_PRICING,
    OpenAICompatibleClient,
    configure_utf8_stdout,
)
from labs.lab02_structured_eval.eval_runner import (
    DEFAULT_DATASET_PATH,
    EvalGateThresholds,
    create_mock_client_v1,
    create_mock_client_v2,
    evaluate_gate,
    format_diff_table,
    load_dataset,
    run_eval_suite,
)


def main(argv: Sequence[str] | None = None) -> int:
    configure_utf8_stdout()
    parser = argparse.ArgumentParser(description="Lab 02: Structured Output & EDD Evaluation")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--mock", action="store_true", help="Run deterministic offline mock mode (default)")
    mode.add_argument("--live", action="store_true", help="Call live OpenAI-compatible API via env vars")
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET_PATH, help="Path to JSON dataset")
    parser.add_argument("--max-retries", type=int, default=2, help="Max schema repair retries per case")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Return exit code 1 if candidate v2 fails the CI Evaluation Gate",
    )
    args = parser.parse_args(argv)

    dataset = load_dataset(args.dataset)
    pricing = DEFAULT_PRICING["gpt-4o-mini"]
    thresholds = EvalGateThresholds()

    if args.live:
        client_v1 = OpenAICompatibleClient()
        client_v2 = OpenAICompatibleClient()
        mode_label = "LIVE"
    else:
        client_v1 = create_mock_client_v1()
        client_v2 = create_mock_client_v2()
        mode_label = "MOCK"

    print(f"=== Lab 02: Structured Output & EDD Evaluation [{mode_label}] ===")
    print(f"Dataset: {args.dataset.name} ({len(dataset)} cases) | Max repair retries: {args.max_retries}")
    print()

    report_v1 = run_eval_suite(
        "v1-baseline",
        client_v1,
        dataset,
        prompt_version="v1",
        max_retries=args.max_retries,
        pricing=pricing,
    )
    report_v2 = run_eval_suite(
        "v2-candidate",
        client_v2,
        dataset,
        prompt_version="v2",
        max_retries=args.max_retries,
        pricing=pricing,
    )

    print("[1] Per-Case Hard Assert & Soft Check Breakdown")
    print(f"  {'ID':<6} | {'Tag':<24} | {'v1 (schema/fields/try)':<22} | {'v2 (schema/fields/try)':<22} | {'Soft v2':<7}")
    print(f"  {'-'*6}-+-{'-'*24}-+-{'-'*22}-+-{'-'*22}-+-{'-'*7}")
    for r1, r2 in zip(report_v1.case_results, report_v2.case_results):
        s1 = f"{'OK' if r1.schema_passed else 'FAIL':<4} {r1.field_matches}/{r1.field_total} (att={r1.attempts})"
        s2 = f"{'OK' if r2.schema_passed else 'FAIL':<4} {r2.field_matches}/{r2.field_total} (att={r2.attempts})"
        soft2 = "OK" if r2.soft_passed else "WARN"
        print(f"  {r1.case_id:<6} | {r1.tag:<24} | {s1:<22} | {s2:<22} | {soft2:<7}")
    print()

    print("[2] Highlighted v1 Failure Samples (Diagnosed Before Promotion)")
    for r1 in report_v1.case_results:
        if r1.mismatched_fields:
            print(f"  - {r1.case_id} ({r1.tag}): {r1.mismatched_fields[0]}")
    print()

    print("[3] Baseline (v1) vs Candidate (v2) Diff & CI Gate")
    print(format_diff_table(report_v1, report_v2, thresholds))

    passed_v2, _ = evaluate_gate(report_v2, thresholds)
    if args.strict and not passed_v2:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
