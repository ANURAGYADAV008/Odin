"""ODIN Day 3 — context: token estimate and transcript compaction for the loop.

Concept: `compact` is the `before_turn` hook that replaces old turns with one
summary user message so the task survives a tight token budget.

Design rules:
- Estimate tokens cheaply from message repr length at 4 chars per token.
- Leave within-budget or tiny transcripts untouched; never mutate the input.
- Keep the last KEEP_RECENT messages, dropping orphaned leading tool results.
- Summarize old turns through the neutral provider.complete seam, no tools.
"""

from . import provider

CHARS_PER_TOKEN = 4
KEEP_RECENT = 6
_MAX_TEXT = 2000
_SUMMARY_SYSTEM = (
    "You compress agent transcripts. Preserve: the original task, every file "
    "created or edited and its purpose, key decisions, unresolved errors, and "
    "what remains to be done. Be dense and factual."
)


def estimate_tokens(messages: list[dict]) -> float:
    """Estimate token count from the total string length of every message."""
    return sum(len(str(message)) for message in messages) / CHARS_PER_TOKEN


def _render_transcript(messages: list[dict]) -> str:
    """Render old messages as role-labelled lines with clipped text and calls."""
    lines: list[str] = []
    for message in messages:
        role = str(message.get("role", "?"))
        name = message.get("name")
        label = f"{role}[{name}]" if name else role
        text = str(message.get("text") or "")
        if len(text) > _MAX_TEXT:
            text = f"{text[:_MAX_TEXT]} ...[clipped]"
        calls = [
            str(call.get("name", "?"))
            for call in message.get("tool_calls") or []
        ]
        parts = [f"{label}: {text}" if text else f"{label}:"]
        if calls:
            parts.append(f"[tool calls: {', '.join(calls)}]")
        lines.append(" ".join(parts))
    return "\n".join(lines)


def compact(model: str, messages: list[dict], budget_tokens: float) -> list[dict]:
    """Summarize old messages when over budget, keep recent slice intact.

    Returns the original list when already within budget or at most
    KEEP_RECENT + 1 messages long. Otherwise returns a new list with one
    compacted user message followed by the last KEEP_RECENT non-orphan messages.
    """
    if estimate_tokens(messages) <= budget_tokens or len(messages) <= KEEP_RECENT + 1:
        return messages
    old, recent = messages[:-KEEP_RECENT], messages[-KEEP_RECENT:]
    transcript = _render_transcript(old)
    reply = provider.complete(
        model, _SUMMARY_SYSTEM, [{"role": "user", "text": transcript}]
    )
    summary = str(reply.get("text") or "")
    # A tool result whose assistant call fell into `old` is not valid here.
    while recent and recent[0].get("role") == "tool":
        recent.pop(0)
    return [
        {"role": "user", "text": f"[Conversation so far, compacted]\n{summary}"}
    ] + recent
