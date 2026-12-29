"""ODIN Day 5 — subagent: depth-limited child harness tool for delegation.

Concept: `subagent_tool` wraps a harness factory as the `spawn_agent` tool so a
model can hand a self-contained task to a fresh child harness with clean state.

Design rules:
- The child cannot see the parent conversation; it only receives `task`.
- The tool has one string parameter, `task`, and returns child.run(task).
- Spawning refuses at or past max_depth so delegation cannot recurse forever.
"""

from typing import Callable

from .tools import Tool, tool

_DEPTH_LIMIT = "ERROR: sub-agent depth limit reached; do this task yourself"


def subagent_tool(make_harness: Callable, depth: int = 0, max_depth: int = 2) -> Tool:
    """Build the `spawn_agent` tool for a harness at recursion `depth`."""
    @tool(
        "Delegate a self-contained task to a fresh sub-agent with its own clean "
        "context. The child cannot see this conversation; returns the child's "
        "final report.",
        task="Self-contained task for the sub-agent",
    )
    def spawn_agent(task: str) -> str:
        """Run `task` in a fresh child harness, or refuse at the depth limit."""
        if depth >= max_depth:
            return _DEPTH_LIMIT
        child = make_harness(depth + 1)
        return child.run(task)
    return spawn_agent
