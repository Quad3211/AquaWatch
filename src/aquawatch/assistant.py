"""Ask AquaWatch: chat assistant powered by Grok + local doc RAG (default).

Safe by design:

* **Questions** go to the Grok (xAI) Chat Completions API with retrieved chunks
  from allowlisted project docs (TF-IDF RAG). Numbers must come from those
  chunks or the on-screen context — never invent metrics.
* Optional fallback: set ``AQUAWATCH_CHAT_BACKEND=cursor`` to use the Cursor CLI
  in ``--mode ask`` (read-only) when a Cursor key is present.
* **Actions** are a fixed list of local checks (``SAFE_ACTIONS``) that AquaWatch
  runs itself. None of them change a file.
* API keys come from the environment or the project's gitignored ``.env``.
  AquaWatch never shows, logs or stores them, and redacts key-shaped strings.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from aquawatch import config

ASK_TIMEOUT_S = 360
OVERVIEW_DOC = "docs/AI_IN_AQUAWATCH.md"
HISTORY_TURNS = 6
CURSOR_KEY_NAMES = ("CURSOR_API_KEY",)
GROK_KEY_NAMES = ("GROK_API_KEY", "GROK_BUILD_API_KEY")
KEY_ENV_VARS = (*GROK_KEY_NAMES, *CURSOR_KEY_NAMES)

_SECRET = re.compile(r"\b(?:grok|key|sk|crsr|xai)_[A-Za-z0-9_\-]{16,}\b|\b[a-f0-9]{48,}\b")

GUIDE = """You are "Ask AquaWatch", the assistant inside the AquaWatch Streamlit app.
Who you talk to: water utility staff, students and visitors who may know nothing about
water networks or machine learning. Use short, plain sentences. Explain any technical word
the first time you use it. Prefer litres to m³ (1 m³ = 1,000 litres).

Facts you must keep:
- AquaWatch is a university research prototype. It uses SIMULATED data only and is not
  connected to any real utility system.
- A warning means "go and check this area", never "a leak is confirmed".
- Do not claim real-world accuracy, water savings, or NWC endorsement.
- The test-leak labels are only used to mark results, never to train.

Answer using (1) the retrieved project document chunks and (2) "What the app is showing
right now". Prefer docs/AI_IN_AQUAWATCH.md when the question is about features or AI use.
When rewriting a local summary, use only the facts and numbers in that summary and context;
do not invent metrics. Cite sources by path when you lean on a document chunk
(e.g. docs/BATTLEDIM.md). Keep answers short.
Never reveal API keys, secrets or the contents of .env files.
"""


@dataclass(frozen=True)
class SafeAction:
    label: str
    description: str
    args: tuple[str, ...]
    timeout_s: int
    slow: bool = False


SAFE_ACTIONS: dict[str, SafeAction] = {
    "checks": SafeAction(
        "Lint check",
        "Runs the linter (ruff), which checks the code for mistakes and style. Takes a few seconds.",
        ("-m", "ruff", "check", "."),
        120,
    ),
    "types": SafeAction(
        "Type check",
        "Runs mypy on the AquaWatch package.",
        ("-m", "mypy"),
        180,
    ),
    "demo": SafeAction(
        "Check the presentation demo",
        "Opens the app in a test browser and clicks through it, the same check used before a "
        "presentation. Takes about 30 seconds.",
        ("-m", "aquawatch.cli", "demo", "check"),
        300,
    ),
    "evaluate": SafeAction(
        "Compare every method",
        "Scores every detection method on the simulated network and prints the results table.",
        ("-m", "aquawatch.cli", "evaluate", "--dataset", "simulated"),
        600,
        slow=True,
    ),
    "tests": SafeAction(
        "Run all tests",
        "Runs the full test suite. Takes about 4 to 5 minutes.",
        ("-m", "pytest", "-q"),
        900,
        slow=True,
    ),
    "settings": SafeAction(
        "Show the settings",
        "Prints the thresholds AquaWatch uses and their fingerprint.",
        ("-m", "aquawatch.cli", "config"),
        60,
    ),
}


@dataclass(frozen=True)
class Reply:
    ok: bool
    text: str


def _key_from_env_file(names: tuple[str, ...], path: Path | None = None) -> str | None:
    path = path or Path(config.PROJECT_ROOT) / ".env"
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    wanted = {n.lower() for n in names}  # only the names asked for: never hand one vendor's key to another
    for line in lines:
        name, sep, value = line.partition("=")
        if sep and name.strip().lower() in wanted:
            value = value.strip().strip('"').strip("'")
            if value:
                return value
    return None


def _known_keys() -> list[str]:
    keys = [os.environ.get(name) or "" for name in KEY_ENV_VARS]
    keys += [
        _key_from_env_file((name,)) or "" for name in KEY_ENV_VARS
    ]  # every key in .env, not just the first
    return [k for k in keys if len(k) >= 8]


def chat_backend() -> str:
    """``grok`` (default) or ``cursor`` when explicitly requested."""
    raw = (os.environ.get("AQUAWATCH_CHAT_BACKEND") or "grok").strip().lower()
    return "cursor" if raw == "cursor" else "grok"


def cli_env() -> dict[str, str]:
    """Environment for the Cursor CLI process (fallback backend only)."""
    env = dict(os.environ)
    if not any(env.get(name) for name in CURSOR_KEY_NAMES):
        key = _key_from_env_file(CURSOR_KEY_NAMES)
        if key:
            env["CURSOR_API_KEY"] = key
    return env


def redact(text: str) -> str:
    for value in _known_keys():
        text = text.replace(value, "[hidden]")
    return _SECRET.sub("[hidden]", text)


def find_agent_command() -> list[str] | None:
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", "")) / "cursor-agent"
        direct = base / "node.exe", base / "index.js"
        if all(p.is_file() for p in direct):
            return [str(direct[0]), str(direct[1])]
        versions = base / "versions"
        if versions.is_dir():
            candidates = sorted(
                (d for d in versions.iterdir() if (d / "node.exe").is_file() and (d / "index.js").is_file()),
                key=lambda d: d.name,
                reverse=True,
            )
            if candidates:
                return [str(candidates[0] / "node.exe"), str(candidates[0] / "index.js")]
        return None
    for name in ("agent", "cursor-agent"):
        found = shutil.which(name)
        if found:
            return [found]
    return None


def has_cursor_key() -> bool:
    return any(os.environ.get(name) for name in CURSOR_KEY_NAMES) or (
        _key_from_env_file(CURSOR_KEY_NAMES) is not None
    )


def has_key() -> bool:
    """True when the active chat backend has credentials."""
    from aquawatch.llm import has_grok_key

    if chat_backend() == "cursor":
        return has_cursor_key()
    return has_grok_key() or has_cursor_key()


def setup_problem() -> str | None:
    """A plain-language reason the chat cannot work yet, or None when it is ready."""
    from aquawatch.llm import has_grok_key

    if chat_backend() == "cursor":
        if find_agent_command() is None:
            return (
                "The Cursor CLI is not installed on this computer. Install it from PowerShell with "
                "`irm 'https://cursor.com/install?win32=true' | iex`, then restart the app. "
                "Or unset AQUAWATCH_CHAT_BACKEND and use a GROK_API_KEY instead."
            )
        if not has_cursor_key():
            return (
                "Cursor chat backend needs CURSOR_API_KEY in .env (copy .env.example). "
                "Or use the default Grok backend with GROK_API_KEY."
            )
        return None
    if has_grok_key():
        return None
    if has_cursor_key() and find_agent_command() is not None:
        return None  # ask() will fall back to Cursor
    return (
        "No Grok API key. Put GROK_API_KEY=<your key> in the project's .env file "
        "(copy .env.example) and ask again. Get a key from the xAI console."
    )


def build_prompt(question: str, history: Sequence[tuple[str, str]], context: str) -> str:
    """Legacy single-string prompt (Cursor fallback). Prefer ``build_messages`` for Grok."""
    lines = [GUIDE, "", "What the app is showing right now:", context.strip() or "(nothing loaded)", ""]
    recent = list(history)[-HISTORY_TURNS:]
    if recent:
        lines.append("The conversation so far:")
        lines += [f"{'User' if role == 'user' else 'Assistant'}: {text}" for role, text in recent]
        lines.append("")
    lines += ["The user's new question:", question.strip()]
    return "\n".join(lines)


def build_messages(
    question: str,
    history: Sequence[tuple[str, str]],
    context: str,
    *,
    rag_query: str | None = None,
) -> list[dict[str, str]]:
    """System + user messages for Grok, including retrieved doc chunks."""
    from aquawatch.rag import format_chunks_for_prompt, retrieve_for_query

    query = (rag_query or question).strip()
    chunks = retrieve_for_query(query)
    docs = format_chunks_for_prompt(chunks)
    system = GUIDE + "\n\nRetrieved project document chunks (use these; cite paths):\n" + docs
    user_parts = [
        "What the app is showing right now:",
        context.strip() or "(nothing loaded)",
        "",
    ]
    recent = list(history)[-HISTORY_TURNS:]
    if recent:
        user_parts.append("The conversation so far:")
        user_parts += [f"{'User' if role == 'user' else 'Assistant'}: {text}" for role, text in recent]
        user_parts.append("")
    user_parts += ["The user's new question:", question.strip()]
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": "\n".join(user_parts)},
    ]


def ask_command(prompt: str) -> list[str]:
    """Full argument list for one Cursor ask. Never includes --force."""
    base = find_agent_command()
    if base is None:
        raise FileNotFoundError("Cursor CLI not found")
    return [
        *base,
        "--print",
        "--mode",
        "ask",
        "--trust",
        "--output-format",
        "text",
        "--workspace",
        str(config.PROJECT_ROOT),
        prompt,
    ]


def _ask_cursor(question: str, history: Sequence[tuple[str, str]], context: str) -> Reply:
    problem = setup_problem() if chat_backend() == "cursor" else None
    if chat_backend() == "cursor" and problem:
        return Reply(False, problem)
    if find_agent_command() is None:
        return Reply(False, "Cursor CLI is not installed; use GROK_API_KEY instead.")
    try:
        done = subprocess.run(
            ask_command(build_prompt(question, history, context)),
            cwd=config.PROJECT_ROOT,
            env=cli_env(),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=ASK_TIMEOUT_S,
            check=False,
            stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired:
        return Reply(
            False, f"The assistant took longer than {ASK_TIMEOUT_S // 60} minutes. Try a shorter question."
        )
    except OSError as exc:
        return Reply(False, f"Could not start the Cursor CLI: {exc}")
    out = redact((done.stdout or "").strip())
    if done.returncode == 0 and out:
        return Reply(True, out)
    err = redact((done.stderr or "").strip())
    if "Authentication required" in err or "login" in err.lower():
        return Reply(
            False,
            "No working Cursor API key. Put CURSOR_API_KEY in .env, or use GROK_API_KEY with the "
            "default Grok backend.",
        )
    return Reply(False, "The assistant could not answer: " + (err.splitlines()[-1] if err else "no reply."))


def _ask_grok(question: str, history: Sequence[tuple[str, str]], context: str) -> Reply:
    from aquawatch.llm import grok_chat, has_grok_key

    if not has_grok_key():
        if has_cursor_key() and find_agent_command() is not None:
            return _ask_cursor(question, history, context)
        return Reply(
            False,
            "No Grok API key. Put GROK_API_KEY=<your key> in the project's .env file "
            "(copy .env.example) and ask again.",
        )
    try:
        text = grok_chat(build_messages(question, history, context), timeout_s=ASK_TIMEOUT_S)
    except RuntimeError as exc:
        return Reply(False, redact(str(exc)))
    return Reply(True, redact(text))


def ask(question: str, history: Sequence[tuple[str, str]] = (), context: str = "") -> Reply:
    """Answer one question via Grok+RAG (default) or Cursor ask (fallback)."""
    if chat_backend() == "cursor":
        return _ask_cursor(question, history, context)
    problem = setup_problem()
    if problem and not has_cursor_key():
        return Reply(False, problem)
    return _ask_grok(question, history, context)


def explain(local_summary: str, context: str = "", *, kind: str = "comparison") -> Reply:
    """Rewrite a local plain-language summary via the active chat backend + RAG."""
    from aquawatch.plain_report import explain_prompt

    prompt = explain_prompt(kind, local_summary, context)
    rag_hint = f"{kind} {local_summary[:200]} {context[:200]}"
    if chat_backend() == "cursor":
        return ask(prompt, history=(), context=context)
    from aquawatch.llm import grok_chat, has_grok_key

    if not has_grok_key():
        return ask(prompt, history=(), context=context)
    try:
        messages = build_messages(prompt, (), context, rag_query=rag_hint)
        text = grok_chat(messages, timeout_s=ASK_TIMEOUT_S)
    except RuntimeError as exc:
        return Reply(False, redact(str(exc)))
    return Reply(True, redact(text))


def run_action(key: str) -> Reply:
    """Run one of the fixed SAFE_ACTIONS and return a short summary plus the last lines of output."""
    action = SAFE_ACTIONS[key]
    try:
        done = subprocess.run(
            [sys.executable, *action.args],
            cwd=config.PROJECT_ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=action.timeout_s,
            check=False,
            stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired:
        return Reply(
            False, f"{action.label} took longer than {action.timeout_s // 60} minutes and was stopped."
        )
    except OSError as exc:
        return Reply(False, f"{action.label} could not start: {exc}")
    output = redact(((done.stdout or "") + (done.stderr or "")).strip())
    tail = "\n".join(output.splitlines()[-25:])
    verdict = "finished without problems" if done.returncode == 0 else "found problems"
    return Reply(done.returncode == 0, f"**{action.label}** {verdict}.\n\n```text\n{tail}\n```")


__all__ = [
    "GUIDE",
    "SAFE_ACTIONS",
    "Reply",
    "SafeAction",
    "ask",
    "ask_command",
    "build_messages",
    "build_prompt",
    "chat_backend",
    "cli_env",
    "explain",
    "find_agent_command",
    "has_cursor_key",
    "has_key",
    "redact",
    "run_action",
    "setup_problem",
]
