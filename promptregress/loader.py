"""Load and validate promptregress suites from YAML or JSON files."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import yaml

from .checks import validate_check
from .models import Case, Suite

_VAR_RE = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")
_TOP_KEYS = {
    "name",
    "description",
    "prompt",
    "prompt_file",
    "provider",
    "model",
    "checks",
    "mock",
    "cases",
}
_CASE_KEYS = {"id", "input", "vars", "checks"}


def render_template(text: str, values: dict[str, str]) -> str:
    """Replace ``{{name}}`` placeholders; raise when a variable is missing."""

    def _replace(match: re.Match[str]) -> str:
        key = match.group(1)
        if key not in values:
            raise ValueError(f"missing variable {key!r}")
        return values[key]

    return _VAR_RE.sub(_replace, text)


def _load_raw(path: Path) -> Any:
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON in {path}: {exc}") from exc
    try:
        return yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ValueError(f"invalid YAML in {path}: {exc}") from exc


def _require_str(value: Any, field_name: str, *, non_empty: bool = True) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field_name} must be a string")
    if non_empty and not value.strip():
        raise ValueError(f"{field_name} must not be empty")
    return value


def _validate_checks(value: Any, where: str) -> list[dict[str, Any]]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError(f"{where} must be a list")
    checks: list[dict[str, Any]] = []
    for index, spec in enumerate(value):
        try:
            validate_check(spec)
        except ValueError as exc:
            raise ValueError(f"{where}[{index}]: {exc}") from exc
        checks.append(dict(spec))
    return checks


def load_suite(path: str | Path) -> Suite:
    """Load a suite file and return a fully validated Suite."""
    suite_path = Path(path).resolve()
    if not suite_path.is_file():
        raise ValueError(f"suite file not found: {suite_path}")
    raw = _load_raw(suite_path)
    if not isinstance(raw, dict):
        raise ValueError("suite file must contain a mapping")
    unknown = set(raw) - _TOP_KEYS
    if unknown:
        raise ValueError(f"unknown suite field(s): {', '.join(sorted(unknown))}")

    name = _require_str(raw.get("name"), "name")
    has_prompt = "prompt" in raw
    has_prompt_file = "prompt_file" in raw
    if has_prompt == has_prompt_file:
        raise ValueError("provide exactly one of 'prompt' or 'prompt_file'")

    if has_prompt_file:
        prompt_path = (
            suite_path.parent / _require_str(raw["prompt_file"], "prompt_file")
        ).resolve()
        if not prompt_path.is_file():
            raise ValueError(f"prompt file not found: {prompt_path}")
        prompt = prompt_path.read_text(encoding="utf-8")
        if not prompt.strip():
            raise ValueError("prompt file is empty")
    else:
        prompt = _require_str(raw["prompt"], "prompt")

    provider = raw.get("provider")
    if provider is not None:
        provider = _require_str(provider, "provider")
    model = raw.get("model")
    if model is not None:
        model = _require_str(model, "model")

    suite_checks = _validate_checks(raw.get("checks"), "checks")

    mock_raw = raw.get("mock") or {}
    if not isinstance(mock_raw, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in mock_raw.items()
    ):
        raise ValueError("mock must be a mapping of case id to string output")

    cases_raw = raw.get("cases")
    if not isinstance(cases_raw, list) or not cases_raw:
        raise ValueError("cases must be a non-empty list")

    seen: set[str] = set()
    cases: list[Case] = []
    for index, item in enumerate(cases_raw):
        where = f"cases[{index}]"
        if not isinstance(item, dict):
            raise ValueError(f"{where} must be a mapping")
        case_unknown = set(item) - _CASE_KEYS
        if case_unknown:
            raise ValueError(f"{where} has unknown field(s): {', '.join(sorted(case_unknown))}")
        case_id = _require_str(item.get("id"), f"{where}.id")
        if case_id in seen:
            raise ValueError(f"duplicate case id: {case_id!r}")
        seen.add(case_id)
        case_input = _require_str(item.get("input"), f"{where}.input")
        vars_raw = item.get("vars") or {}
        if not isinstance(vars_raw, dict) or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in vars_raw.items()
        ):
            raise ValueError(f"{where}.vars must be a mapping of string to string")
        case_checks = _validate_checks(item.get("checks"), f"{where}.checks")
        cases.append(
            Case(
                id=case_id,
                input=case_input,
                vars=dict(vars_raw),
                checks=[*suite_checks, *case_checks],
            )
        )

    return Suite(
        name=name,
        prompt=prompt,
        cases=cases,
        provider=provider,
        model=model,
        base_dir=str(suite_path.parent),
        mock=dict(mock_raw),
    )
