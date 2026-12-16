import io
import json
import urllib.error

import pytest

from promptregress.models import Case
from promptregress.providers import (
    EchoProvider,
    MockProvider,
    OpenAIProvider,
    ProviderError,
    build_provider,
)


class FakeResponse:
    def __init__(self, body: bytes):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def read(self):
        return self.body


def _case(case_id="c1", text="你好"):
    return Case(id=case_id, input=text)


def test_mock_provider_matches_id_input_and_fallback():
    provider = MockProvider(responses={"c1": "by-id", "hello": "by-input"})
    assert provider.complete("prompt", _case("c1", "x")) == "by-id"
    assert provider.complete("prompt", _case("c2", "hello")) == "by-input"
    assert provider.complete("prompt", _case("c3", "other")) == "MOCK: other"
    assert MockProvider().name == "mock"


def test_echo_provider_returns_input():
    assert EchoProvider().complete("prompt", _case("c1", "原文")) == "原文"


def test_build_provider_variants():
    assert isinstance(build_provider(None), MockProvider)
    assert isinstance(build_provider("mock", {"a": "b"}), MockProvider)
    assert isinstance(build_provider("echo"), EchoProvider)
    provider = build_provider("openai")
    assert isinstance(provider, OpenAIProvider)
    assert provider.model == "gpt-4o-mini"
    assert provider.name == "openai:gpt-4o-mini"
    custom = build_provider("openai:my-model")
    assert custom.model == "my-model"
    with pytest.raises(ValueError, match="unknown provider"):
        build_provider("unknown")


def test_openai_provider_requires_api_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ProviderError, match="OPENAI_API_KEY"):
        OpenAIProvider().complete("prompt", _case())


def test_openai_provider_success_and_request(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "secret-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://example.test/v1/")
    captured = []

    def fake_urlopen(request, timeout):
        captured.append((request, timeout))
        body = json.dumps({"choices": [{"message": {"content": "模型回答"}}]}).encode()
        return FakeResponse(body)

    monkeypatch.setattr("promptregress.providers.urllib.request.urlopen", fake_urlopen)
    provider = OpenAIProvider(model="test-model", temperature=0.2, timeout=12.0)
    result = provider.complete("system prompt", _case("c1", "用户问题"))
    assert result == "模型回答"
    request, timeout = captured[0]
    assert request.full_url == "https://example.test/v1/chat/completions"
    assert request.get_header("Authorization") == "Bearer secret-key"
    assert request.get_header("Content-type") == "application/json"
    assert timeout == 12.0
    payload = json.loads(request.data.decode("utf-8"))
    assert payload == {
        "model": "test-model",
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": "system prompt"},
            {"role": "user", "content": "用户问题"},
        ],
    }


def test_openai_provider_default_base_url(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    seen = {}

    def fake_urlopen(request, timeout):
        seen["url"] = request.full_url
        return FakeResponse(json.dumps({"choices": [{"message": {"content": "ok"}}]}).encode())

    monkeypatch.setattr("promptregress.providers.urllib.request.urlopen", fake_urlopen)
    assert OpenAIProvider().complete("p", _case()) == "ok"
    assert seen["url"] == "https://api.openai.com/v1/chat/completions"


def test_openai_provider_http_error(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    error = urllib.error.HTTPError(
        "https://example.test",
        500,
        "server error",
        {"Content-Type": "text/plain"},
        io.BytesIO(b"boom"),
    )

    def fake_urlopen(request, timeout):
        raise error

    monkeypatch.setattr("promptregress.providers.urllib.request.urlopen", fake_urlopen)
    with pytest.raises(ProviderError, match="HTTP 500: boom"):
        OpenAIProvider(max_retries=0).complete("p", _case())


def test_openai_provider_network_and_json_errors(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "k")

    def raise_url(request, timeout):
        raise urllib.error.URLError("offline")

    monkeypatch.setattr("promptregress.providers.urllib.request.urlopen", raise_url)
    with pytest.raises(ProviderError, match="request failed: <urlopen error offline>"):
        OpenAIProvider(max_retries=0).complete("p", _case())

    def bad_json(request, timeout):
        return FakeResponse(b"{not json")

    monkeypatch.setattr("promptregress.providers.urllib.request.urlopen", bad_json)
    with pytest.raises(ProviderError, match="invalid JSON response"):
        OpenAIProvider().complete("p", _case())


def test_openai_provider_unexpected_shape(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "k")

    def fake_urlopen(request, timeout):
        return FakeResponse(json.dumps({"choices": []}).encode())

    monkeypatch.setattr("promptregress.providers.urllib.request.urlopen", fake_urlopen)
    with pytest.raises(ProviderError, match="unexpected response shape"):
        OpenAIProvider().complete("p", _case())


def test_openai_provider_retries_retryable_http_error(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    calls = []
    slept = []

    def fake_sleep(seconds):
        slept.append(seconds)

    def fake_urlopen(request, timeout):
        calls.append(1)
        if len(calls) == 1:
            raise urllib.error.HTTPError(
                "https://example.test",
                429,
                "rate limited",
                {"Retry-After": "1"},
                io.BytesIO(b"slow down"),
            )
        return FakeResponse(json.dumps({"choices": [{"message": {"content": "ok"}}]}).encode())

    monkeypatch.setattr("promptregress.providers.time.sleep", fake_sleep)
    monkeypatch.setattr("promptregress.providers.urllib.request.urlopen", fake_urlopen)
    provider = OpenAIProvider(max_retries=2, retry_backoff=0.25)
    assert provider.complete("p", _case()) == "ok"
    assert len(calls) == 2
    assert slept == [0.25]


def test_openai_provider_retries_network_error_then_raises(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    calls = []

    def fake_urlopen(request, timeout):
        calls.append(1)
        raise urllib.error.URLError("offline")

    monkeypatch.setattr("promptregress.providers.time.sleep", lambda _seconds: None)
    monkeypatch.setattr("promptregress.providers.urllib.request.urlopen", fake_urlopen)
    provider = OpenAIProvider(max_retries=2)
    with pytest.raises(ProviderError, match="request failed: <urlopen error offline>"):
        provider.complete("p", _case())
    assert len(calls) == 3

    provider = OpenAIProvider(max_retries=2, retry_backoff=0)
    with pytest.raises(ProviderError, match="request failed"):
        provider.complete("p", _case())


def test_openai_provider_does_not_retry_client_error(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    calls = []

    def fake_urlopen(request, timeout):
        calls.append(1)
        raise urllib.error.HTTPError(
            "https://example.test",
            400,
            "bad request",
            {},
            io.BytesIO(b"invalid"),
        )

    monkeypatch.setattr("promptregress.providers.time.sleep", lambda _seconds: None)
    monkeypatch.setattr("promptregress.providers.urllib.request.urlopen", fake_urlopen)
    with pytest.raises(ProviderError, match="HTTP 400: invalid"):
        OpenAIProvider(max_retries=2).complete("p", _case())
    assert len(calls) == 1
