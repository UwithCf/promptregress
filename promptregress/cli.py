"""Command-line interface for promptregress."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .checks import SUPPORTED_CHECKS
from .diff import diff_reports
from .loader import load_suite
from .models import RunReport
from .providers import ProviderError, build_provider
from .report import (
    render_console,
    render_diff_console,
    render_diff_html,
    render_diff_markdown,
    render_html,
    render_markdown,
)
from .runner import run_suite


def _write_text(path: str, text: str) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def _write_json(path: str, data: Any) -> None:
    _write_text(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def _load_report(path: str) -> RunReport:
    report_path = Path(path)
    if not report_path.is_file():
        raise ValueError(f"report file not found: {report_path}")
    try:
        data = json.loads(report_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid report JSON in {report_path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("report file must contain a JSON object")
    return RunReport.from_dict(data)


def _cmd_run(args: argparse.Namespace) -> int:
    suite = load_suite(args.suite)
    provider = None
    if args.provider:
        spec = args.provider
        if spec.startswith("openai") and ":" not in spec and suite.model:
            spec = f"{spec}:{suite.model}"
        provider = build_provider(spec, suite.mock)
    report = run_suite(suite, provider)

    if args.json_out:
        _write_json(args.json_out, report.to_dict())
    if args.md_out:
        _write_text(args.md_out, render_markdown(report))
    if args.html_out:
        _write_text(args.html_out, render_html(report))

    if args.format == "json":
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    elif args.format == "md":
        print(render_markdown(report), end="")
    else:
        print(render_console(report))

    if report.total == 0 or report.pass_rate < args.min_pass_rate:
        return 1
    return 0


def _cmd_diff(args: argparse.Namespace) -> int:
    base = _load_report(args.base)
    current = _load_report(args.current)
    diff = diff_reports(base, current)

    if args.json_out:
        _write_json(args.json_out, diff)
    if args.md_out:
        _write_text(args.md_out, render_diff_markdown(diff))
    if args.html_out:
        _write_text(args.html_out, render_diff_html(diff))

    if args.format == "json":
        print(json.dumps(diff, ensure_ascii=False, indent=2))
    elif args.format == "md":
        print(render_diff_markdown(diff), end="")
    else:
        print(render_diff_console(diff))

    if diff["has_regression"] and not args.allow_regressions:
        return 1
    return 0


def _cmd_list_checks(_args: argparse.Namespace) -> int:
    for name in SUPPORTED_CHECKS:
        print(name)
    return 0


def _cmd_version(_args: argparse.Namespace) -> int:
    print(f"promptregress {__version__}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="promptregress",
        description="Prompt regression testing and CI gating for LLM applications",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run_parser = sub.add_parser("run", help="run a suite and report check results")
    run_parser.add_argument("suite", help="path to suite YAML or JSON file")
    run_parser.add_argument("--provider", help="provider spec, e.g. mock, echo, openai:gpt-4o-mini")
    run_parser.add_argument("--json-out", metavar="PATH", help="write JSON report to PATH")
    run_parser.add_argument("--md-out", metavar="PATH", help="write Markdown report to PATH")
    run_parser.add_argument("--html-out", metavar="PATH", help="write self-contained HTML to PATH")
    run_parser.add_argument(
        "--format",
        choices=("console", "json", "md"),
        default="console",
        help="standard output format",
    )
    run_parser.add_argument(
        "--min-pass-rate",
        type=float,
        default=1.0,
        help="exit non-zero when pass rate is below this value (default: 1.0)",
    )
    run_parser.set_defaults(func=_cmd_run)

    diff_parser = sub.add_parser("diff", help="compare two JSON run reports")
    diff_parser.add_argument("base", help="baseline report JSON")
    diff_parser.add_argument("current", help="current report JSON")
    diff_parser.add_argument("--json-out", metavar="PATH", help="write JSON diff to PATH")
    diff_parser.add_argument("--md-out", metavar="PATH", help="write Markdown diff to PATH")
    diff_parser.add_argument("--html-out", metavar="PATH", help="write self-contained HTML diff")
    diff_parser.add_argument(
        "--format",
        choices=("console", "json", "md"),
        default="console",
        help="standard output format",
    )
    diff_parser.add_argument(
        "--allow-regressions",
        action="store_true",
        help="exit 0 even when regressions or removed cases are found",
    )
    diff_parser.set_defaults(func=_cmd_diff)

    list_parser = sub.add_parser("list-checks", help="list supported check types")
    list_parser.set_defaults(func=_cmd_list_checks)

    version_parser = sub.add_parser("version", help="print version")
    version_parser.set_defaults(func=_cmd_version)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (ValueError, ProviderError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
