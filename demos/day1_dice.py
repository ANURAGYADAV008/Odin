"""ODIN Day 1 — dice demo: a hand-written tool driven by the turn loop.

Concept: a tool is a tiny object exposing `.spec` (schema) and `.run(**args)`.

Design rules:
- The demo owns only the tool, the event printer, and the task; the loop owns
  the turn machinery and the provider owns the OpenAI wire format.
- Events print live, and the final transcript is printed for verification.
"""

import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from odin import provider
from odin.context import compact
from odin.loop import run_loop

CONTEXT_BUDGET = 2000
TASK = "Roll 3 dice and tell me whether the total beats 10"
SYSTEM = (
    "You are a concise assistant. When asked to roll dice, call the roll_dice "
    "tool with a string count, then answer using the returned rolls."
)


class RollDice:
    """A hand-written six-sided dice roller tool."""

    spec = {
        "schema": {
            "name": "roll_dice",
            "description": "Roll count six-sided dice",
            "parameters": {
                "type": "object",
                "properties": {
                    "count": {"type": "string", "description": "How many dice"}
                },
                "required": ["count"],
            },
        }
    }

    def run(self, count: str) -> list[int]:
        """Roll `count` six-sided dice and return the individual rolls."""
        n = int(count)
        if not 1 <= n <= 100:
            raise ValueError("count must be between 1 and 100")
        return [random.randint(1, 6) for _ in range(n)]


def print_event(kind: str, payload: object) -> None:
    """Print loop events inline, then the full transcript at the end."""
    if kind == "assistant" and isinstance(payload, dict):
        if payload.get("text"):
            print(f"[assistant] {payload['text']}")
        for call in payload.get("tool_calls") or []:
            print(f"[assistant tool_call] {call['name']}({call['args']})")
    elif kind == "tool_end" and isinstance(payload, dict):
        print(f"[tool result] {payload['name']}: {payload['result']}")
    else:
        print(f"[{kind}] {payload}")


def allow_all(call: dict) -> None:
    """Approve every tool call; Day 1 has no security policy yet."""
    return None


def main() -> None:
    """Run the dice task and print the message transcript."""
    messages = [{"role": "user", "text": TASK}]
    answer = run_loop(
        provider.DEFAULT_MODEL,
        SYSTEM,
        messages,
        {"roll_dice": RollDice()},
        on_event=print_event,
        before_tool=allow_all,
        before_turn=lambda msgs: compact(provider.DEFAULT_MODEL, msgs, CONTEXT_BUDGET),
    )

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
    print(f"\nfinal: {answer}")


if __name__ == "__main__":
    main()
