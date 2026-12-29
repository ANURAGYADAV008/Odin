"""ODIN Day 5 — harness demo: one durable session composing the whole week.

Concept: `Harness` builds the memory/skills system prompt, exposes core plus
memory, skill, and sub-agent tools, compacts context, and persists every
message to a JSONL session under `.odin/sessions`.

Design rules:
- One fresh scratch directory exercises the full harness without touching repo.
- Events and the reloaded session transcript print for verification.
- Reopening the same session path continues the durable conversation.
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from odin import session
from odin.harness import Harness

DEFAULT_TASK = (
    "Create hello.txt containing exactly 'hello from Odin', read it back to "
    "confirm, then reply with one short sentence."
)


def print_event(kind: str, payload: object) -> None:
    """Print loop events so tool calls, results, and answers are visible."""
    if kind == "assistant" and isinstance(payload, dict):
        if payload.get("text"):
            print(f"[assistant] {payload['text']}")
        for call in payload.get("tool_calls") or []:
            print(f"[assistant tool_call] {call['name']}({call['args']})")
    elif kind == "tool_end" and isinstance(payload, dict):
        print(f"[tool result] {payload['name']}: {payload['result']}")
    else:
        print(f"[{kind}] {payload}")


def print_transcript(messages: list[dict]) -> None:
    """Print the stored neutral conversation in readable form."""
    print("\n--- transcript ---")
    for message in messages:
        role = message["role"]
        if role == "user":
            print(f"user: {message['text']}")
        elif role == "assistant":
            print(f"assistant: {message['text']}")
            for call in message["tool_calls"]:
                print(f"  tool_call: {call['name']}({call['args']})")
        else:
            print(f"tool[{message['name']}]: {message['text']}")


def main(task: str = DEFAULT_TASK) -> str:
    """Run one task through Harness and print the durable session it wrote."""
    scratch = tempfile.mkdtemp(prefix="odin_day5_")
    harness = Harness(
        scratch,
        label="harness-demo",
        budget_tokens=6000,
        max_turns=30,
        on_event=print_event,
    )
    print(f"scratch: {scratch}")
    print(f"session: {harness.session_path}")
    answer = harness.run(task)
    print_transcript(session.load(harness.session_path))
    print(f"\nfinal: {answer}")
    return answer


if __name__ == "__main__":
    main(" ".join(sys.argv[1:]).strip() or DEFAULT_TASK)
