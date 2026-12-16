"""Built-in output checks for promptregress suites."""

from __future__ import annotations

import json
import re
from typing import Any

from .models import CheckResult

SUPPORTED_CHECKS = (
    "contains",
    "not_contains",
    "regex",
    "equals",
    "starts_with",
    "ends_with",
    "json_valid",
    "json_has_key",
    "min_length",
    "max_length",
    "any_of",
    "all_of",
    "one_of",
)

_STRING_VALUE_CHECKS = {
    "contains",
    "not_contains",
    "regex",
    "equals",
    "starts_with",
    "ends_with",
    "json_has_key",
}
_LIST_VALUE_CHECKS = {"any_of", "all_of", "one_of"}
_LENGTH_CHECKS = {"min_length", "max_length"}
_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL)


def validate_check(spec: Any) -> None:
    """Raise ValueError when a check spec is malformed or unsupported."""
    if not isinstance(spec, dict):
        raise ValueError("check must be a mapping with a 'type' field")
    ctype = spec.get("type")
    if ctype not in SUPPORTED_CHECKS:
        raise ValueError(f"unknown check type: {ctype!r}")
    if "case_sensitive" in spec and not isinstance(spec["case_sensitive"], bool):
        raise ValueError("'case_sensitive' must be a boolean")
    value = spec.get("value")
    if ctype in _STRING_VALUE_CHECKS and (not isinstance(value, str) or not value):
        raise ValueError(f"check {ctype!r} requires a non-empty string 'value'")
    if ctype in _LIST_VALUE_CHECKS:
        values_ok = (
            isinstance(value, list) and bool(value) and all(isinstance(v, str) and v for v in value)
        )
        if not values_ok:
            raise ValueError(f"check {ctype!r} requires a non-empty list of non-empty strings")
    if ctype in _LENGTH_CHECKS:
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ValueError(f"check {ctype!r} requires a non-negative integer 'value'")
    if ctype == "regex":
        try:
            re.compile(value)
        except re.error as exc:
            raise ValueError(f"invalid regex in check: {exc}") from exc


def _extract_json(text: str) -> Any:
    stripped = text.strip()
    match = _FENCE_RE.search(stripped)
    candidate = match.group(1).strip() if match else stripped
    return json.loads(candidate)


def _has_dotted_key(data: Any, key: str) -> bool:
    current: Any = data
    for part in key.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return False
    return True


def evaluate_check(output: str, spec: dict[str, Any]) -> CheckResult:
    """Evaluate a single check against a model output."""
    ctype = spec["type"]
    value = spec.get("value")
    case_sensitive = bool(spec.get("case_sensitive", False))

    def norm(text: str) -> str:
        return text if case_sensitive else text.lower()

    if ctype == "contains":
        ok = norm(value) in norm(output)
        return CheckResult(ctype, ok, f"{value!r} found" if ok else f"{value!r} not found")
    if ctype == "not_contains":
        ok = norm(value) not in norm(output)
        return CheckResult(ctype, ok, f"{value!r} absent" if ok else f"forbidden {value!r} present")
    if ctype == "regex":
        flags = 0 if case_sensitive else re.IGNORECASE
        ok = re.search(value, output, flags) is not None
        return CheckResult(
            ctype,
            ok,
            f"pattern {value!r} matched" if ok else f"pattern {value!r} not matched",
        )
    if ctype == "equals":
        ok = norm(output.strip()) == norm(value)
        return CheckResult(ctype, ok, "output equals expected" if ok else f"expected {value!r}")
    if ctype == "starts_with":
        ok = norm(output.lstrip()).startswith(norm(value))
        return CheckResult(
            ctype,
            ok,
            f"starts with {value!r}" if ok else f"does not start with {value!r}",
        )
    if ctype == "ends_with":
        ok = norm(output.rstrip()).endswith(norm(value))
        return CheckResult(
            ctype,
            ok,
            f"ends with {value!r}" if ok else f"does not end with {value!r}",
        )
    if ctype == "json_valid":
        try:
            _extract_json(output)
        except (ValueError, json.JSONDecodeError) as exc:
            return CheckResult(ctype, False, f"invalid JSON: {exc}")
        return CheckResult(ctype, True, "valid JSON")
    if ctype == "json_has_key":
        try:
            data = _extract_json(output)
        except (ValueError, json.JSONDecodeError) as exc:
            return CheckResult(ctype, False, f"not JSON: {exc}")
        ok = _has_dotted_key(data, value)
        return CheckResult(ctype, ok, f"key {value!r} present" if ok else f"key {value!r} missing")
    if ctype == "min_length":
        size = len(output.strip())
        ok = size >= value
        return CheckResult(
            ctype, ok, f"length {size} >= {value}" if ok else f"length {size} < {value}"
        )
    if ctype == "max_length":
        size = len(output.strip())
        ok = size <= value
        return CheckResult(
            ctype, ok, f"length {size} <= {value}" if ok else f"length {size} > {value}"
        )
    if ctype == "any_of":
        haystack = norm(output)
        hit = next((v for v in value if norm(v) in haystack), None)
        ok = hit is not None
        return CheckResult(
            ctype, ok, f"matched {hit!r}" if ok else "none of the alternatives found"
        )
    if ctype == "all_of":
        haystack = norm(output)
        missing = [v for v in value if norm(v) not in haystack]
        ok = not missing
        return CheckResult(ctype, ok, "all found" if ok else f"missing: {missing}")
    if ctype == "one_of":
        stripped = output.strip()
        ok = norm(stripped) in {norm(v) for v in value}
        return CheckResult(
            ctype,
            ok,
            f"{stripped!r} in allowed set" if ok else f"{stripped!r} not in allowed set",
        )
    raise ValueError(f"unknown check type: {ctype!r}")
