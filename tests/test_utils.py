"""Unit tests for shared utilities (JSON extraction, retry)."""

import pytest

from utils import extract_json, retry


class TestExtractJson:
    def test_plain_json(self):
        assert extract_json('{"topic": "x"}') == {"topic": "x"}

    def test_markdown_fenced_json(self):
        text = '```json\n{"topic": "x", "keywords": ["a"]}\n```'
        assert extract_json(text)["keywords"] == ["a"]

    def test_json_with_surrounding_prose(self):
        text = 'Here is the plan:\n{"topic": "x"}\nHope that helps!'
        assert extract_json(text) == {"topic": "x"}

    def test_no_json_raises(self):
        with pytest.raises(ValueError):
            extract_json("I cannot answer that.")


class TestRetry:
    def test_succeeds_after_transient_failures(self):
        calls = {"n": 0}

        @retry(attempts=3, base_delay_seconds=0.0)
        def flaky() -> str:
            calls["n"] += 1
            if calls["n"] < 3:
                raise ConnectionError("transient")
            return "ok"

        assert flaky() == "ok"
        assert calls["n"] == 3

    def test_raises_after_exhausting_attempts(self):
        @retry(attempts=2, base_delay_seconds=0.0)
        def always_fails() -> None:
            raise ValueError("permanent")

        with pytest.raises(ValueError):
            always_fails()

    def test_non_retriable_exception_propagates_immediately(self):
        calls = {"n": 0}

        @retry(attempts=3, base_delay_seconds=0.0, retriable=(ConnectionError,))
        def wrong_error() -> None:
            calls["n"] += 1
            raise KeyError("not retriable")

        with pytest.raises(KeyError):
            wrong_error()
        assert calls["n"] == 1
