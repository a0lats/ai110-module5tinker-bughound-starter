"""
Shared helpers for calling the AI model and validating what comes back.

Every AI call in the new features goes through `ask_json`, which:
- returns (None, reason) when there is no client, the call fails, or the reply is not valid JSON,
- runs a validator on the parsed JSON and returns (None, reason) if it fails,
so callers always have a clean fallback path.
"""

import json
import os
import re
from typing import Any, Callable, Optional, Tuple

PROMPTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prompts")


def load_prompt(filename: str) -> str:
    with open(os.path.join(PROMPTS_DIR, filename), "r", encoding="utf-8") as f:
        return f.read()


def can_call(client: Any) -> bool:
    return client is not None and hasattr(client, "complete")


def number_lines(code: str) -> str:
    return "\n".join(f"{n}| {text}" for n, text in enumerate(code.splitlines(), start=1))


def _extract_json(text: str) -> Any:
    text = (text or "").strip()
    fence = re.search(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.DOTALL | re.IGNORECASE)
    if fence:
        text = fence.group(1).strip()
    try:
        return json.loads(text)
    except Exception:
        pass
    # Fall back to the first {...} or [...] block in the reply.
    for opener, closer in (("{", "}"), ("[", "]")):
        start = text.find(opener)
        end = text.rfind(closer)
        if start != -1 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except Exception:
                continue
    return None


def ask_json(
    client: Any,
    system_file: str,
    user_file: str,
    replacements: dict,
    validator: Callable[[Any], Optional[Any]],
) -> Tuple[Optional[Any], str]:
    """Call the model with a prompt pair and return (validated_value, note)."""
    if not can_call(client):
        return None, "No AI model available (offline mode)."
    system_prompt = load_prompt(system_file)
    user_prompt = load_prompt(user_file)
    for key, value in replacements.items():
        user_prompt = user_prompt.replace("{{" + key + "}}", str(value))
    try:
        raw = client.complete(system_prompt=system_prompt, user_prompt=user_prompt)
    except Exception as e:
        return None, f"AI request failed: {e}"
    parsed = _extract_json(raw)
    if parsed is None:
        return None, "AI reply was not valid JSON."
    validated = validator(parsed)
    if validated is None:
        return None, "AI reply did not match the expected structure."
    return validated, "ok"


def clean_str(value: Any, max_len: int = 2000) -> Optional[str]:
    if not isinstance(value, str):
        return None
    value = value.strip()
    if not value:
        return None
    return value[:max_len]


def clean_str_list(value: Any, max_items: int = 10) -> Optional[list]:
    if not isinstance(value, list):
        return None
    out = [s for s in (clean_str(v, 500) for v in value) if s]
    return out[:max_items] if out else None
