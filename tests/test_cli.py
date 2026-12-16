import json

from promptregress.cli import main


def _suite(tmp_path, name, mock_value):
    path = tmp_path / f"{name}.yml"
    path.write_text(
        f"""
name: {name}
prompt: 你是客服
provider: mock
mock:
  c1: "{mock_value}"
checks:
  - type: contains
    value: ok
cases:
  - id: c1
    input: 你好
""",
        encoding="utf-8",
    )
    return path


def test_version_and_list_checks(capsys):
    assert main(["version"]) == 0
    assert "promptregress 0.1.0" in capsys.readouterr().out

    assert main(["list-checks"]) == 0
    out = capsys.readouterr().out
    assert "contains" in out
    assert "json_valid" in out


def test_run_console_and_output_files(tmp_path, capsys):
    suite = _suite(tmp_path, "ok", "ok")
    json_out = tmp_path / "out" / "report.json"
    md_out = tmp_path / "out" / "report.md"
    html_out = tmp_path / "out" / "report.html"
    code = main(
        [
            "run",
            str(suite),
            "--json-out",
            str(json_out),
            "--md-out",
            str(md_out),
            "--html-out",
            str(html_out),
        ]
    )
    assert code == 0
    out = capsys.readouterr().out
    assert "[PASS] c1" in out
    data = json.loads(json_out.read_text(encoding="utf-8"))
    assert data["suite"] == "ok"
    assert data["cases"][0]["id"] == "c1"
    assert "# promptregress report: ok" in md_out.read_text(encoding="utf-8")
    assert "<!DOCTYPE html>" in html_out.read_text(encoding="utf-8")


def test_run_json_and_md_formats(tmp_path, capsys):
    suite = _suite(tmp_path, "fmt", "ok")
    assert main(["run", str(suite), "--format", "json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["summary"]["passed"] == 1

    assert main(["run", str(suite), "--format", "md"]) == 0
    assert "# promptregress report: fmt" in capsys.readouterr().out


def test_run_failure_exit_codes(tmp_path, capsys):
    suite = _suite(tmp_path, "fail", "bad")
    assert main(["run", str(suite)]) == 1
    out = capsys.readouterr().out
    assert "[FAIL] c1" in out

    assert main(["run", str(suite), "--min-pass-rate", "0"]) == 0
    capsys.readouterr()

    assert main(["run", str(suite), "--provider", "echo"]) == 1
    capsys.readouterr()


def test_run_provider_and_suite_errors(tmp_path, capsys):
    suite = _suite(tmp_path, "ok", "ok")
    assert main(["run", str(suite), "--provider", "unknown"]) == 2
    assert "error: unknown provider: 'unknown'" in capsys.readouterr().err

    assert main(["run", str(tmp_path / "missing.yml")]) == 2
    assert "error: suite file not found" in capsys.readouterr().err

    broken = tmp_path / "broken.yml"
    broken.write_text("name: x\nprompt: p\ncases: [{id: a, input: q}]\nchecks: [{type: nope}]\n")
    assert main(["run", str(broken)]) == 2
    assert "error: checks[0]: unknown check type" in capsys.readouterr().err


def test_run_openai_missing_api_key_reports_case_error(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    suite = tmp_path / "openai.yml"
    suite.write_text(
        "name: live\nprompt: p\nprovider: openai\nmodel: m1\ncases: [{id: a, input: q}]\n",
        encoding="utf-8",
    )
    assert main(["run", str(suite)]) == 1
    out = capsys.readouterr().out
    assert "error: ProviderError: environment variable OPENAI_API_KEY is not set" in out


def test_run_provider_override_uses_suite_model(tmp_path, capsys, monkeypatch):
    suite = tmp_path / "live.yml"
    suite.write_text(
        "name: live\nprompt: p\nprovider: mock\nmodel: m1\n"
        "checks: [{type: contains, value: ok}]\n"
        "cases: [{id: a, input: q}]\n",
        encoding="utf-8",
    )
    captured = {}

    class StubProvider:
        name = "stub"

        def complete(self, prompt, case):
            return "ok"

    def fake_build_provider(spec, mock):
        captured["spec"] = spec
        captured["mock"] = mock
        return StubProvider()

    monkeypatch.setattr("promptregress.cli.build_provider", fake_build_provider)
    assert main(["run", str(suite), "--provider", "openai"]) == 0
    assert captured["spec"] == "openai:m1"
    capsys.readouterr()


def test_diff_console_markdown_and_regression_gate(tmp_path, capsys):
    base_suite = _suite(tmp_path, "base", "ok")
    cur_suite = _suite(tmp_path, "current", "bad")
    base_json = tmp_path / "base.json"
    cur_json = tmp_path / "current.json"
    assert main(["run", str(base_suite), "--json-out", str(base_json)]) == 0
    capsys.readouterr()
    assert main(["run", str(cur_suite), "--json-out", str(cur_json), "--min-pass-rate", "0"]) == 0
    capsys.readouterr()

    diff_json = tmp_path / "diff.json"
    diff_md = tmp_path / "diff.md"
    diff_html = tmp_path / "diff.html"
    code = main(
        [
            "diff",
            str(base_json),
            str(cur_json),
            "--json-out",
            str(diff_json),
            "--md-out",
            str(diff_md),
            "--html-out",
            str(diff_html),
        ]
    )
    assert code == 1
    out = capsys.readouterr().out
    assert "[REGRESSED] c1" in out
    data = json.loads(diff_json.read_text(encoding="utf-8"))
    assert data["has_regression"] is True
    assert "| c1 | regressed |" in diff_md.read_text(encoding="utf-8")
    assert "promptregress diff" in diff_html.read_text(encoding="utf-8")

    assert main(["diff", str(base_json), str(cur_json), "--allow-regressions"]) == 0
    capsys.readouterr()

    assert main(["diff", str(base_json), str(cur_json), "--format", "json"]) == 1
    data = json.loads(capsys.readouterr().out)
    assert data["regressions"] == 1

    assert (
        main(["diff", str(base_json), str(cur_json), "--format", "md", "--allow-regressions"]) == 0
    )
    assert "# promptregress diff:" in capsys.readouterr().out


def test_diff_no_changes_and_errors(tmp_path, capsys):
    suite = _suite(tmp_path, "same", "ok")
    report = tmp_path / "report.json"
    assert main(["run", str(suite), "--json-out", str(report)]) == 0
    capsys.readouterr()
    assert main(["diff", str(report), str(report)]) == 0
    assert "no changes" in capsys.readouterr().out

    missing = tmp_path / "missing.json"
    assert main(["diff", str(missing), str(report)]) == 2
    assert "error: report file not found" in capsys.readouterr().err

    invalid = tmp_path / "invalid.json"
    invalid.write_text("{not json", encoding="utf-8")
    assert main(["diff", str(invalid), str(report)]) == 2
    assert "error: invalid report JSON" in capsys.readouterr().err

    not_object = tmp_path / "list.json"
    not_object.write_text("[]", encoding="utf-8")
    assert main(["diff", str(not_object), str(report)]) == 2
    assert "error: report file must contain a JSON object" in capsys.readouterr().err
