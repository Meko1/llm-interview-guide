"""Pure-Python recursive JSON Schema subset validator and bounded retry extractor."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import re
from typing import Any, Sequence

from labs.common.llm_client import (
    DEFAULT_PRICING,
    BaseLLMClient,
    ModelPricing,
    TokenUsage,
    compute_cost_usd,
)

_FENCE_RE = re.compile(r"```(?:json|JSON)?\s*\r?\n([\s\S]*?)\r?\n```")


@dataclass(frozen=True, slots=True)
class ValidationErrorItem:
    """Actionable single schema violation returned by `validate_json_schema`."""

    path: str
    rule: str
    message: str

    def to_feedback_line(self) -> str:
        return f"- {self.path} [{self.rule}]: {self.message}"


def _matches_type(value: Any, expected: str) -> bool:
    if expected == "null":
        return value is None
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "string":
        return isinstance(value, str)
    if expected == "array":
        return isinstance(value, list)
    if expected == "object":
        return isinstance(value, dict)
    return True


def validate_json_schema(
    instance: Any,
    schema: dict[str, Any],
    path: str = "$",
) -> list[ValidationErrorItem]:
    """Validate `instance` against a JSON Schema subset recursively.

    Supported keywords:
    `type` (single string or union list), `required`, `properties`, `enum`,
    `minimum`, `maximum`, `minLength`, `maxLength`, `items`, `additionalProperties`.
    """
    errors: list[ValidationErrorItem] = []

    expected_type = schema.get("type")
    if expected_type is not None:
        allowed = [expected_type] if isinstance(expected_type, str) else list(expected_type)
        if not any(_matches_type(instance, t) for t in allowed):
            actual = "null" if instance is None else type(instance).__name__
            errors.append(
                ValidationErrorItem(
                    path=path,
                    rule="type",
                    message=f"expected type {allowed}, got {actual} ({instance!r})",
                )
            )
            return errors

    if "enum" in schema:
        allowed_vals = schema["enum"]
        # Prevent True == 1 / False == 0 accidental match in Python `in`
        matched = any(
            (instance is v if isinstance(v, bool) or isinstance(instance, bool) else instance == v)
            for v in allowed_vals
        )
        if not matched:
            errors.append(
                ValidationErrorItem(
                    path=path,
                    rule="enum",
                    message=f"value {instance!r} is not in allowed enum {allowed_vals!r}",
                )
            )

    if isinstance(instance, str):
        min_len = schema.get("minLength")
        if min_len is not None and len(instance) < min_len:
            errors.append(
                ValidationErrorItem(
                    path=path,
                    rule="minLength",
                    message=f"string length {len(instance)} < minimum {min_len}",
                )
            )
        max_len = schema.get("maxLength")
        if max_len is not None and len(instance) > max_len:
            errors.append(
                ValidationErrorItem(
                    path=path,
                    rule="maxLength",
                    message=f"string length {len(instance)} > maximum {max_len}",
                )
            )

    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        minimum = schema.get("minimum")
        if minimum is not None and instance < minimum:
            errors.append(
                ValidationErrorItem(
                    path=path,
                    rule="minimum",
                    message=f"value {instance} < minimum {minimum}",
                )
            )
        maximum = schema.get("maximum")
        if maximum is not None and instance > maximum:
            errors.append(
                ValidationErrorItem(
                    path=path,
                    rule="maximum",
                    message=f"value {instance} > maximum {maximum}",
                )
            )

    if isinstance(instance, list):
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for idx, item in enumerate(instance):
                errors.extend(validate_json_schema(item, item_schema, path=f"{path}[{idx}]"))

    if isinstance(instance, dict):
        required = schema.get("required") or []
        for req_key in required:
            if req_key not in instance:
                errors.append(
                    ValidationErrorItem(
                        path=f"{path}.{req_key}",
                        rule="required",
                        message=f"missing required property '{req_key}'",
                    )
                )

        properties = schema.get("properties") or {}
        for key, prop_schema in properties.items():
            if key in instance and isinstance(prop_schema, dict):
                errors.extend(validate_json_schema(instance[key], prop_schema, path=f"{path}.{key}"))

        add_props = schema.get("additionalProperties", True)
        if add_props is False:
            extra_keys = sorted(k for k in instance.keys() if k not in properties)
            for ek in extra_keys:
                errors.append(
                    ValidationErrorItem(
                        path=f"{path}.{ek}",
                        rule="additionalProperties",
                        message=f"unexpected additional property '{ek}'",
                    )
                )
        elif isinstance(add_props, dict):
            for key, val in instance.items():
                if key not in properties:
                    errors.extend(validate_json_schema(val, add_props, path=f"{path}.{key}"))

    return errors


def _extract_balanced_json(text: str) -> str | None:
    """Locate the first balanced JSON object `{...}` or array `[...]`."""
    start = -1
    open_ch = ""
    close_ch = ""
    for i, ch in enumerate(text):
        if ch in "{[":
            start = i
            open_ch = ch
            close_ch = "}" if ch == "{" else "]"
            break
    if start == -1:
        return None

    depth = 0
    in_string = False
    escape = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch == open_ch:
            depth += 1
        elif ch == close_ch:
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
    return None


def extract_json_text(raw: str) -> str:
    """Extract JSON text from plain output or markdown code fences."""
    stripped = raw.strip()
    if stripped.startswith(("{", "[")):
        try:
            json.loads(stripped)
            return stripped
        except json.JSONDecodeError:
            pass

    fence_match = _FENCE_RE.search(raw)
    if fence_match:
        return fence_match.group(1).strip()

    balanced = _extract_balanced_json(raw)
    if balanced is not None:
        return balanced.strip()
    return stripped


@dataclass(slots=True)
class ExtractionResult:
    """Outcome of `extract_with_retry`."""

    success: bool
    data: dict[str, Any] | None
    attempts: int
    errors: list[ValidationErrorItem] = field(default_factory=list)
    usage: TokenUsage = field(default_factory=lambda: TokenUsage(0, 0, 0))
    cost_usd: float = 0.0
    raw_outputs: list[str] = field(default_factory=list)


def extract_with_retry(
    client: BaseLLMClient,
    messages: Sequence[dict[str, Any]],
    schema: dict[str, Any],
    *,
    max_retries: int = 2,
    pricing: ModelPricing = DEFAULT_PRICING["gpt-4o-mini"],
    temperature: float = 0.0,
) -> ExtractionResult:
    """Call `client`, extract JSON, validate against `schema`, and repair on error."""
    working_messages = [dict(m) for m in messages]
    total_usage = TokenUsage(0, 0, 0)
    raw_outputs: list[str] = []
    last_errors: list[ValidationErrorItem] = []

    for attempt in range(1, max_retries + 2):
        resp = client.chat(working_messages, temperature=temperature)
        total_usage = total_usage + resp.usage
        raw_outputs.append(resp.content)

        candidate_text = extract_json_text(resp.content)
        try:
            parsed = json.loads(candidate_text)
        except json.JSONDecodeError as exc:
            last_errors = [
                ValidationErrorItem(
                    path="$",
                    rule="json_parse",
                    message=f"invalid JSON at line {exc.lineno} col {exc.colno}: {exc.msg}",
                )
            ]
        else:
            last_errors = validate_json_schema(parsed, schema)
            if not last_errors:
                return ExtractionResult(
                    success=True,
                    data=parsed,
                    attempts=attempt,
                    errors=[],
                    usage=total_usage,
                    cost_usd=compute_cost_usd(total_usage, pricing),
                    raw_outputs=raw_outputs,
                )

        if attempt <= max_retries:
            feedback = "\n".join(err.to_feedback_line() for err in last_errors)
            working_messages.append({"role": "assistant", "content": resp.content})
            working_messages.append(
                {
                    "role": "user",
                    "content": (
                        "上一轮 JSON 输出未通过 Output Contract 校验，请仅修复以下错误并返回合法纯 JSON：\n"
                        f"{feedback}"
                    ),
                }
            )

    return ExtractionResult(
        success=False,
        data=None,
        attempts=max_retries + 1,
        errors=last_errors,
        usage=total_usage,
        cost_usd=compute_cost_usd(total_usage, pricing),
        raw_outputs=raw_outputs,
    )
