"""Execute a suite against a provider and collect check results."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone

from . import __version__
from .checks import evaluate_check
from .loader import render_template
from .models import Case, CaseResult, RunReport, Suite, sha256_text
from .providers import Provider, build_provider


def _resolve_provider_spec(suite: Suite) -> str:
    spec = suite.provider or "mock"
    if spec.startswith("openai") and ":" not in spec and suite.model:
        return f"{spec}:{suite.model}"
    return spec


def run_suite(suite: Suite, provider: Provider | None = None) -> RunReport:
    """Run every case in ``suite`` and return a serialisable report."""
    spec = _resolve_provider_spec(suite)
    active_provider = provider or build_provider(spec, suite.mock)
    results: list[CaseResult] = []

    for case in suite.cases:
        started = time.perf_counter()
        try:
            prompt = render_template(suite.prompt, case.vars)
            rendered_case = Case(
                id=case.id,
                input=render_template(case.input, case.vars),
                vars=case.vars,
                checks=case.checks,
            )
            output = active_provider.complete(prompt, rendered_case)
            checks = [evaluate_check(output, check) for check in case.checks]
            case_result = CaseResult(
                id=case.id,
                input=rendered_case.input,
                output=output,
                checks=checks,
            )
        except Exception as exc:  # noqa: BLE001 - one bad case must not abort the run
            case_result = CaseResult(
                id=case.id,
                input=case.input,
                output="",
                checks=[],
                error=f"{type(exc).__name__}: {exc}",
            )
        case_result.latency_ms = round((time.perf_counter() - started) * 1000, 3)
        results.append(case_result)

    return RunReport(
        suite=suite.name,
        prompt_hash=sha256_text(suite.prompt),
        suite_hash=sha256_text(json.dumps(suite.to_dict(), sort_keys=True, ensure_ascii=False)),
        provider=getattr(active_provider, "name", spec),
        model=getattr(active_provider, "model", None) or suite.model or "",
        cases=results,
        created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        version=__version__,
    )
