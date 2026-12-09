"""Grok HTTP client (stdlib urllib) — mocked, no network."""

from __future__ import annotations

import io
import json
import urllib.error

import pytest

from aquawatch import llm


def test_grok_api_key_from_env(monkeypatch):
    monkeypatch.setenv("GROK_API_KEY", "test-grok-key-1234567890")
    assert llm.grok_api_key() == "test-grok-key-1234567890"
    assert llm.has_grok_key()


def test_grok_build_alias(monkeypatch, tmp_path):
    monkeypatch.delenv("GROK_API_KEY", raising=False)
    monkeypatch.delenv("GROK_BUILD_API_KEY", raising=False)
    monkeypatch.setattr(llm.config, "PROJECT_ROOT", tmp_path)
    (tmp_path / ".env").write_text("GROK_BUILD_API_KEY=alias-key-abcdefghijklmnop\n", encoding="utf-8")
    assert llm.grok_api_key() == "alias-key-abcdefghijklmnop"


def test_grok_chat_posts_messages(monkeypatch):
    monkeypatch.setenv("GROK_API_KEY", "k" * 24)
    monkeypatch.setenv("GROK_MODEL", "grok-test")
    captured: dict = {}

    class FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps({"choices": [{"message": {"content": "  Grounded answer.  "}}]}).encode("utf-8")

    def fake_urlopen(req, timeout=0):
        captured["url"] = req.full_url
        captured["headers"] = dict(req.header_items())
        captured["body"] = json.loads(req.data.decode("utf-8"))
        captured["timeout"] = timeout
        return FakeResp()

    monkeypatch.setattr(llm.urllib.request, "urlopen", fake_urlopen)
    text = llm.grok_chat([{"role": "user", "content": "hi"}], timeout_s=30)
    assert text == "Grounded answer."
    assert captured["url"] == llm.DEFAULT_URL
    assert captured["body"]["model"] == "grok-test"
    assert captured["body"]["messages"][0]["content"] == "hi"
    assert "Bearer " in captured["headers"].get("Authorization", "")


def test_grok_chat_no_key_raises(monkeypatch, tmp_path):
    monkeypatch.delenv("GROK_API_KEY", raising=False)
    monkeypatch.delenv("GROK_BUILD_API_KEY", raising=False)
    monkeypatch.setattr(llm.config, "PROJECT_ROOT", tmp_path)
    with pytest.raises(RuntimeError, match="GROK_API_KEY"):
        llm.grok_chat([{"role": "user", "content": "hi"}])


def test_grok_chat_http_error(monkeypatch):
    monkeypatch.setenv("GROK_API_KEY", "k" * 24)

    def boom(req, timeout=0):
        raise urllib.error.HTTPError(
            url="https://api.x.ai/v1/chat/completions",
            code=401,
            msg="Unauthorized",
            hdrs=None,
            fp=io.BytesIO(b'{"error":"bad key"}'),
        )

    monkeypatch.setattr(llm.urllib.request, "urlopen", boom)
    with pytest.raises(RuntimeError, match="HTTP 401"):
        llm.grok_chat([{"role": "user", "content": "hi"}])
