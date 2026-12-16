from promptregress.diff import diff_reports
from promptregress.models import CaseResult, CheckResult, RunReport
from promptregress.report import (
    _cell,
    _one_line,
    render_console,
    render_diff_console,
    render_diff_html,
    render_diff_markdown,
    render_html,
    render_markdown,
)


def _report(cases):
    return RunReport(
        suite="demo",
        prompt_hash="p",
        suite_hash="s",
        provider="mock",
        model="",
        cases=cases,
        created_at="2026-01-01T00:00:00+00:00",
        version="0.1.0",
    )


def test_one_line_and_cell_escape_and_truncate():
    assert _one_line("a  b\n c") == "a b c"
    long = "x" * 200
    assert _one_line(long).endswith("…")
    assert len(_one_line(long)) == 120
    assert _cell("a|b") == "a\\|b"


def test_render_console_includes_failures_and_errors():
    report = _report(
        [
            CaseResult(
                id="ok",
                input="i",
                output="o",
                checks=[CheckResult("contains", True)],
                latency_ms=1.0,
            ),
            CaseResult(
                id="bad",
                input="i",
                output="bad output",
                checks=[
                    CheckResult("contains", False, "missing keyword"),
                    CheckResult("max_length", True, "ok"),
                ],
                latency_ms=2.5,
            ),
            CaseResult(
                id="err",
                input="i",
                output="",
                error="RuntimeError: boom",
                latency_ms=0.5,
            ),
        ]
    )
    text = render_console(report)
    assert "[PASS] ok" in text
    assert "[FAIL] bad" in text
    assert "failed contains: missing keyword" in text
    assert "output: bad output" in text
    assert "error: RuntimeError: boom" in text
    assert "provider: mock  model: -" in text


def test_render_markdown_escapes_table_and_lists_failures():
    report = _report(
        [
            CaseResult(
                id="ok|case",
                input="i",
                output="o",
                checks=[CheckResult("contains", True)],
                latency_ms=1.0,
            ),
            CaseResult(
                id="bad",
                input="输入\n内容",
                output="输出",
                checks=[CheckResult("contains", False, "没有关键词")],
                latency_ms=2.0,
            ),
            CaseResult(
                id="err",
                input="i",
                output="",
                error="ValueError: x",
                latency_ms=0.1,
            ),
        ]
    )
    text = render_markdown(report)
    assert "# promptregress report: demo" in text
    assert "ok\\|case" in text
    assert "## Failures" in text
    assert "### bad" in text
    assert "- Failed `contains`: 没有关键词" in text
    assert "- Error: `ValueError: x`" in text
    assert text.endswith("\n")


def test_render_markdown_without_failures_has_no_failures_section():
    report = _report(
        [CaseResult(id="ok", input="i", output="o", checks=[CheckResult("contains", True)])]
    )
    text = render_markdown(report)
    assert "## Failures" not in text
    assert "| ok | PASS |" in text


def test_render_diff_console_and_markdown():
    base = _report(
        [
            CaseResult(
                id="same",
                input="i",
                output="same",
                checks=[CheckResult("contains", True)],
            ),
            CaseResult(
                id="reg",
                input="i",
                output="old",
                checks=[CheckResult("contains", True)],
            ),
            CaseResult(
                id="removed",
                input="i",
                output="gone",
                checks=[CheckResult("contains", True)],
            ),
        ]
    )
    current = _report(
        [
            CaseResult(
                id="same",
                input="i",
                output="same",
                checks=[CheckResult("contains", True)],
            ),
            CaseResult(
                id="reg",
                input="i",
                output="new",
                checks=[CheckResult("contains", False, "missing")],
            ),
            CaseResult(
                id="added",
                input="i",
                output="",
                error="ProviderError: down",
            ),
        ]
    )
    diff = diff_reports(base, current)

    console = render_diff_console(diff)
    assert "suite: demo -> demo" in console
    assert "[REGRESSED] reg" in console
    assert "check #0 contains: True -> False" in console
    assert "[ADDED] added" in console
    assert "error: ProviderError: down" in console

    md = render_diff_markdown(diff)
    assert "# promptregress diff: demo -> demo" in md
    assert "| reg | regressed |" in md
    assert "| added | added | — -> 0% | True |" in md
    assert "| removed | removed | 100% -> — | True |" in md
    assert "## Changed outputs" in md
    assert "- Error: `ProviderError: down`" in md
    assert "- Before: `old`" in md
    assert "- After: `new`" in md


def test_render_diff_with_no_changes():
    report = _report(
        [CaseResult(id="a", input="i", output="o", checks=[CheckResult("contains", True)])]
    )
    diff = diff_reports(report, report)
    console = render_diff_console(diff)
    assert "no changes" in console
    md = render_diff_markdown(diff)
    assert "| a | unchanged |" in md
    assert "## Changed outputs" not in md


def test_render_html_escapes_and_includes_details():
    report = _report(
        [
            CaseResult(
                id="<script>alert(1)</script>",
                input="<b>in</b>",
                output="ok & fine",
                checks=[CheckResult("contains", True, "found")],
                latency_ms=1.0,
            ),
            CaseResult(
                id="bad",
                input="i",
                output="<b>bad</b>",
                checks=[CheckResult("contains", False, "not found")],
                latency_ms=2.0,
            ),
            CaseResult(
                id="err",
                input="i",
                output="",
                error="ValueError: <broken>",
                latency_ms=0.1,
            ),
        ]
    )
    text = render_html(report)
    assert text.startswith("<!DOCTYPE html>")
    assert "<title>promptregress report: demo</title>" in text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in text
    assert "<script>alert(1)</script>" not in text
    assert "&lt;b&gt;bad&lt;/b&gt;" in text
    assert "ValueError: &lt;broken&gt;" in text
    assert "contains: not found" in text
    assert "1/3" in text
    assert "33%" in text


def test_render_diff_html_escapes_and_shows_changed_outputs():
    base = _report(
        [
            CaseResult(
                id="same",
                input="i",
                output="same",
                checks=[CheckResult("contains", True)],
            ),
            CaseResult(
                id="reg<script>",
                input="i",
                output="old & value",
                checks=[CheckResult("contains", True)],
            ),
            CaseResult(
                id="removed",
                input="i",
                output="gone",
                checks=[CheckResult("contains", True)],
            ),
        ]
    )
    current = _report(
        [
            CaseResult(
                id="same",
                input="i",
                output="same",
                checks=[CheckResult("contains", True)],
            ),
            CaseResult(
                id="reg<script>",
                input="i",
                output="new",
                checks=[CheckResult("contains", False, "missing")],
            ),
            CaseResult(
                id="added",
                input="i",
                output="new output",
                checks=[CheckResult("contains", True)],
            ),
            CaseResult(
                id="error-added",
                input="i",
                output="",
                error="ProviderError: down",
            ),
        ]
    )
    diff = diff_reports(base, current)
    text = render_diff_html(diff)
    assert text.startswith("<!DOCTYPE html>")
    assert "<title>promptregress diff: demo</title>" in text
    assert "reg&lt;script&gt;" in text
    assert "old &amp; value" in text
    assert "Before:" in text
    assert "After:" in text
    assert "contains #0: True &rarr; False" in text
    assert "Error: ProviderError: down" in text
    assert "pass rate" in text
