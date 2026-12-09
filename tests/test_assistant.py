"""Tests for the Ask AquaWatch chat assistant (src/aquawatch/assistant.py) and its tab in app.py."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from aquawatch import assistant, config

FAKE_CLI = ["fake-node", "fake-index.js"]


@pytest.fixture
def fake_cli(monkeypatch):
    monkeypatch.setattr(assistant, "find_agent_command", lambda: list(FAKE_CLI))


@pytest.fixture
def cursor_backend(monkeypatch, fake_cli):
    monkeypatch.setenv("AQUAWATCH_CHAT_BACKEND", "cursor")
    monkeypatch.setenv("CURSOR_API_KEY", "cursor-test-key-1234567890")


@pytest.fixture
def grok_backend(monkeypatch):
    monkeypatch.setenv("AQUAWATCH_CHAT_BACKEND", "grok")
    monkeypatch.setenv("GROK_API_KEY", "grok-test-key-1234567890abcdef")
    monkeypatch.delenv("CURSOR_API_KEY", raising=False)


def _completed(stdout="", stderr="", code=0):
    return subprocess.CompletedProcess(args=[], returncode=code, stdout=stdout, stderr=stderr)


def test_questions_are_read_only_and_never_forced(fake_cli):
    cmd = assistant.ask_command("hello")
    assert cmd[: len(FAKE_CLI)] == FAKE_CLI
    assert cmd[cmd.index("--mode") + 1] == "ask"  # the CLI's read-only Q&A mode
    for dangerous in ("--force", "-f", "--yolo", "--auto-review", "--approve-mcps"):
        assert dangerous not in cmd
    assert cmd[cmd.index("--workspace") + 1] == str(config.PROJECT_ROOT)
    assert cmd[-1] == "hello"  # the question is one argument, never parsed by a shell


def test_ask_grok_sends_guide_rag_context_and_history(grok_backend, monkeypatch):
    seen: dict = {}

    def fake_chat(messages, timeout_s=0):
        seen["messages"] = messages
        seen["timeout_s"] = timeout_s
        return "AquaWatch flags unusual water use for a crew to check."

    monkeypatch.setattr("aquawatch.llm.grok_chat", fake_chat)
    monkeypatch.setattr(
        "aquawatch.rag.retrieve_for_query",
        lambda q, top_k=5: [
            __import__("aquawatch.rag", fromlist=["Chunk"]).Chunk(
                source="docs/AI_IN_AQUAWATCH.md",
                text="Ask AquaWatch uses Grok and local RAG.",
            )
        ],
    )
    reply = assistant.ask(
        "And why?", [("user", "What is it?"), ("assistant", "A prototype.")], "Warnings: 43"
    )
    assert reply.ok and "crew to check" in reply.text
    system = seen["messages"][0]["content"]
    user = seen["messages"][1]["content"]
    assert "SIMULATED data only" in system
    assert "AI_IN_AQUAWATCH" in system or "Grok" in system
    assert "Warnings: 43" in user and "User: What is it?" in user and "And why?" in user


def test_ask_cursor_sends_guide_context_and_history(cursor_backend, monkeypatch):
    seen = {}

    def fake_run(args, **kwargs):
        seen["args"], seen["kwargs"] = args, kwargs
        return _completed(stdout="AquaWatch flags unusual water use for a crew to check.")

    monkeypatch.setattr(assistant.subprocess, "run", fake_run)
    reply = assistant.ask(
        "And why?", [("user", "What is it?"), ("assistant", "A prototype.")], "Warnings: 43"
    )
    assert reply.ok and "crew to check" in reply.text
    prompt = seen["args"][-1]
    assert "SIMULATED data only" in prompt
    assert "Warnings: 43" in prompt and "User: What is it?" in prompt and prompt.endswith("And why?")
    assert "shell" not in seen["kwargs"]


def test_history_is_trimmed(fake_cli):
    history = [("user", f"q{i}") for i in range(20)]
    prompt = assistant.build_prompt("new", history, "")
    assert "q19" in prompt and "q0" not in prompt


def test_keys_never_reach_the_screen(grok_backend, monkeypatch):
    monkeypatch.setenv("GROK_API_KEY", "secret-value-123456789")
    leaked = "Your key is secret-value-123456789 and grok_" + "a1" * 20

    def fake_chat(messages, timeout_s=0):
        return leaked

    monkeypatch.setattr("aquawatch.llm.grok_chat", fake_chat)
    monkeypatch.setattr("aquawatch.rag.retrieve_for_query", lambda *a, **k: [])
    text = assistant.ask("show me the key").text
    assert "secret-value-123456789" not in text and "grok_a1" not in text
    assert text.count("[hidden]") >= 1


def test_not_signed_in_gives_plain_instructions(cursor_backend, monkeypatch):
    err = "Error: Authentication required. Please run 'agent login' first, or set CURSOR_API_KEY"
    monkeypatch.setattr(assistant.subprocess, "run", lambda *a, **k: _completed(stderr=err, code=1))
    reply = assistant.ask("hi")
    assert not reply.ok and ".env" in reply.text and "API key" in reply.text


def test_timeout_is_reported_not_raised(cursor_backend, monkeypatch):
    def slow(*a, **k):
        raise subprocess.TimeoutExpired(cmd="agent", timeout=1)

    monkeypatch.setattr(assistant.subprocess, "run", slow)
    reply = assistant.ask("hi")
    assert not reply.ok and "longer than" in reply.text


def test_missing_grok_key_explains_setup(monkeypatch, tmp_path):
    monkeypatch.setenv("AQUAWATCH_CHAT_BACKEND", "grok")
    for name in assistant.KEY_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(assistant.config, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(assistant, "find_agent_command", lambda: None)
    problem = assistant.setup_problem() or ""
    assert "GROK_API_KEY" in problem
    assert not assistant.ask("hi").ok


def test_missing_cli_explains_how_to_install(monkeypatch, tmp_path):
    monkeypatch.setenv("AQUAWATCH_CHAT_BACKEND", "cursor")
    monkeypatch.setattr(assistant, "find_agent_command", lambda: None)
    monkeypatch.setattr(assistant.config, "PROJECT_ROOT", tmp_path)
    for name in assistant.KEY_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    assert "install" in (assistant.setup_problem() or "").lower()
    assert not assistant.ask("hi").ok


def test_windows_starts_node_directly_never_cmd(monkeypatch, tmp_path):
    version = tmp_path / "cursor-agent" / "versions" / "2026.12.02-abc123"
    version.mkdir(parents=True)
    (version / "node.exe").write_text("")
    (version / "index.js").write_text("")
    (tmp_path / "cursor-agent" / "agent.cmd").write_text("")
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    cmd = assistant.find_agent_command()
    assert cmd == [str(version / "node.exe"), str(version / "index.js")]
    assert not any(part.endswith((".cmd", ".bat", ".ps1")) for part in cmd)


def test_windows_without_runtime_returns_none(monkeypatch, tmp_path):
    (tmp_path / "cursor-agent").mkdir()
    (tmp_path / "cursor-agent" / "agent.cmd").write_text("")
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert assistant.find_agent_command() is None


def test_only_listed_actions_can_run():
    with pytest.raises(KeyError):
        assistant.run_action("rm -rf /")
    for action in assistant.SAFE_ACTIONS.values():
        words = set(action.args)  # whole arguments, so "simulated" (a dataset name) is fine
        for word in ("pip", "git", "push", "commit", "--update-golden", "simulate", "train", "prepare"):
            assert word not in words, (action.label, word)


def test_settings_action_runs_for_real():
    reply = assistant.run_action("settings")
    assert reply.ok and "fingerprint" in reply.text


def test_chat_tab_answers_with_the_assistant(monkeypatch):
    from streamlit.testing.v1 import AppTest

    calls = []

    def fake_ask(question, history=(), context=""):
        calls.append((question, context))
        return assistant.Reply(True, "Zone 03 has the most extra water, so check it first.")

    monkeypatch.setattr(assistant, "setup_problem", lambda: None)
    monkeypatch.setattr(assistant, "ask", fake_ask)
    at = AppTest.from_file(str(Path(config.PROJECT_ROOT) / "app.py"), default_timeout=180).run()
    assert not at.exception
    at.chat_input(key="chat_input").set_value("Where should the crew go?").run()
    assert not at.exception
    assert calls and calls[0][0] == "Where should the crew go?"
    assert "Warning #1" in calls[0][1]  # the assistant sees what the app is showing
    assert any("check it first" in str(m.value) for m in at.markdown)


def test_chat_is_pointed_at_the_project_write_up():
    doc = Path(config.PROJECT_ROOT) / assistant.OVERVIEW_DOC
    text = doc.read_text(encoding="utf-8")
    assert assistant.OVERVIEW_DOC in assistant.GUIDE
    for heading in ("## 1. What AquaWatch does", "## 2. Feature list", "## 3. Each feature", "/ 10"):
        assert heading in text
    assert "simulated" in text.lower() and "not endorsed by NWC" in text


def test_key_is_read_from_env_file_and_only_given_to_the_cli(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text('# comment\nOTHER=1\nCURSOR_API_KEY="from-dotenv-123456789"\n', encoding="utf-8")
    monkeypatch.setattr(assistant.config, "PROJECT_ROOT", tmp_path)
    for name in assistant.KEY_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("AQUAWATCH_CHAT_BACKEND", "cursor")
    assert assistant.cli_env()["CURSOR_API_KEY"] == "from-dotenv-123456789"
    assert "CURSOR_API_KEY" not in __import__("os").environ  # the app's own environment is untouched
    assert assistant.has_cursor_key()
    assert "from-dotenv-123456789" not in assistant.redact("key=from-dotenv-123456789")
    monkeypatch.setenv("CURSOR_API_KEY", "already-set-123456789")
    assert assistant.cli_env()["CURSOR_API_KEY"] == "already-set-123456789"  # environment wins


def test_no_env_file_means_no_key(monkeypatch, tmp_path):
    monkeypatch.setenv("AQUAWATCH_CHAT_BACKEND", "grok")
    monkeypatch.setattr(assistant.config, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr("aquawatch.llm.config.PROJECT_ROOT", tmp_path)
    for name in assistant.KEY_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    assert "CURSOR_API_KEY" not in assistant.cli_env()
    assert not assistant.has_key()


def test_explain_calls_grok_with_rewrite_prompt(grok_backend, monkeypatch):
    captured: dict = {}

    def fake_chat(messages, timeout_s=0):
        captured["messages"] = messages
        return "In plain words: check Zone 02 first."

    monkeypatch.setattr("aquawatch.llm.grok_chat", fake_chat)
    monkeypatch.setattr("aquawatch.rag.retrieve_for_query", lambda *a, **k: [])
    reply = assistant.explain(
        "Warning #1 in Zone 02 lasted 3 hours. Estimated extra water: about 50 m³.",
        context="Method: Flow + pressure rule",
        kind="incident",
    )
    assert reply.ok and "Zone 02" in reply.text
    blob = "\n".join(m["content"] for m in captured["messages"])
    assert "Do not invent" in blob or "do not invent" in blob.lower()
    assert "Warning #1" in blob
    assert "Flow + pressure" in blob


def test_explain_crew_kind_builds_crew_prompt(grok_backend, monkeypatch):
    captured: dict = {}

    def fake_chat(messages, timeout_s=0):
        captured["messages"] = messages
        return "Check the meter in Zone 02, then listen on site."

    monkeypatch.setattr("aquawatch.llm.grok_chat", fake_chat)
    monkeypatch.setattr("aquawatch.rag.retrieve_for_query", lambda *a, **k: [])
    reply = assistant.explain(
        "Crew brief — Warning #1 in Zone 02 (11 h).",
        context="Area: Zone 02\nEstimated extra water: 120 m³",
        kind="crew",
    )
    assert reply.ok
    blob = "\n".join(m["content"] for m in captured["messages"])
    assert "job note" in blob.lower() or "crew" in blob.lower()
    assert "do not invent" in blob.lower()
    assert "Zone 02" in blob
    assert "diagnose" in blob.lower() or "confirmed" in blob.lower()


def test_chat_backend_defaults_to_grok(monkeypatch):
    monkeypatch.delenv("AQUAWATCH_CHAT_BACKEND", raising=False)
    assert assistant.chat_backend() == "grok"
    monkeypatch.setenv("AQUAWATCH_CHAT_BACKEND", "cursor")
    assert assistant.chat_backend() == "cursor"


def test_grok_key_is_never_given_to_cursor(monkeypatch, tmp_path):
    """.env.example lists GROK_API_KEY first: the Cursor CLI must still get only the Cursor key."""
    (tmp_path / ".env").write_text(
        "GROK_API_KEY=grok-only-value-1111111111\nCURSOR_API_KEY=cursor-only-value-2222222222\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(assistant.config, "PROJECT_ROOT", tmp_path)
    for name in assistant.KEY_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    assert assistant.cli_env()["CURSOR_API_KEY"] == "cursor-only-value-2222222222"
    masked = assistant.redact("a grok-only-value-1111111111 b cursor-only-value-2222222222")
    assert "grok-only-value" not in masked and "cursor-only-value" not in masked


def test_grok_key_alone_gives_cursor_nothing(monkeypatch, tmp_path):
    (tmp_path / ".env").write_text("GROK_API_KEY=grok-only-value-1111111111\n", encoding="utf-8")
    monkeypatch.setattr(assistant.config, "PROJECT_ROOT", tmp_path)
    for name in assistant.KEY_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    assert "CURSOR_API_KEY" not in assistant.cli_env()
    assert not assistant.has_cursor_key()
