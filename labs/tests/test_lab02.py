"""Unit and integration tests for Lab 02: JSON Schema validator and EDD evaluation."""

from __future__ import annotations

import contextlib
import io
import json
import unittest

from labs.common.llm_client import MockLLMClient, MockResponseSpec
from labs.lab02_structured_eval.eval_runner import (
    EvalGateThresholds,
    TICKET_SCHEMA,
    create_mock_client_v1,
    create_mock_client_v2,
    evaluate_gate,
    format_diff_table,
    load_dataset,
    run_eval_suite,
)
from labs.lab02_structured_eval.run import main as lab02_main
from labs.lab02_structured_eval.schema_validator import (
    extract_json_text,
    extract_with_retry,
    validate_json_schema,
)


class TestSchemaValidator(unittest.TestCase):
    def test_valid_ticket_passes(self) -> None:
        sample = {
            "ticket_id": "TC-01",
            "category": "shipping",
            "priority": "medium",
            "order_id": None,
            "refund_amount": 0,
            "needs_human_review": False,
            "confidence": 0.85,
            "summary": "物流停滞待核查",
            "issues": ["物流停滞"],
        }
        self.assertEqual(validate_json_schema(sample, TICKET_SCHEMA), [])

    def test_bool_not_treated_as_number_or_integer(self) -> None:
        schema = {"type": "object", "properties": {"n": {"type": "number"}, "i": {"type": "integer"}}}
        errs = validate_json_schema({"n": True, "i": False}, schema)
        self.assertEqual(len(errs), 2)
        self.assertTrue(all(e.rule == "type" for e in errs))

    def test_reports_multiple_actionable_errors(self) -> None:
        bad = {
            "ticket_id": "X",  # minLength 2
            "category": "invalid_cat",  # enum
            "priority": "high",
            "order_id": "ORD-12345",
            "refund_amount": 99999,  # > maximum 50000
            "needs_human_review": "no",  # type boolean
            "confidence": -0.2,  # < minimum 0.0
            "summary": "短",  # minLength 4
            # missing `issues` (required)
            "extra_field": 123,  # additionalProperties false
        }
        errs = validate_json_schema(bad, TICKET_SCHEMA)
        rules = {e.rule for e in errs}
        self.assertEqual(
            rules,
            {"minLength", "enum", "maximum", "type", "minimum", "required", "additionalProperties"},
        )

    def test_extract_json_text_from_fences_and_prose(self) -> None:
        fenced = '下面是结果：\n```json\n{"a": 1, "b": "ok"}\n```\n请查收。'
        self.assertEqual(json.loads(extract_json_text(fenced)), {"a": 1, "b": "ok"})

        prose = 'Answer: {"nested": {"k": "v}brace"}, "n": 2} trailing text'
        self.assertEqual(json.loads(extract_json_text(prose))["n"], 2)

    def test_extract_with_retry_repairs_invalid_output(self) -> None:
        schema = {
            "type": "object",
            "required": ["amount"],
            "additionalProperties": False,
            "properties": {"amount": {"type": "number", "minimum": 0}},
        }
        client = MockLLMClient(
            responses=[
                MockResponseSpec(content="not valid json at all"),
                MockResponseSpec(content='{"amount": -10}'),
                MockResponseSpec(content='```json\n{"amount": 42.5}\n```'),
            ]
        )
        res = extract_with_retry(client, [{"role": "user", "content": "go"}], schema, max_retries=2)
        self.assertTrue(res.success)
        self.assertEqual(res.attempts, 3)
        self.assertEqual(res.data, {"amount": 42.5})

    def test_extract_with_retry_exhausts_budget(self) -> None:
        schema = {"type": "object", "required": ["x"], "properties": {"x": {"type": "integer"}}}
        client = MockLLMClient(responses=['{"x": "bad"}', '{"x": "still-bad"}'])
        res = extract_with_retry(client, [{"role": "user", "content": "go"}], schema, max_retries=1)
        self.assertFalse(res.success)
        self.assertIsNone(res.data)
        self.assertEqual(res.attempts, 2)
        self.assertEqual(res.errors[0].rule, "type")


class TestEvalRunner(unittest.TestCase):
    def test_golden_dataset_has_10_cases_and_v2_beats_v1_gate(self) -> None:
        ds = load_dataset()
        self.assertEqual(len(ds), 10)
        thresholds = EvalGateThresholds()

        r1 = run_eval_suite("v1", create_mock_client_v1(), ds, prompt_version="v1")
        r2 = run_eval_suite("v2", create_mock_client_v2(), ds, prompt_version="v2")

        ok1, reasons1 = evaluate_gate(r1, thresholds)
        ok2, reasons2 = evaluate_gate(r2, thresholds)
        self.assertFalse(ok1)
        self.assertGreater(len(reasons1), 0)
        self.assertTrue(ok2, f"v2 unexpectedly failed gate: {reasons2}")
        self.assertEqual(r2.schema_pass_rate, 1.0)
        self.assertEqual(r2.field_accuracy, 1.0)
        self.assertEqual(r2.abstention_accuracy, 1.0)
        self.assertGreater(r2.total_retries, 0)  # TC-09 repaired via retry loop

        table = format_diff_table(r1, r2, thresholds)
        self.assertIn("Baseline  (v1) CI Gate: FAIL", table)
        self.assertIn("Candidate (v2) CI Gate: PASS", table)

    def test_cli_mock_strict_passes(self) -> None:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = lab02_main(["--mock", "--strict"])
        self.assertEqual(code, 0)
        self.assertIn("Candidate (v2) CI Gate: PASS", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
