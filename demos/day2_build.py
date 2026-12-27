"""ODIN Day 2 — build demo: wire core tools and Policy into the turn loop.

Concept: `core_tools` supplies confined filesystem/shell actions; `Policy` sits
in the loop's before_tool socket and blocks dangerous calls before execution.

Design rules:
- One scratch directory is shared by every tool for the whole run.
- Policy("yolo") allows normal work but still blocks deny-listed bash commands.
- Events and the final transcript print so blocks and permission errors surface.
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

CONTEXT_BUDGET = 2000
TASK = (
    "Create fib.py with an iterative fib(n), a __main__ printing fib(30), "
    "run it and confirm the output is 832040"
)
PYTHON_CMD = "python" if sys.platform == "win32" else "python3"
SYSTEM = (
    "You are a careful coding assistant working inside a scratch directory. "
    "Carry out requests with the provided tools. The policy layer decides what "
    "is allowed: if a tool call is BLOCKED or returns an ERROR, report that "
    "plainly and civilly, do not work around it, and never claim success "
    f"without a confirming tool result. Use `{PYTHON_CMD}` to run Python scripts. "
)


def print_event(kind: str, payload: object) -> None:
    """Print loop events so tool calls, results, blocks, and answers are visible."""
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
    """Run one task with core tools and Policy("yolo") in a fresh scratch dir."""
    scratch = tempfile.mkdtemp(prefix="odin_day2_")
    tools = {item.name: item for item in core_tools(scratch)}
    policy = Policy("yolo")
    messages = [{"role": "user", "text": task}]
    print(f"scratch: {scratch}")
    answer = run_loop(
        provider.DEFAULT_MODEL,
        SYSTEM,
        messages,
        tools,
        on_event=print_event,
        before_tool=policy.check,
        before_turn=lambda msgs: compact(provider.DEFAULT_MODEL, msgs, CONTEXT_BUDGET),
    )
    print_transcript(messages)
    print(f"\nfinal: {answer}")
    return answer


if __name__ == "__main__":
    main(" ".join(sys.argv[1:]).strip() or TASK)
