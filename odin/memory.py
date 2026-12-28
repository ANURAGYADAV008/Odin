"""ODIN Day 4 — memory: persistent project memory and the base system prompt.

Concept: one prompt builder injects platform, real working directory, project
memory from ODIN.md, and optional sections; `remember` appends memory bullets.

Design rules:
- The base prompt states Odin's core working rules in one shared constant.
- ODIN.md is plain markdown appended as `- note` lines and read back verbatim.
- The working directory shown to the model is always its real path.
"""

import os
import platform

MEMORY_FILE = "ODIN.md"
BASE_PROMPT = (
    "You are Odin, a small sharp coding agent working inside one directory "
    "with the tools provided. Act, don't narrate. Inspect before assuming. "
    "Prefer edit_file for small changes. Verify after building by running or "
    "re-reading. Never repeat a failing call unchanged. When complete, reply "
    "with a short summary and stop calling tools."
)


def build_system_prompt(workdir: str, extra: str = "") -> str:
    """Join base prompt, platform/path, optional ODIN.md memory, and extra."""
    real_dir = os.path.realpath(workdir)
    parts = [
        BASE_PROMPT,
        f"Platform: {platform.system()}. Working directory: {real_dir}.",
    ]
    memory_path = os.path.join(real_dir, MEMORY_FILE)
    if os.path.isfile(memory_path):
        with open(memory_path, encoding="utf-8", errors="replace") as handle:
            memory = handle.read().strip()
        parts.append(f"Project memory ({MEMORY_FILE}):\n{memory}")
    if extra:
        parts.append(extra)
    return "\n\n".join(parts)


def remember(workdir: str, note: str) -> str:
    """Append `- note` as a line in workdir/ODIN.md and confirm."""
    path = os.path.join(workdir, MEMORY_FILE)
    with open(path, "a", encoding="utf-8", newline="\n") as handle:
        handle.write(f"- {note}\n")
    return f"Remembered in {MEMORY_FILE}"
