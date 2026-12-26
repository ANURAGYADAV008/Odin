"""ODIN Day 2 — security: a before_tool policy that gates tool calls.

Concept: Policy.check plugs into run_loop's before_tool socket and returns None
to allow or a reason string to block.

Design rules:
- Deny-listed bash patterns are blocked in every mode, even yolo.
- Read tools are inert and always allowed; read-only blocks everything else.
- Safe mode asks an approver; no approver means refuse by default.
"""

import re
from typing import Callable

READ_TOOLS = {"read_file", "list_files", "grep"}

DENY_PATTERNS = [
    r"""\brm\s+(?:(?:-[A-Za-z]*[rf][A-Za-z]*|--(?:recursive|force))\s+)+"""
    r"""(?:["']?)(?:\$\{HOME\}|\$HOME|/|~)(?:/?\*?)(?:["']?)(?=\s|$|[;&|])""",
    r"\bsudo\b",
    r"\bmkfs(?:\.[A-Za-z0-9]+)?\b",
    r"\bdd\b[^\n;&|]*\bif=",
    r"\bcurl\b[^\n|]*\|\s*(?:sudo\s+)?(?:[^\s|]*/)?(?:ba|z|da|k)?sh\b",
    r"\bgit\s+push\b[^\n;&|]*(?:--force\b|-f\b)",
    r">\s*/dev/sd[a-z]",
]


class Policy:
    """Decide whether a tool call is allowed under one of three modes.

    Modes: "read-only" (reads only), "safe" (reads plus approver), "yolo" (all
    except deny-listed bash commands).
    """

    def __init__(self, mode: str = "safe", approver: Callable[[dict, str], bool] | None = None) -> None:
        """Create a policy; a missing approver refuses every safe-mode request."""
        if mode not in ("read-only", "safe", "yolo"):
            raise ValueError(f"unknown policy mode: {mode!r}")
        self.mode = mode
        self.approver = approver or (lambda call, reason: False)

    def check(self, call: dict) -> str | None:
        """Return None to allow `call`, or a reason string to block it."""
        name = call.get("name", "")
        args = call.get("args") if isinstance(call.get("args"), dict) else {}
        if name == "bash":
            command = str(args.get("command", ""))
            for pattern in DENY_PATTERNS:
                if re.search(pattern, command, re.IGNORECASE):
                    return f"blocked dangerous bash command matching {pattern!r}"
        if name in READ_TOOLS or self.mode == "yolo":
            return None
        if self.mode == "read-only":
            return f"read-only mode blocks {name}"
        reason = f"{name} requires approval"
        return None if self.approver(call, reason) else reason
