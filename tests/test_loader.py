import json

import pytest

from promptregress.loader import load_suite, render_template


def _write(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_render_template_replaces_and_validates():
    assert render_template("你好 {{ name }}，欢迎", {"name": "小明"}) == "你好 小明，欢迎"
    assert render_template("没有占位符", {}) == "没有占位符"
    with pytest.raises(ValueError, match="missing variable 'age'"):
        render_template("年龄 {{age}}", {"name": "小明"})


def test_load_yaml_with_inline_prompt_merges_checks(tmp_path):
    path = _write(
        tmp_path,
        "suite.yml",
        """
name: demo
description: demo suite
prompt: "你是一个助手"
provider: mock
model: m1
checks:
  - type: max_length
    value: 100
mock:
  c1: hello
cases:
  - id: c1
    input: hi
    vars:
      name: 小明
    checks:
      - type: contains
        value: hi
""",
    )
    suite = load_suite(path)
    assert suite.name == "demo"
    assert suite.prompt == "你是一个助手"
    assert suite.provider == "mock"
    assert suite.model == "m1"
    assert suite.mock == {"c1": "hello"}
    assert suite.base_dir == str(tmp_path.resolve())
    assert len(suite.cases) == 1
    assert suite.cases[0].vars == {"name": "小明"}
    assert [c["type"] for c in suite.cases[0].checks] == ["max_length", "contains"]
    assert suite.to_dict()["name"] == "demo"
    assert "base_dir" not in suite.to_dict()


def test_load_json_with_prompt_file(tmp_path):
    _write(tmp_path, "prompt.txt", "系统提示词")
    path = _write(
        tmp_path,
        "suite.json",
        json.dumps(
            {
                "name": "json-suite",
                "prompt_file": "prompt.txt",
                "cases": [{"id": "a", "input": "问题"}],
            },
            ensure_ascii=False,
        ),
    )
    suite = load_suite(path)
    assert suite.prompt == "系统提示词"
    assert suite.provider is None
    assert suite.model is None
    assert suite.cases[0].checks == []


def test_load_suite_rejects_bad_inputs(tmp_path):
    with pytest.raises(ValueError, match="suite file not found"):
        load_suite(tmp_path / "missing.yml")

    bad_yaml = _write(tmp_path, "bad.yml", "name: [unclosed")
    with pytest.raises(ValueError, match="invalid YAML"):
        load_suite(bad_yaml)

    bad_json = _write(tmp_path, "bad.json", "{oops")
    with pytest.raises(ValueError, match="invalid JSON"):
        load_suite(bad_json)

    not_mapping = _write(tmp_path, "list.yml", "- a\n- b\n")
    with pytest.raises(ValueError, match="must contain a mapping"):
        load_suite(not_mapping)

    unknown = _write(tmp_path, "unknown.yml", "name: x\nprompt: p\ncases: []\nextra: 1\n")
    with pytest.raises(ValueError, match="unknown suite field"):
        load_suite(unknown)

    both = _write(
        tmp_path,
        "both.yml",
        "name: x\nprompt: p\nprompt_file: f.txt\ncases: [{id: a, input: q}]\n",
    )
    with pytest.raises(ValueError, match="exactly one"):
        load_suite(both)

    neither = _write(tmp_path, "neither.yml", "name: x\ncases: [{id: a, input: q}]\n")
    with pytest.raises(ValueError, match="exactly one"):
        load_suite(neither)

    no_name = _write(tmp_path, "noname.yml", "prompt: p\ncases: [{id: a, input: q}]\n")
    with pytest.raises(ValueError, match="name must be a string"):
        load_suite(no_name)

    empty_name = _write(
        tmp_path, "emptyname.yml", "name: ' '\nprompt: p\ncases: [{id: a, input: q}]\n"
    )
    with pytest.raises(ValueError, match="name must not be empty"):
        load_suite(empty_name)

    missing_prompt = _write(
        tmp_path,
        "missingprompt.yml",
        "name: x\nprompt_file: nope.txt\ncases: [{id: a, input: q}]\n",
    )
    with pytest.raises(ValueError, match="prompt file not found"):
        load_suite(missing_prompt)

    _write(tmp_path, "empty.txt", "   \n")
    empty_prompt = _write(
        tmp_path, "emptyprompt.yml", "name: x\nprompt_file: empty.txt\ncases: [{id: a, input: q}]\n"
    )
    with pytest.raises(ValueError, match="prompt file is empty"):
        load_suite(empty_prompt)

    bad_provider = _write(
        tmp_path, "badprovider.yml", "name: x\nprompt: p\nprovider: 3\ncases: [{id: a, input: q}]\n"
    )
    with pytest.raises(ValueError, match="provider must be a string"):
        load_suite(bad_provider)

    bad_model = _write(
        tmp_path, "badmodel.yml", "name: x\nprompt: p\nmodel: 3\ncases: [{id: a, input: q}]\n"
    )
    with pytest.raises(ValueError, match="model must be a string"):
        load_suite(bad_model)

    bad_checks = _write(
        tmp_path,
        "badchecks.yml",
        "name: x\nprompt: p\nchecks: not-a-list\ncases: [{id: a, input: q}]\n",
    )
    with pytest.raises(ValueError, match="checks must be a list"):
        load_suite(bad_checks)

    bad_check_item = _write(
        tmp_path,
        "badcheck.yml",
        "name: x\nprompt: p\nchecks: [{type: nope}]\ncases: [{id: a, input: q}]\n",
    )
    with pytest.raises(ValueError, match=r"checks\[0\]: unknown check type"):
        load_suite(bad_check_item)

    bad_mock = _write(
        tmp_path,
        "badmock.yml",
        "name: x\nprompt: p\nmock: {a: 1}\ncases: [{id: a, input: q}]\n",
    )
    with pytest.raises(ValueError, match="mock must be a mapping"):
        load_suite(bad_mock)

    no_cases = _write(tmp_path, "nocases.yml", "name: x\nprompt: p\ncases: []\n")
    with pytest.raises(ValueError, match="non-empty list"):
        load_suite(no_cases)

    bad_case = _write(tmp_path, "badcase.yml", "name: x\nprompt: p\ncases: [1]\n")
    with pytest.raises(ValueError, match=r"cases\[0\] must be a mapping"):
        load_suite(bad_case)

    unknown_case = _write(
        tmp_path,
        "unknowncase.yml",
        "name: x\nprompt: p\ncases: [{id: a, input: q, extra: 1}]\n",
    )
    with pytest.raises(ValueError, match="unknown field"):
        load_suite(unknown_case)

    missing_id = _write(tmp_path, "noid.yml", "name: x\nprompt: p\ncases: [{input: q}]\n")
    with pytest.raises(ValueError, match=r"cases\[0\]\.id must be a string"):
        load_suite(missing_id)

    duplicate = _write(
        tmp_path,
        "dup.yml",
        "name: x\nprompt: p\ncases: [{id: a, input: q1}, {id: a, input: q2}]\n",
    )
    with pytest.raises(ValueError, match="duplicate case id"):
        load_suite(duplicate)

    missing_input = _write(tmp_path, "noinput.yml", "name: x\nprompt: p\ncases: [{id: a}]\n")
    with pytest.raises(ValueError, match=r"cases\[0\]\.input must be a string"):
        load_suite(missing_input)

    bad_vars = _write(
        tmp_path,
        "badvars.yml",
        "name: x\nprompt: p\ncases: [{id: a, input: q, vars: {k: 1}}]\n",
    )
    with pytest.raises(ValueError, match="vars must be a mapping"):
        load_suite(bad_vars)

    bad_case_checks = _write(
        tmp_path,
        "badcasechecks.yml",
        "name: x\nprompt: p\ncases: [{id: a, input: q, checks: [{type: nope}]}]\n",
    )
    with pytest.raises(ValueError, match=r"cases\[0\]\.checks\[0\]"):
        load_suite(bad_case_checks)
