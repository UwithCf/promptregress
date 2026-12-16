"""Human-readable console and Markdown rendering for reports and diffs."""

from __future__ import annotations

import html
from typing import Any

from .models import RunReport

_STYLE = """
body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
       margin: 0; padding: 32px; background: #f6f8fa; color: #1f2328; }
main { max-width: 1100px; margin: 0 auto; }
h1 { margin: 0 0 8px; font-size: 24px; }
.meta { color: #59636e; font-size: 13px; margin-bottom: 20px; }
.cards { display: flex; gap: 12px; flex-wrap: wrap; margin-bottom: 20px; }
.card { background: #fff; border: 1px solid #d0d7de; border-radius: 8px;
        padding: 12px 18px; min-width: 120px; }
.card b { display: block; font-size: 22px; }
table { width: 100%; border-collapse: collapse; background: #fff;
        border: 1px solid #d0d7de; border-radius: 8px; overflow: hidden; }
th, td { text-align: left; padding: 10px 12px; border-bottom: 1px solid #d8dee4;
         vertical-align: top; font-size: 14px; }
th { background: #f3f4f6; }
pre { white-space: pre-wrap; word-break: break-word; margin: 6px 0 0;
      background: #f6f8fa; padding: 8px; border-radius: 6px; font-size: 12px; }
ul { margin: 6px 0 0; padding-left: 18px; }
li.bad { color: #cf222e; }
li.ok { color: #1a7f37; }
.badge { display: inline-block; padding: 2px 8px; border-radius: 999px;
         font-size: 12px; font-weight: 600; }
.pass, .unchanged, .improved { background: #dafbe1; color: #116329; }
.fail, .regressed, .removed { background: #ffebe9; color: #a40e26; }
.changed, .added { background: #fff8c5; color: #7d4e00; }
.error { color: #a40e26; }
"""


def _one_line(text: str, limit: int = 120) -> str:
    flat = " ".join(text.split())
    if len(flat) <= limit:
        return flat
    return flat[: limit - 1] + "…"


def _cell(text: str, limit: int = 80) -> str:
    return _one_line(text, limit).replace("|", "\\|")


def render_console(report: RunReport) -> str:
    lines = [
        f"suite: {report.suite}",
        f"provider: {report.provider}  model: {report.model or '-'}",
        f"prompt_hash: {report.prompt_hash}  suite_hash: {report.suite_hash}",
        f"result: {report.passed}/{report.total} passed ({report.pass_rate:.0%})",
        "",
    ]
    for case in report.cases:
        mark = "PASS" if case.passed else "FAIL"
        lines.append(f"[{mark}] {case.id}  ({case.latency_ms:.1f} ms)")
        if case.error:
            lines.append(f"       error: {_one_line(case.error)}")
        for check in case.checks:
            if not check.passed:
                lines.append(f"       failed {check.type}: {_one_line(check.detail)}")
        if not case.passed and case.output:
            lines.append(f"       output: {_one_line(case.output)}")
    return "\n".join(lines)


def render_markdown(report: RunReport) -> str:
    lines = [
        f"# promptregress report: {report.suite}",
        "",
        f"- **Result**: {report.passed}/{report.total} passed ({report.pass_rate:.0%})",
        f"- **Provider**: `{report.provider}`",
        f"- **Model**: `{report.model or '-'}`",
        f"- **Prompt hash**: `{report.prompt_hash}`",
        f"- **Suite hash**: `{report.suite_hash}`",
        f"- **Created at**: {report.created_at}",
        "",
        "| Case | Status | Score | Latency (ms) |",
        "| --- | --- | --- | --- |",
    ]
    for case in report.cases:
        status = "PASS" if case.passed else "FAIL"
        lines.append(f"| {_cell(case.id)} | {status} | {case.score:.0%} | {case.latency_ms:.1f} |")
    failures = [case for case in report.cases if not case.passed]
    if failures:
        lines.extend(["", "## Failures", ""])
        for case in failures:
            lines.append(f"### {case.id}")
            lines.append("")
            lines.append(f"- Input: `{_one_line(case.input, 200)}`")
            if case.error:
                lines.append(f"- Error: `{_one_line(case.error, 200)}`")
            if case.output:
                lines.append(f"- Output: `{_one_line(case.output, 200)}`")
            for check in case.checks:
                if not check.passed:
                    lines.append(f"- Failed `{check.type}`: {_one_line(check.detail, 200)}")
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def render_diff_console(diff: dict[str, Any]) -> str:
    base = diff["base"]
    current = diff["current"]
    delta = diff["pass_rate_delta"]
    sign = "+" if delta >= 0 else ""
    lines = [
        f"suite: {base['suite']} -> {current['suite']}",
        f"pass rate: {base['pass_rate']:.0%} -> {current['pass_rate']:.0%} ({sign}{delta:.0%})",
        f"prompt_changed: {diff['prompt_changed']}  suite_changed: {diff['suite_changed']}",
        "counts: " + ", ".join(f"{key}={value}" for key, value in diff["counts"].items()),
        "",
    ]
    for entry in diff["cases"]:
        if entry["status"] == "unchanged":
            continue
        lines.append(f"[{entry['status'].upper()}] {entry['id']}")
        if entry["error_after"]:
            lines.append(f"       error: {_one_line(entry['error_after'])}")
        for change in entry["changed_checks"]:
            lines.append(
                f"       check #{change['index']} {change['type']}: "
                f"{change['before']} -> {change['after']}"
            )
    if all(entry["status"] == "unchanged" for entry in diff["cases"]):
        lines.append("no changes")
    return "\n".join(lines)


def render_diff_markdown(diff: dict[str, Any]) -> str:
    base = diff["base"]
    current = diff["current"]
    delta = diff["pass_rate_delta"]
    sign = "+" if delta >= 0 else ""
    lines = [
        f"# promptregress diff: {base['suite']} -> {current['suite']}",
        "",
        f"- **Pass rate**: {base['pass_rate']:.0%} -> {current['pass_rate']:.0%} "
        f"({sign}{delta:.0%})",
        f"- **Passed**: {base['passed']}/{base['total']} -> {current['passed']}/{current['total']}",
        f"- **Prompt changed**: {diff['prompt_changed']}",
        f"- **Suite changed**: {diff['suite_changed']}",
        "- **Counts**: " + ", ".join(f"{key}={value}" for key, value in diff["counts"].items()),
        "",
        "| Case | Status | Score | Output changed |",
        "| --- | --- | --- | --- |",
    ]
    for entry in diff["cases"]:
        before = "—" if entry["score_before"] is None else f"{entry['score_before']:.0%}"
        after = "—" if entry["score_after"] is None else f"{entry['score_after']:.0%}"
        lines.append(
            f"| {_cell(entry['id'])} | {entry['status']} | {before} -> {after} "
            f"| {entry['output_changed']} |"
        )
    interesting = [
        entry
        for entry in diff["cases"]
        if entry["status"] != "unchanged" and (entry["error_after"] or entry["output_changed"])
    ]
    if interesting:
        lines.extend(["", "## Changed outputs", ""])
        for entry in interesting:
            lines.append(f"### {entry['id']} ({entry['status']})")
            lines.append("")
            if entry["error_after"]:
                lines.append(f"- Error: `{_one_line(entry['error_after'], 200)}`")
            if entry["output_before"] is not None:
                lines.append(f"- Before: `{_one_line(entry['output_before'], 200)}`")
            if entry["output_after"] is not None:
                lines.append(f"- After: `{_one_line(entry['output_after'], 200)}`")
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _html_shell(title: str, body: str) -> str:
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{html.escape(title)}</title>\n<style>{_STYLE}</style>\n</head>\n"
        f"<body><main>\n{body}\n</main></body>\n</html>\n"
    )


def render_html(report: RunReport) -> str:
    """Render a self-contained HTML report."""
    esc = lambda text: html.escape(str(text))  # noqa: E731
    cards = [
        f'<div class="card"><b>{report.passed}/{report.total}</b>passed</div>',
        f'<div class="card"><b>{report.pass_rate:.0%}</b>pass rate</div>',
        f'<div class="card"><b>{report.failed}</b>failed</div>',
    ]
    rows = []
    for case in report.cases:
        status = "pass" if case.passed else "fail"
        label = "PASS" if case.passed else "FAIL"
        checks = "".join(
            f'<li class="{"ok" if check.passed else "bad"}">'
            f"{esc(check.type)}: {esc(check.detail)}</li>"
            for check in case.checks
        )
        detail_parts = []
        if case.error:
            detail_parts.append(f'<div class="error">Error: {esc(case.error)}</div>')
        if not case.passed and case.output:
            detail_parts.append(f"<pre>{esc(case.output)}</pre>")
        if checks:
            detail_parts.append(f"<ul>{checks}</ul>")
        rows.append(
            f"<tr><td>{esc(case.id)}</td>"
            f'<td><span class="badge {status}">{label}</span></td>'
            f"<td>{case.score:.0%}</td><td>{case.latency_ms:.1f}</td>"
            f"<td>{''.join(detail_parts)}</td></tr>"
        )
    body = (
        "<h1>promptregress report</h1>\n"
        f'<div class="meta">suite: {esc(report.suite)} &middot; provider: '
        f"{esc(report.provider)} &middot; model: {esc(report.model or '-')} "
        f"&middot; created: {esc(report.created_at)}</div>\n"
        f'<div class="cards">{"".join(cards)}</div>\n'
        "<table><thead><tr><th>Case</th><th>Status</th><th>Score</th>"
        "<th>Latency (ms)</th><th>Details</th></tr></thead>\n"
        f"<tbody>{''.join(rows)}</tbody></table>"
    )
    return _html_shell(f"promptregress report: {report.suite}", body)


def render_diff_html(diff: dict[str, Any]) -> str:
    """Render a self-contained HTML diff report."""
    esc = lambda text: html.escape(str(text))  # noqa: E731
    base = diff["base"]
    current = diff["current"]
    delta = diff["pass_rate_delta"]
    sign = "+" if delta >= 0 else ""
    cards = [
        f'<div class="card"><b>{base["pass_rate"]:.0%} &rarr; '
        f"{current['pass_rate']:.0%}</b>pass rate ({sign}{delta:.0%})</div>",
        f'<div class="card"><b>{diff["regressions"]}</b>regressions</div>',
        f'<div class="card"><b>{diff["counts"]["improved"]}</b>improved</div>',
    ]
    rows = []
    for entry in diff["cases"]:
        before = "—" if entry["score_before"] is None else f"{entry['score_before']:.0%}"
        after = "—" if entry["score_after"] is None else f"{entry['score_after']:.0%}"
        status = entry["status"]
        checks = "".join(
            f"<li>{esc(change['type'])} #{change['index']}: "
            f"{esc(change['before'])} &rarr; {esc(change['after'])}</li>"
            for change in entry["changed_checks"]
        )
        extra = []
        if entry["error_after"]:
            extra.append(f'<div class="error">Error: {esc(entry["error_after"])}</div>')
        if checks:
            extra.append(f"<ul>{checks}</ul>")
        if entry["output_changed"]:
            if entry["output_before"] is not None:
                extra.append(f"<pre>Before:\n{esc(entry['output_before'])}</pre>")
            if entry["output_after"] is not None:
                extra.append(f"<pre>After:\n{esc(entry['output_after'])}</pre>")
        rows.append(
            f"<tr><td>{esc(entry['id'])}</td>"
            f'<td><span class="badge {esc(status)}">{esc(status.upper())}</span></td>'
            f"<td>{before} &rarr; {after}</td><td>{''.join(extra)}</td></tr>"
        )
    body = (
        "<h1>promptregress diff</h1>\n"
        f'<div class="meta">suite: {esc(base["suite"])} &rarr; {esc(current["suite"])} '
        f"&middot; prompt changed: {esc(diff['prompt_changed'])} &middot; "
        f"suite changed: {esc(diff['suite_changed'])}</div>\n"
        f'<div class="cards">{"".join(cards)}</div>\n'
        "<table><thead><tr><th>Case</th><th>Status</th><th>Score</th>"
        "<th>Changes</th></tr></thead>\n"
        f"<tbody>{''.join(rows)}</tbody></table>"
    )
    return _html_shell(f"promptregress diff: {base['suite']}", body)
