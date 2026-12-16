from promptregress.models import Case, Suite
from promptregress.providers import EchoProvider
from promptregress.runner import _resolve_provider_spec, run_suite


def test_run_suite_with_mock_and_template_vars():
    suite = Suite(
        name="demo",
        prompt="你好 {{name}}",
        cases=[
            Case(
                id="c1",
                input="问题 {{topic}}",
                vars={"name": "小明", "topic": "退款"},
                checks=[{"type": "contains", "value": "ok"}],
            )
        ],
        provider="mock",
        model="demo-model",
        mock={"c1": "ok 退款"},
    )
    report = run_suite(suite)
    assert report.suite == "demo"
    assert report.provider == "mock"
    assert report.model == "demo-model"
    assert report.passed == 1
    case = report.cases[0]
    assert case.input == "问题 退款"
    assert case.output == "ok 退款"
    assert case.checks[0].passed
    assert case.latency_ms >= 0
    assert report.prompt_hash
    assert report.suite_hash
    assert report.created_at
    assert report.version


def test_run_suite_captures_missing_var_and_provider_errors():
    suite = Suite(
        name="demo",
        prompt="你好 {{missing}}",
        cases=[Case(id="c1", input="hi", checks=[{"type": "contains", "value": "x"}])],
        provider="mock",
    )
    report = run_suite(suite)
    assert report.failed == 1
    assert "ValueError: missing variable 'missing'" in report.cases[0].error
    assert report.cases[0].output == ""

    class BrokenProvider:
        name = "broken"

        def complete(self, prompt, case):
            raise RuntimeError("provider down")

    suite2 = Suite(name="demo2", prompt="p", cases=[Case(id="c1", input="hi")])
    report2 = run_suite(suite2, BrokenProvider())
    assert report2.provider == "broken"
    assert report2.cases[0].error == "RuntimeError: provider down"


def test_run_suite_with_explicit_echo_provider():
    suite = Suite(name="echo", prompt="p", cases=[Case(id="c1", input="原样返回")])
    report = run_suite(suite, EchoProvider())
    assert report.provider == "echo"
    assert report.cases[0].output == "原样返回"


def test_resolve_provider_spec():
    base = Suite(name="s", prompt="p", cases=[Case(id="a", input="i")])
    assert _resolve_provider_spec(base) == "mock"
    assert _resolve_provider_spec(Suite(name="s", prompt="p", cases=[], provider="echo")) == "echo"
    assert (
        _resolve_provider_spec(Suite(name="s", prompt="p", cases=[], provider="openai", model="m1"))
        == "openai:m1"
    )
    assert (
        _resolve_provider_spec(
            Suite(name="s", prompt="p", cases=[], provider="openai:m2", model="m1")
        )
        == "openai:m2"
    )
