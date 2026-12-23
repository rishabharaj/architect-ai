from __future__ import annotations

from app.core.json_utils import clean_model_response, extract_json


def test_clean_model_response_strips_think_and_fences() -> None:
    raw = '<think>reasoning {not json}</think>\n```json\n{"a": 1}\n```'
    assert clean_model_response(raw) == '{"a": 1}'


def test_extract_json_direct() -> None:
    assert extract_json('{"categories": ["Frontend"], "ok": true}') == {
        "categories": ["Frontend"],
        "ok": True,
    }


def test_extract_json_with_noise_and_nested_braces() -> None:
    raw = (
        "<think>Let me think about {foo: bar}</think>\n"
        "Here is your JSON:\n"
        '{"question": {"id": "q1", "text": "Use {brackets} and \\"quotes\\"?"}}\n'
        "Hope that helps!"
    )
    parsed = extract_json(raw)
    assert parsed == {
        "question": {
            "id": "q1",
            "text": 'Use {brackets} and "quotes"?',
        }
    }


def test_extract_json_returns_none_for_invalid_or_array() -> None:
    assert extract_json("no json here") is None
    assert extract_json("[1, 2, 3]") is None
    assert extract_json('{"broken": ') is None
