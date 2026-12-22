"""ODIN Day 1 — loop: the turn engine that drives the model and its tools.

Concept: a conversation loop alternating model replies with tool results.

Design rules:
- The loop owns neutral conversation state; provider owns Gemini wire format.
- Tool failures are data, never crashes: they return as ERROR tool results.
- before_tool can veto any call; on_event exposes each step of the turn.
- before_turn is the single context hook (day 3 plugs compaction in here).
"""

from typing import Any, Callable

from . import provider

TURN_LIMIT_PROMPT = "Turn limit reached; wrap up now."


def run_loop(
    model: str, system: str, messages: list[dict], tools: dict[str, Any],
    on_event: Callable[[str, Any], None], before_tool: Callable[[dict], str | None],
    max_turns: int = 80, before_turn: Callable[[list[dict]], list[dict]] | None = None,
) -> str:
    """Run model/tool turns until a final answer or `max_turns` is exhausted.

    Events: "assistant" with the stored message, "tool_start" with the call,
    and "tool_end" with {"name", "args", "result"}. Returns the final text.
    """
    specs = [tool.spec for tool in tools.values()]
    for _ in range(max_turns):
        if before_turn is not None:
            messages[:] = before_turn(messages)  # day 3 compaction seam
        reply = provider.complete(model, system, messages, specs)
        calls = reply.get("tool_calls") or []
        message = {"role": "assistant", "text": reply.get("text", ""), "tool_calls": calls}
        messages.append(message)
        on_event("assistant", message)
        if not calls:
            return message["text"]
        for call in calls:
            name, args = call.get("name", ""), call.get("args") or {}
            on_event("tool_start", call)
            reason = before_tool(call)
            if reason is not None:
                result = f"BLOCKED: {reason}"
            elif name not in tools:
                result = f"ERROR: unknown tool {name}"
            else:
                try:
                    result = tools[name].run(**args)
                except Exception as exc:  # a broken tool must never kill the loop
                    result = f"ERROR: {type(exc).__name__}: {exc}"
            messages.append({"role": "tool", "name": name, "text": str(result)})
            on_event("tool_end", {"name": name, "args": args, "result": str(result)})

    # Out of turns: make one tool-free call so the user still gets an answer.
    messages.append({"role": "user", "text": TURN_LIMIT_PROMPT})
    if before_turn is not None:
        messages[:] = before_turn(messages)
    reply = provider.complete(model, system, messages, [])
    message = {"role": "assistant", "text": reply.get("text", ""), "tool_calls": []}
    messages.append(message)
    on_event("assistant", message)
    return message["text"]
