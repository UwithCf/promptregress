from promptregress.diff import _changed_checks, diff_reports
from promptregress.models import CaseResult, CheckResult, RunReport


def _case(case_id, flags, output="out", error=None):
    return CaseResult(
        id=case_id,
        input="input",
        output=output,
        checks=[CheckResult("contains", flag) for flag in flags],
        error=error,
    )


def _report(name, cases, prompt_hash="p1", suite_hash="s1"):
    return RunReport(
        suite=name,
        prompt_hash=prompt_hash,
        suite_hash=suite_hash,
        provider="mock",
        model="m",
        cases=cases,
    )


def test_diff_reports_classifies_all_statuses():
    base = _report(
        "s",
        [
            _case("same", [True]),
            _case("regressed", [True]),
            _case("improved", [False]),
            _case("changed", [True], output="old"),
            _case("score-down", [False, True]),
            _case("score-up", [False, False]),
            _case("removed", [True]),
        ],
    )
    current = _report(
        "s",
        [
            _case("same", [True]),
            _case("regressed", [False]),
            _case("improved", [True]),
            _case("changed", [True], output="new"),
            _case("score-down", [False, False]),
            _case("score-up", [False, True]),
            _case("added", [True]),
        ],
        prompt_hash="p2",
        suite_hash="s2",
    )
    diff = diff_reports(base, current)
    status = {entry["id"]: entry["status"] for entry in diff["cases"]}
    assert status == {
        "same": "unchanged",
        "regressed": "regressed",
        "improved": "improved",
        "changed": "changed",
        "score-down": "regressed",
        "score-up": "improved",
        "removed": "removed",
        "added": "added",
    }
    assert diff["counts"] == {
        "regressed": 2,
        "improved": 2,
        "changed": 1,
        "unchanged": 1,
        "added": 1,
        "removed": 1,
    }
    assert diff["regressions"] == 3
    assert diff["has_regression"] is True
    assert diff["prompt_changed"] is True
    assert diff["suite_changed"] is True

    by_id = {entry["id"]: entry for entry in diff["cases"]}
    assert by_id["added"]["score_before"] is None
    assert by_id["added"]["output_before"] is None
    assert by_id["removed"]["score_after"] is None
    assert by_id["removed"]["output_after"] is None
    assert by_id["regressed"]["changed_checks"][0]["before"] is True
    assert by_id["regressed"]["changed_checks"][0]["after"] is False
    assert by_id["changed"]["output_changed"] is True


def test_diff_reports_no_regression_when_only_improvements():
    base = _report("s", [_case("a", [False])])
    current = _report("s", [_case("a", [True])], prompt_hash="p1", suite_hash="s1")
    diff = diff_reports(base, current)
    assert diff["has_regression"] is False
    assert diff["pass_rate_delta"] == 1.0
    assert diff["prompt_changed"] is False
    assert diff["suite_changed"] is False
    assert diff["cases"][0]["status"] == "improved"


def test_changed_checks_handles_different_lengths_and_errors():
    base = _case("a", [True], error="old")
    current = _case("b", [True, False], error="new")
    changes = _changed_checks(base, current)
    assert changes == [
        {"index": 1, "type": "contains", "before": None, "after": False},
    ]

    base2 = _case("a", [True, True])
    current2 = _case("a", [True])
    assert _changed_checks(base2, current2) == [
        {"index": 1, "type": "contains", "before": True, "after": None}
    ]

    # A new check at an index not present before is reported as added.
    base3 = _case("a", [True])
    current3 = _case("a", [True, True])
    assert _changed_checks(base3, current3) == [
        {"index": 1, "type": "contains", "before": None, "after": True}
    ]
