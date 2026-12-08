"""Grok (xAI) Chat Completions client via stdlib urllib — no extra pip dependency.

Key names (first match wins): GROK_API_KEY, GROK_BUILD_API_KEY, then the same
names in the project's gitignored ``.env``. Secrets are never logged here.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from aquawatch import config

GROK_KEY_NAMES = ("GROK_API_KEY", "GROK_BUILD_API_KEY")
DEFAULT_MODEL = "grok-4.7"
DEFAULT_URL = "https://api.x.ai/v1/chat/completions"
DEFAULT_TIMEOUT_S = 120


def _value_from_env_file(names: tuple[str, ...], path: Path | None = None) -> str | None:
    path = path or Path(config.PROJECT_ROOT) / ".env"
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    wanted = {n.lower() for n in names}
    for line in lines:
        name, sep, value = line.partition("=")
        if not sep:
            continue
        if name.strip().lower() in wanted:
            value = value.strip().strip('"').strip("'")
            if value:
                return value
    return None


def grok_api_key() -> str | None:
    for name in GROK_KEY_NAMES:
        val = os.environ.get(name) or ""
        if val.strip():
            return val.strip()
    return _value_from_env_file(GROK_KEY_NAMES)


def grok_model() -> str:
    env = (os.environ.get("GROK_MODEL") or "").strip()
    if env:
        return env
    from_file = _value_from_env_file(("GROK_MODEL",))
    if from_file:
        return from_file.strip()
    return DEFAULT_MODEL


def has_grok_key() -> bool:
    return grok_api_key() is not None


def grok_chat(
    messages: list[dict[str, str]],
    *,
    timeout_s: int = DEFAULT_TIMEOUT_S,
    model: str | None = None,
    url: str = DEFAULT_URL,
) -> str:
    """Send chat messages to xAI and return the assistant text.

    Raises ``RuntimeError`` with a plain-language reason on HTTP/API failures.
    """
    key = grok_api_key()
    if not key:
        raise RuntimeError(
            "No Grok API key. Put GROK_API_KEY=<your key> in the project's .env "
            "(copy .env.example) or set the environment variable."
        )
    body: dict[str, Any] = {
        "model": model or grok_model(),
        "messages": messages,
        "temperature": 0.2,
    }
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {key}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        raise RuntimeError(f"Grok API HTTP {exc.code}: {detail or exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Could not reach Grok API: {exc.reason}") from exc
    except TimeoutError as exc:
        raise RuntimeError(f"Grok API timed out after {timeout_s} seconds.") from exc

    try:
        content = payload["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError("Grok API returned an unexpected response shape.") from exc
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("Grok API returned an empty answer.")
    return content.strip()


__all__ = [
    "DEFAULT_MODEL",
    "GROK_KEY_NAMES",
    "grok_api_key",
    "grok_chat",
    "grok_model",
    "has_grok_key",
]
