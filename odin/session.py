"""ODIN Day 5 — session: durable JSONL transcripts with crash repair.

Concept: a conversation is an append-only JSONL file under SESSION_DIR; loading
stops at a torn tail and fills in placeholder tool results for calls that never
finished before a process restart.

Design rules:
- One JSON object per line with ensure_ascii=False; append opens per message.
- A malformed line is a torn tail: keep prior messages, stop reading there.
- Repair only answers unanswered tool calls from the last assistant message.
- Names are <unix-timestamp>-<slug>.jsonl with a 40-char alphanumeric/dash slug.
"""

import json
import re
import time
from pathlib import Path

SESSION_DIR = ".odin/sessions"
_MAX_SLUG = 40
_INTERRUPTED = "Interrupted before this ran (process restarted)."


def _slugify(label: str) -> str:
    """Lowercase a label to alphanumerics and dashes, clipped to 40 chars."""
    slug = re.sub(r"[^A-Za-z0-9]+", "-", str(label).lower()).strip("-")
    return slug[:_MAX_SLUG].strip("-") or "session"


def _session_dir(workdir: str) -> Path:
    """Return the session directory path inside `workdir`."""
    return Path(workdir) / SESSION_DIR


def new_session(workdir: str, label: str = "session") -> str:
    """Create the session directory and return a new timestamped JSONL path."""
    directory = _session_dir(workdir)
    directory.mkdir(parents=True, exist_ok=True)
    slug = _slugify(label)
    stamp = int(time.time())
    while True:
        path = directory / f"{stamp}-{slug}.jsonl"
        try:
            # Exclusive create avoids clobbering sessions made in the same second.
            with open(path, "x", encoding="utf-8"):
                pass
            return str(path)
        except FileExistsError:
            stamp += 1


def append(path: str, message: dict) -> None:
    """Append one message as a JSON line with non-ASCII text preserved."""
    with open(path, "a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(message, ensure_ascii=False) + "\n")


def repair(messages: list[dict]) -> list[dict]:
    """Answer the last assistant's missing tool calls with placeholder results.

    Mutates and returns `messages`. Tool results are matched to calls by count,
    so every call beyond the number of following tool messages is filled in.
    """
    last = -1
    for index, message in enumerate(messages):
        if isinstance(message, dict) and message.get("role") == "assistant":
            last = index
    if last < 0:
        return messages
    calls = messages[last].get("tool_calls") or []
    if not isinstance(calls, list):
        calls = []
    answered = sum(
        1 for message in messages[last + 1:]
        if isinstance(message, dict) and message.get("role") == "tool"
    )
    for call in calls[answered:]:
        name = call.get("name", "") if isinstance(call, dict) else ""
        messages.append({"role": "tool", "name": name, "text": _INTERRUPTED})
    return messages


def load(path: str) -> list[dict]:
    """Read a session until a torn tail, repair pairing, and return messages."""
    messages: list[dict] = []
    try:
        handle = open(path, encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return []
    with handle:
        for line in handle:
            try:
                messages.append(json.loads(line))
            except json.JSONDecodeError:
                break  # torn tail from a crash: everything before it is valid
    return repair(messages)


def latest(workdir: str) -> str | None:
    """Return the newest .jsonl session path in `workdir`, or None if none."""
    directory = _session_dir(workdir)
    if not directory.is_dir():
        return None
    files = list(directory.glob("*.jsonl"))
    if not files:
        return None
    return str(max(files, key=lambda path: (path.stat().st_mtime_ns, path.name)))
