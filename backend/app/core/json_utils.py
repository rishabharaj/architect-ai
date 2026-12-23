from __future__ import annotations

import json
import re
from typing import Any

_THINK_BLOCK_RE = re.compile(r"<think>[\s\S]*?</think>", re.IGNORECASE)
_CODE_FENCE_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)```", re.IGNORECASE)


def clean_model_response(text: str) -> str:
    """Strip DeepSeek `<think>` reasoning blocks and markdown code fences."""
    cleaned = _THINK_BLOCK_RE.sub("", text)
    cleaned = _CODE_FENCE_RE.sub(r"\1", cleaned)
    return cleaned.strip()


def extract_json(raw: str) -> dict[str, Any] | None:
    """Extract a valid JSON object from potentially noisy LLM output.

    Tries direct parsing after cleanup first, then falls back to string-aware
    outermost brace matching.
    """
    cleaned = clean_model_response(raw)

    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except (json.JSONDecodeError, TypeError):
        pass

    start = cleaned.find("{")
    if start == -1:
        return None

    depth = 0
    in_string = False
    escape = False

    for i in range(start, len(cleaned)):
        ch = cleaned[i]
        if escape:
            escape = False
            continue
        if ch == "\\":
            escape = True
            continue
        if ch == '"':
            in_string = not in_string
            continue
        if in_string:
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                try:
                    parsed = json.loads(cleaned[start : i + 1])
                    return parsed if isinstance(parsed, dict) else None
                except (json.JSONDecodeError, TypeError):
                    return None

    return None
