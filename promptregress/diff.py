"""Compare two run reports and classify case-level changes."""

from __future__ import annotations

from typing import Any

from .models import CaseResult, RunReport

REGRESSION_STATUSES = {"regressed", "removed"}


def _changed_checks(before: CaseResult, after: CaseResult) -> list[dict[str, Any]]:
    before_map = {idx: chk for idx, chk in enumerate(before.checks)}
    after_map = {idx: chk for idx, chk in enumerate(after.checks)}
    changed: list[dict[str, Any]] = []
    for idx in range(max(len(before.checks), len(after.checks))):
        b = before_map.get(idx)
        a = after_map.get(idx)
        if b is not None and a is not None and b.passed == a.passed:
            continue
        changed.append(
            {
                "index": idx,
                "type": (a or b).type if (a or b) else "",
                "before": None if b is None else b.passed,
                "after": None if a is None else a.passed,
            }
        )
    return changed


def _classify(before: CaseResult, after: CaseResult) -> str:
    if before.passed != after.passed:
        return "improved" if after.passed else "regressed"
    if before.score != after.score:
        return "improved" if after.score > before.score else "regressed"
    if before.output != after.output or before.error != after.error:
        return "changed"
    return "unchanged"


def diff_reports(base: RunReport, current: RunReport) -> dict[str, Any]:
    """Return a JSON-serialisable diff between two run reports."""
    base_cases = {case.id: case for case in base.cases}
    current_cases = {case.id: case for case in current.cases}
    ordered_ids = [case.id for case in base.cases]
    ordered_ids.extend(case.id for case in current.cases if case.id not in base_cases)

    entries: list[dict[str, Any]] = []
    for case_id in ordered_ids:
        old = base_cases.get(case_id)
        new = current_cases.get(case_id)
        if old is None and new is not None:
            entries.append(
                {
                    "id": case_id,
                    "status": "added",
                    "score_before": None,
                    "score_after": new.score,
                    "passed_before": None,
                    "passed_after": new.passed,
                    "output_changed": True,
                    "output_before": None,
                    "output_after": new.output,
                    "error_before": None,
                    "error_after": new.error,
                    "changed_checks": [],
                }
            )
            continue
        if new is None and old is not None:
            entries.append(
                {
                    "id": case_id,
                    "status": "removed",
                    "score_before": old.score,
                    "score_after": None,
                    "passed_before": old.passed,
                    "passed_after": None,
                    "output_changed": True,
                    "output_before": old.output,
                    "output_after": None,
                    "error_before": old.error,
                    "error_after": None,
                    "changed_checks": [],
                }
            )
            continue
        assert old is not None and new is not None
        entries.append(
            {
                "id": case_id,
                "status": _classify(old, new),
                "score_before": old.score,
                "score_after": new.score,
                "passed_before": old.passed,
                "passed_after": new.passed,
                "output_changed": old.output != new.output,
                "output_before": old.output,
                "output_after": new.output,
                "error_before": old.error,
                "error_after": new.error,
                "changed_checks": _changed_checks(old, new),
            }
        )

    counts = {
        status: sum(1 for entry in entries if entry["status"] == status)
        for status in ("regressed", "improved", "changed", "unchanged", "added", "removed")
    }
    regressions = counts["regressed"] + counts["removed"]
    return {
        "base": {
            "suite": base.suite,
            "prompt_hash": base.prompt_hash,
            "pass_rate": base.pass_rate,
            "passed": base.passed,
            "total": base.total,
        },
        "current": {
            "suite": current.suite,
            "prompt_hash": current.prompt_hash,
            "pass_rate": current.pass_rate,
            "passed": current.passed,
            "total": current.total,
        },
        "prompt_changed": base.prompt_hash != current.prompt_hash,
        "suite_changed": base.suite_hash != current.suite_hash,
        "pass_rate_delta": current.pass_rate - base.pass_rate,
        "counts": counts,
        "regressions": regressions,
        "has_regression": regressions > 0,
        "cases": entries,
    }
