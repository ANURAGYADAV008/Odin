"""ODIN Day 5 — harness: compose the week's pieces into one durable agent.

Concept: `Harness` owns one JSONL session over a working directory, building
its system prompt from ODIN.md memory and skills, exposing core tools plus
memory, skill, and sub-agent tools, and compacting the conversation through the
loop's before_turn hook.

Design rules:
- A durable harness appends user, assistant, and tool messages to its session.
- Loading heals a torn tail and persists crash-repair placeholders before reuse.
- Child harnesses run in memory with clean context, creating no extra files.
- budget_tokens covers system prompt, tool schemas, and messages together.
"""

import json
import os
from typing import Callable

from . import memory, provider, session, skills, subagent
from .context import compact, estimate_tokens
from .loop import run_loop
from .security import Policy
from .tools import Tool, core_tools, tool

DEFAULT_BUDGET_TOKENS = 12000


class Harness:
    """A durable, tool-using agent session bound to one working directory."""

    def __init__(
        self,
        workdir: str,
        model: str = provider.DEFAULT_MODEL,
        mode: str = "yolo",
        approver: Callable[[dict, str], bool] | None = None,
        policy: Policy | None = None,
        session_path: str | None = None,
        label: str = "session",
        resume: bool = False,
        budget_tokens: float = DEFAULT_BUDGET_TOKENS,
        max_turns: int = 80,
        depth: int = 0,
        max_depth: int = 2,
        on_event: Callable[[str, object], None] | None = None,
        system_extra: str = "",
        extra_tools: list[Tool] | None = None,
        persist: bool = True,
    ) -> None:
        """Create or reopen a harness session in `workdir` with all pieces wired."""
        self.workdir = os.fspath(workdir)
        os.makedirs(self.workdir, exist_ok=True)
        self.model = model
        self.policy = policy if policy is not None else Policy(mode, approver)
        self.depth = depth
        self.max_depth = max_depth
        self.max_turns = max_turns
        self.budget_tokens = budget_tokens
        self.on_event = on_event
        self.system_extra = system_extra
        self.extra_tools = list(extra_tools or [])
        self.persist = persist

        if not persist:
            self.session_path = None
            self.messages = []
        else:
            if session_path is None:
                existing = session.latest(self.workdir) if resume else None
                self.session_path = existing or session.new_session(self.workdir, label)
            else:
                self.session_path = os.fspath(session_path)
                parent = os.path.dirname(os.path.abspath(self.session_path))
                os.makedirs(parent, exist_ok=True)
                if not os.path.exists(self.session_path):
                    with open(self.session_path, "x", encoding="utf-8"):
                        pass
            self.messages = session.load(self.session_path)
            self._rewrite_session()  # heal torn tails and persist repair messages

        extras = [skills.catalog_prompt(self.workdir), system_extra]
        self.system = memory.build_system_prompt(
            self.workdir,
            extra="\n\n".join(part for part in extras if part),
        )
        self.tools = self._build_tools()
        specs = [item.spec for item in self.tools.values()]
        if budget_tokens and budget_tokens > 0:
            overhead = estimate_tokens([
                {"role": "system", "text": self.system},
                {"role": "tools", "text": str(specs)},
            ])
            self._message_budget: float | None = max(
                1.0, float(budget_tokens) - overhead
            )
        else:
            self._message_budget = None

    def _rewrite_session(self) -> None:
        """Rewrite the session file from the repaired in-memory transcript."""
        with open(self.session_path, "w", encoding="utf-8", newline="\n") as handle:
            for message in self.messages:
                handle.write(json.dumps(message, ensure_ascii=False) + "\n")

    def _build_tools(self) -> dict:
        """Build core tools plus memory, skill, and sub-agent tools."""
        workdir = self.workdir

        @tool("Load a skill's full SKILL.md instructions", name="Skill name from the catalog")
        def use_skill(name: str) -> str:
            """Load and return the named skill's full instructions."""
            return skills.read_skill(workdir, name)

        @tool("Save a durable project fact to ODIN.md", note="Short fact to remember")
        def remember(note: str) -> str:
            """Append `note` to project memory and confirm."""
            return memory.remember(workdir, note)

        spawn_agent = subagent.subagent_tool(
            self._child_harness, depth=self.depth, max_depth=self.max_depth
        )
        items = core_tools(workdir) + [use_skill, remember, spawn_agent]
        items += self.extra_tools
        return {item.name: item for item in items}

    def _child_harness(self, depth: int) -> "Harness":
        """Build a fresh-context child harness for the `spawn_agent` tool."""
        return Harness(
            self.workdir,
            model=self.model,
            policy=self.policy,
            budget_tokens=self.budget_tokens,
            max_turns=self.max_turns,
            depth=depth,
            max_depth=self.max_depth,
            on_event=self.on_event,
            system_extra=self.system_extra,
            extra_tools=self.extra_tools,
            persist=False,
        )

    def _emit(self, kind: str, payload: object) -> None:
        """Persist new assistant/tool messages, then forward the event."""
        if self.persist and self.session_path is not None:
            if kind == "assistant" and isinstance(payload, dict):
                session.append(self.session_path, payload)
            elif kind == "tool_end" and isinstance(payload, dict):
                session.append(self.session_path, {
                    "role": "tool",
                    "name": payload.get("name", ""),
                    "text": str(payload.get("result", "")),
                })
        if self.on_event is not None:
            self.on_event(kind, payload)

    def _before_turn(self, messages: list[dict]) -> list[dict]:
        """Compact the in-memory conversation with the harness message budget."""
        if self._message_budget is None:
            return messages
        updated = compact(self.model, messages, self._message_budget)
        if updated is not messages:
            self._emit("compact", {"before": len(messages), "after": len(updated)})
        return updated

    def run(self, task: str) -> str:
        """Append `task` as a user turn, run the loop, and return the final reply."""
        user_message = {"role": "user", "text": str(task)}
        self.messages.append(user_message)
        if self.persist and self.session_path is not None:
            session.append(self.session_path, user_message)
        return run_loop(
            self.model,
            self.system,
            self.messages,
            self.tools,
            on_event=self._emit,
            before_tool=self.policy.check,
            max_turns=self.max_turns,
            before_turn=self._before_turn if self._message_budget is not None else None,
        )

    def __call__(self, task: str) -> str:
        """Alias for `run(task)`."""
        return self.run(task)

    @classmethod
    def resume(cls, workdir: str, **kwargs) -> "Harness":
        """Reopen the latest session in `workdir`, or create one if none exists."""
        latest = session.latest(workdir)
        if latest is None:
            return cls(workdir, **kwargs)
        kwargs["session_path"] = latest
        return cls(workdir, **kwargs)
