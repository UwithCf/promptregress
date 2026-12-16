import pytest

from promptregress.checks import evaluate_check, validate_check


def test_validate_check_accepts_all_builtin_types():
    validate_check({"type": "contains", "value": "abc"})
    validate_check({"type": "not_contains", "value": "abc"})
    validate_check({"type": "regex", "value": r"a+\.", "case_sensitive": True})
    validate_check({"type": "equals", "value": "abc"})
    validate_check({"type": "starts_with", "value": "abc"})
    validate_check({"type": "ends_with", "value": "abc"})
    validate_check({"type": "json_valid"})
    validate_check({"type": "json_has_key", "value": "a.b"})
    validate_check({"type": "min_length", "value": 0})
    validate_check({"type": "max_length", "value": 10})
    validate_check({"type": "any_of", "value": ["a", "b"]})
    validate_check({"type": "all_of", "value": ["a", "b"]})
    validate_check({"type": "one_of", "value": ["a", "b"]})


@pytest.mark.parametrize(
    ("spec", "message"),
    [
        ("contains", "check must be a mapping"),
        ({}, "unknown check type"),
        ({"type": "nope"}, "unknown check type"),
        ({"type": "contains", "value": "x", "case_sensitive": "yes"}, "case_sensitive"),
        ({"type": "contains", "value": 1}, "non-empty string"),
        ({"type": "contains", "value": ""}, "non-empty string"),
        ({"type": "contains"}, "non-empty string"),
        ({"type": "json_has_key", "value": None}, "non-empty string"),
        ({"type": "any_of", "value": []}, "non-empty list"),
        ({"type": "any_of", "value": "a"}, "non-empty list"),
        ({"type": "all_of", "value": ["a", 1]}, "non-empty list"),
        ({"type": "one_of", "value": [""]}, "non-empty list"),
        ({"type": "min_length", "value": -1}, "non-negative integer"),
        ({"type": "max_length", "value": True}, "non-negative integer"),
        ({"type": "min_length", "value": "3"}, "non-negative integer"),
        ({"type": "regex", "value": "("}, "invalid regex"),
    ],
)
def test_validate_check_rejects_bad_specs(spec, message):
    with pytest.raises(ValueError, match=message):
        validate_check(spec)


def test_contains_and_not_contains_case_insensitive_by_default():
    assert evaluate_check("Hello 世界", {"type": "contains", "value": "hello"}).passed
    assert not evaluate_check("Hello 世界", {"type": "not_contains", "value": "HELLO"}).passed
    assert (
        evaluate_check(
            "Hello", {"type": "contains", "value": "hello", "case_sensitive": True}
        ).passed
        is False
    )


def test_contains_case_sensitive():
    assert evaluate_check(
        "Hello", {"type": "contains", "value": "Hello", "case_sensitive": True}
    ).passed
    assert not evaluate_check(
        "hello", {"type": "contains", "value": "Hello", "case_sensitive": True}
    ).passed
    assert evaluate_check(
        "hello", {"type": "not_contains", "value": "Hello", "case_sensitive": True}
    ).passed


def test_regex_check():
    assert evaluate_check("Order #42", {"type": "regex", "value": r"order\s+#\d+"}).passed
    assert not evaluate_check("Order #42", {"type": "regex", "value": r"refund"}).passed
    assert (
        evaluate_check("ORDER", {"type": "regex", "value": "order", "case_sensitive": True}).passed
        is False
    )


def test_equals_starts_with_ends_with():
    assert evaluate_check("  value  ", {"type": "equals", "value": "VALUE"}).passed
    assert not evaluate_check("other", {"type": "equals", "value": "value"}).passed
    assert evaluate_check("  同学你好，请问", {"type": "starts_with", "value": "同学你好"}).passed
    assert not evaluate_check("你好", {"type": "starts_with", "value": "同学你好"}).passed
    assert evaluate_check("回答结束。  ", {"type": "ends_with", "value": "结束。"}).passed
    assert not evaluate_check("结束。回答", {"type": "ends_with", "value": "结束。"}).passed


def test_json_checks_accept_raw_and_fenced_json():
    assert evaluate_check('{"a": 1}', {"type": "json_valid"}).passed
    assert evaluate_check('```json\n{"a": 1}\n```', {"type": "json_valid"}).passed
    assert evaluate_check(
        '你好\n```json\n{"a": {"b": 2}}\n```', {"type": "json_has_key", "value": "a.b"}
    ).passed
    assert not evaluate_check('{"a": 1}', {"type": "json_has_key", "value": "b"}).passed
    assert not evaluate_check('{"a": 1}', {"type": "json_has_key", "value": "a.b"}).passed
    result = evaluate_check("not-json", {"type": "json_valid"})
    assert not result.passed and "invalid JSON" in result.detail
    result = evaluate_check("not-json", {"type": "json_has_key", "value": "a"})
    assert not result.passed and "not JSON" in result.detail
    result = evaluate_check('["a"]', {"type": "json_has_key", "value": "a"})
    assert not result.passed


def test_length_checks():
    assert evaluate_check("  abcd  ", {"type": "min_length", "value": 4}).passed
    assert not evaluate_check(" ab ", {"type": "min_length", "value": 4}).passed
    assert evaluate_check("abcd", {"type": "max_length", "value": 4}).passed
    assert not evaluate_check("abcde", {"type": "max_length", "value": 4}).passed


def test_any_all_one_of():
    assert evaluate_check("Hello world", {"type": "any_of", "value": ["world", "x"]}).passed
    assert not evaluate_check("Hello world", {"type": "any_of", "value": ["x", "y"]}).passed
    assert evaluate_check("Hello world", {"type": "all_of", "value": ["hello", "world"]}).passed
    result = evaluate_check("Hello", {"type": "all_of", "value": ["hello", "world"]})
    assert not result.passed and "world" in result.detail
    assert evaluate_check("  Pass  ", {"type": "one_of", "value": ["pass", "fail"]}).passed
    assert not evaluate_check("maybe", {"type": "one_of", "value": ["pass", "fail"]}).passed


def test_evaluate_check_rejects_runtime_unknown_type():
    with pytest.raises(ValueError, match="unknown check type"):
        evaluate_check("x", {"type": "made_up", "value": "x"})
