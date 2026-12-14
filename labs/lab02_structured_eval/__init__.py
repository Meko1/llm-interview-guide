"""Lab 02: Structured JSON Schema validation, retry repair loop, and EDD evaluation."""

from __future__ import annotations

from .eval_runner import (
    CaseResult,
    EvalGateThresholds,
    SuiteReport,
    TICKET_SCHEMA,
    build_prompt_messages,
    create_mock_client_v1,
    create_mock_client_v2,
    evaluate_gate,
    format_diff_table,
    load_dataset,
    run_eval_suite,
)
from .schema_validator import (
    ExtractionResult,
    ValidationErrorItem,
    extract_json_text,
    extract_with_retry,
    validate_json_schema,
)

__all__ = [
    "CaseResult",
    "EvalGateThresholds",
    "ExtractionResult",
    "SuiteReport",
    "TICKET_SCHEMA",
    "ValidationErrorItem",
    "build_prompt_messages",
    "create_mock_client_v1",
    "create_mock_client_v2",
    "evaluate_gate",
    "extract_json_text",
    "extract_with_retry",
    "format_diff_table",
    "load_dataset",
    "run_eval_suite",
    "validate_json_schema",
]
