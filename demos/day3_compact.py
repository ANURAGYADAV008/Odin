"""ODIN Day 3 — compact demo: context compaction wired into the turn loop.

Concept: `compact` runs as the loop's before_turn hook, replacing old turns
with one summary user message while keeping recent work intact.

Design rules:
- The hook is passed directly to run_loop as `before_turn=lambda ...`.
- A low budget plus four ordered tool calls forces one real compaction.
- Events, the compacted transcript, and the final answer print for verification.
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from odin import provider
from odin.context import compact
from odin.loop import run_loop
from odin.security import Policy
from odin.tools import core_tools

MODEL = provider.DEFAULT_MODEL
BUDGET_TOKENS = 250
TASK = (
    "Complete all five steps without stopping early, making exactly one tool "
    "call per turn. Do not give a final answer until step 5 is done. Steps: "
    "1) write step1.txt containing 'one'; "
    "2) write step2.txt containing 'two'; "
    "3) write step3.txt containing 'three'; "
    "4) list files; "
    "5) state which files exist in the scratch directory."
)
SYSTEM = (
    "You are a careful coding assistant working inside a scratch directory. "
    "Carry out the request with the provided tools. Make exactly one tool call "
    "per turn and keep going until every requested step is complete. The "
    "policy layer decides what is allowed: if a call is BLOCKED or returns an "
    "ERROR, report it plainly and civilly, never work around it, and never "
    "claim success without a confirming tool result."
)


def print_event(kind: str, payload: object) -> None:
    """Print loop events so tool calls, results, and the answer are visible."""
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


def main(task: str = TASK) -> str:
    """Run an ordered multi-step task with compaction enabled."""
    scratch = tempfile.mkdtemp(prefix="odin_day3_")
    tools = {item.name: item for item in core_tools(scratch)}
    policy = Policy("yolo")
    messages = [{"role": "user", "text": task}]
    print(f"scratch: {scratch}")
    print(f"budget: {BUDGET_TOKENS} estimated tokens")
    answer = run_loop(
        MODEL,
        SYSTEM,
        messages,
        tools,
        on_event=print_event,
        before_tool=policy.check,
        before_turn=lambda msgs: compact(MODEL, msgs, BUDGET_TOKENS),
    )
    print_transcript(messages)
    print(f"\nfinal: {answer}")
    return answer


if __name__ == "__main__":
    main(" ".join(sys.argv[1:]).strip() or TASK)
