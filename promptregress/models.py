"""Core data models for promptregress."""

from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, field
from typing import Any


def sha256_text(text: str) -> str:
    """Return a short content hash used to detect prompt or suite drift."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


@dataclass
class Case:
    """One input and check bundle executed against a prompt."""

    id: str
    input: str
    vars: dict[str, str] = field(default_factory=dict)
    checks: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class Suite:
    """A prompt plus the cases and checks that guard it."""

    name: str
    prompt: str
    cases: list[Case]
    provider: str | None = None
    model: str | None = None
    base_dir: str | None = None
    mock: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data.pop("base_dir", None)
        return data


@dataclass
class CheckResult:
    type: str
    passed: bool
    detail: str = ""


@dataclass
class CaseResult:
    id: str
    input: str
    output: str
    checks: list[CheckResult] = field(default_factory=list)
    latency_ms: float = 0.0
    error: str | None = None

    @property
    def passed(self) -> bool:
        return self.error is None and all(c.passed for c in self.checks)

    @property
    def score(self) -> float:
        if self.error is not None or not self.checks:
            return 0.0
        return sum(1 for c in self.checks if c.passed) / len(self.checks)


@dataclass
class RunReport:
    suite: str
    prompt_hash: str
    suite_hash: str
    provider: str
    model: str
    cases: list[CaseResult]
    created_at: str = ""
    version: str = ""

    @property
    def total(self) -> int:
        return len(self.cases)

    @property
    def passed(self) -> int:
        return sum(1 for c in self.cases if c.passed)

    @property
    def failed(self) -> int:
        return self.total - self.passed

    @property
    def pass_rate(self) -> float:
        return (self.passed / self.total) if self.total else 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "suite": self.suite,
            "prompt_hash": self.prompt_hash,
            "suite_hash": self.suite_hash,
            "provider": self.provider,
            "model": self.model,
            "created_at": self.created_at,
            "version": self.version,
            "summary": {
                "total": self.total,
                "passed": self.passed,
                "failed": self.failed,
                "pass_rate": self.pass_rate,
            },
            "cases": [asdict(c) for c in self.cases],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RunReport:
        cases = [
            CaseResult(
                id=c["id"],
                input=c["input"],
                output=c["output"],
                checks=[CheckResult(**chk) for chk in c.get("checks", [])],
                latency_ms=c.get("latency_ms", 0.0),
                error=c.get("error"),
            )
            for c in data.get("cases", [])
        ]
        return cls(
            suite=data.get("suite", ""),
            prompt_hash=data.get("prompt_hash", ""),
            suite_hash=data.get("suite_hash", ""),
            provider=data.get("provider", ""),
            model=data.get("model", ""),
            cases=cases,
            created_at=data.get("created_at", ""),
            version=data.get("version", ""),
        )
