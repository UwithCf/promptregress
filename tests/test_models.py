from promptregress.models import (
    Case,
    CaseResult,
    CheckResult,
    RunReport,
    Suite,
    sha256_text,
)


def test_sha256_text_is_deterministic_and_short():
    assert sha256_text("abc") == sha256_text("abc")
    assert len(sha256_text("abc")) == 16
    assert sha256_text("abc") != sha256_text("abd")


def test_case_result_passed_and_score():
    passing = CaseResult(id="a", input="i", output="o", checks=[CheckResult("contains", True)])
    assert passing.passed is True
    assert passing.score == 1.0

    partial = CaseResult(
        id="a",
        input="i",
        output="o",
        checks=[CheckResult("contains", True), CheckResult("max_length", False)],
    )
    assert partial.passed is False
    assert partial.score == 0.5

    no_checks = CaseResult(id="a", input="i", output="o")
    assert no_checks.passed is True
    assert no_checks.score == 0.0

    errored = CaseResult(
        id="a",
        input="i",
        output="",
        checks=[CheckResult("contains", True)],
        error="boom",
    )
    assert errored.passed is False
    assert errored.score == 0.0


def test_run_report_properties_and_roundtrip():
    report = RunReport(
        suite="s",
        prompt_hash="p",
        suite_hash="h",
        provider="mock",
        model="",
        cases=[
            CaseResult(id="a", input="i", output="o", checks=[CheckResult("contains", True)]),
            CaseResult(id="b", input="i2", output="o2", error="bad"),
        ],
        created_at="2026-01-01T00:00:00+00:00",
        version="0.1.0",
    )
    assert report.total == 2
    assert report.passed == 1
    assert report.failed == 1
    assert report.pass_rate == 0.5
    restored = RunReport.from_dict(report.to_dict())
    assert restored == report

    empty = RunReport("s", "p", "h", "mock", "", [])
    assert empty.total == 0
    assert empty.pass_rate == 0.0
    assert empty.failed == 0


def test_suite_to_dict_drops_base_dir_and_keeps_mock():
    suite = Suite(
        name="s",
        prompt="p",
        cases=[Case(id="a", input="i")],
        base_dir="/tmp",
        mock={"a": "x"},
    )
    data = suite.to_dict()
    assert "base_dir" not in data
    assert data["mock"] == {"a": "x"}
