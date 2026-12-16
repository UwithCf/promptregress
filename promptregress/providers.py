"""Model providers for promptregress.

Core dependency-free providers: ``mock`` and ``echo``. The ``openai``
provider talks to any OpenAI-compatible chat completions endpoint through
stdlib urllib, so no SDK is required.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Protocol

from .models import Case


class ProviderError(RuntimeError):
    """Raised when a provider cannot produce a completion."""


class Provider(Protocol):
    name: str

    def complete(self, prompt: str, case: Case) -> str:  # pragma: no cover - protocol
        ...


@dataclass
class MockProvider:
    """Deterministic provider for demos, tests and CI without API keys."""

    name: str = "mock"
    responses: dict[str, str] = field(default_factory=dict)

    def complete(self, prompt: str, case: Case) -> str:
        if case.id in self.responses:
            return self.responses[case.id]
        if case.input in self.responses:
            return self.responses[case.input]
        return f"MOCK: {case.input}"


@dataclass
class EchoProvider:
    name: str = "echo"

    def complete(self, prompt: str, case: Case) -> str:
        return case.input


@dataclass
class OpenAIProvider:
    """Minimal OpenAI-compatible chat completions client (stdlib urllib)."""

    model: str = "gpt-4o-mini"
    api_key_env: str = "OPENAI_API_KEY"
    base_url_env: str = "OPENAI_BASE_URL"
    default_base_url: str = "https://api.openai.com/v1"
    temperature: float = 0.0
    timeout: float = 60.0
    max_retries: int = 2
    retry_backoff: float = 0.5
    name: str = "openai"

    def __post_init__(self) -> None:
        self.name = f"openai:{self.model}"

    def complete(self, prompt: str, case: Case) -> str:
        api_key = os.environ.get(self.api_key_env)
        if not api_key:
            raise ProviderError(f"environment variable {self.api_key_env} is not set")
        base = os.environ.get(self.base_url_env, self.default_base_url).rstrip("/")
        payload = {
            "model": self.model,
            "temperature": self.temperature,
            "messages": [
                {"role": "system", "content": prompt},
                {"role": "user", "content": case.input},
            ],
        }
        request = urllib.request.Request(
            f"{base}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        attempt = 0
        while True:
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    data = json.loads(response.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as exc:
                body = exc.read().decode("utf-8", errors="replace")[:500]
                retryable = exc.code in {408, 409, 429, 500, 502, 503, 504}
                if not retryable or attempt >= self.max_retries:
                    raise ProviderError(f"HTTP {exc.code}: {body}") from exc
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                if attempt >= self.max_retries:
                    raise ProviderError(f"request failed: {exc}") from exc
            except json.JSONDecodeError as exc:
                raise ProviderError(f"invalid JSON response: {exc}") from exc
            delay = self.retry_backoff * (2**attempt)
            if delay > 0:
                time.sleep(delay)
            attempt += 1
        try:
            return data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError(f"unexpected response shape: {exc}") from exc


def build_provider(spec: str | None, mock: dict[str, str] | None = None) -> Provider:
    """Create a provider from a suite/spec string such as ``mock`` or ``openai:gpt-4o-mini``."""
    if not spec or spec == "mock":
        return MockProvider(responses=mock or {})
    if spec == "echo":
        return EchoProvider()
    if spec.startswith("openai"):
        _, _, model = spec.partition(":")
        return OpenAIProvider(model=model or "gpt-4o-mini")
    raise ValueError(f"unknown provider: {spec!r}")
