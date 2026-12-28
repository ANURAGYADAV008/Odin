"""ODIN Day 4 — memory & skills demo: persistent project context and skill loading.

Concept: every run rebuilds the system prompt from the working directory,
injecting ODIN.md project memory and the skills catalog; `remember` and
`use_skill` plug in as ordinary tools beside the core toolset.

Design rules:
- ODIN.md and skills/ are data in the working directory, so behavior changes
  without editing harness code.
- System prompt = build_system_prompt(workdir, extra=catalog_prompt(workdir)).
- Compaction stays wired through before_turn with a configurable token budget
  covering the system prompt, tool schemas, and conversation together.
"""

import os
import sys
import tempfile
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from odin import memory, provider, skills
from odin.context import compact, estimate_tokens
from odin.loop import run_loop
from odin.security import Policy
from odin.tools import core_tools, tool

DEFAULT_BUDGET_TOKENS = 1500
DEMO_TASK = (
    "Write a two-sentence welcome message for the new tea shop described in "
    "project memory."
)
DEMO_SKILL = """---
name: brand-voice
description: Apply the house brand voice to customer-facing copy
---

# Brand voice

Write all customer-facing copy in enthusiastic pirate speak. Address the
reader as "matey", start with "Ahoy", and keep it warm and brief.
"""


def system_for(workdir: str) -> str:
    """Build the system prompt from base rules, ODIN.md memory, and skills."""
    return memory.build_system_prompt(workdir, extra=skills.catalog_prompt(workdir))


def build_tools(workdir: str) -> dict:
    """Return core tools plus `remember` and `use_skill` bound to `workdir`."""

    @tool("Load a skill's full SKILL.md instructions", name="Skill name from the catalog")
    def use_skill(name: str) -> str:
        """Load and return the named skill's full instructions."""
        return skills.read_skill(workdir, name)

    @tool("Save a durable project fact to ODIN.md", note="Short fact to remember")
    def remember(note: str) -> str:
        """Append `note` to project memory and confirm."""
        return memory.remember(workdir, note)

    items = core_tools(workdir) + [use_skill, remember]
    return {item.name: item for item in items}


def run_agent(
    workdir: str,
    task: str,
    budget_tokens: float = DEFAULT_BUDGET_TOKENS,
    max_turns: int = 80,
    on_event: Callable[[str, object], None] | None = None,
    on_compact: Callable[[int, int], None] | None = None,
) -> tuple[str, list[dict]]:
    """Run one fresh conversation over `workdir` with memory and skills wired in.

    Returns the final answer and the neutral transcript. `budget_tokens` is the
    whole-context budget: system prompt and tool schema tokens are subtracted
    before `compact` budgets the message list. `on_compact` receives message
    counts before and after whenever the before_turn hook compacts.
    """
    os.makedirs(workdir, exist_ok=True)
    messages = [{"role": "user", "text": task}]
    policy = Policy("yolo")
    emit = on_event or (lambda kind, payload: None)
    system = system_for(workdir)
    tools = build_tools(workdir)
    specs = [item.spec for item in tools.values()]
    overhead = estimate_tokens([
        {"role": "system", "text": system},
        {"role": "tools", "text": str(specs)},
    ])
    message_budget = max(1.0, float(budget_tokens) - overhead)

    def before_turn(msgs: list[dict]) -> list[dict]:
        before = len(msgs)
        updated = compact(provider.DEFAULT_MODEL, msgs, message_budget)
        if updated is not msgs:
            if on_compact is not None:
                on_compact(before, len(updated))
            else:
                emit("compact", {"before": before, "after": len(updated)})
        return updated

    answer = run_loop(
        provider.DEFAULT_MODEL,
        system,
        messages,
        tools,
        on_event=emit,
        before_tool=policy.check,
        max_turns=max_turns,
        before_turn=before_turn,
    )
    return answer, messages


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


def main(task: str = DEMO_TASK) -> str:
    """Seed memory and a brand-voice skill in a scratch dir, then run a task."""
    scratch = tempfile.mkdtemp(prefix="odin_day4_")
    confirmation = memory.remember(
        scratch, "The tea shop is called Ember Leaf and opens at dawn."
    )
    skill_path = Path(scratch) / skills.SKILLS_DIR / "brand-voice" / "SKILL.md"
    skill_path.parent.mkdir(parents=True, exist_ok=True)
    skill_path.write_text(DEMO_SKILL, encoding="utf-8")

    print(f"scratch: {scratch}")
    print(f"memory: {confirmation}")
    print("--- system prompt ---")
    print(system_for(scratch))
    answer, messages = run_agent(scratch, task, on_event=print_event)
    print_transcript(messages)
    print(f"\nfinal: {answer}")
    return answer


if __name__ == "__main__":
    main(" ".join(sys.argv[1:]).strip() or DEMO_TASK)
