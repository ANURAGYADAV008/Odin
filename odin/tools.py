"""ODIN Day 2 — tools: safe filesystem, shell, and search tools for the loop.

Concept: a Tool pairs a schema with a Python callable; `core_tools` closes six
standard tools over one working directory.

Design rules:
- Every tool path goes through one realpath containment check before any I/O.
- Schemas come from signatures; every parameter is a string on purpose.
- The edit snippet must match exactly once, so mistakes are reported, not guessed.
- Outputs are bounded: long files, shell output, listings, and grep hits truncate.
"""

import fnmatch
import inspect
import os
import re
import subprocess
from dataclasses import dataclass
from typing import Callable

_IGNORE_DIRS = {".git", "node_modules", "__pycache__", ".venv"}
_MAX_READ_LINES = 4000
_MAX_OUTPUT = 12000


@dataclass
class Tool:
    """A named callable with the Gemini function schema and its run function."""
    name: str
    spec: dict
    run: Callable


def tool(description: str, **params: str) -> Callable[[Callable], Tool]:
    """Turn a plain function into a Tool with a string-typed schema.

    Parameter descriptions come from `params`; parameters with defaults are
    optional, the rest are required.
    """
    def decorate(fn: Callable) -> Tool:
        properties: dict = {}
        required: list[str] = []
        for name, param in inspect.signature(fn).parameters.items():
            if param.kind in (param.VAR_POSITIONAL, param.VAR_KEYWORD):
                continue
            properties[name] = {"type": "string", "description": params.get(name, "")}
            if param.default is inspect.Parameter.empty:
                required.append(name)
        schema = {
            "name": fn.__name__,
            "description": description,
            "parameters": {"type": "object", "properties": properties, "required": required},
        }
        return Tool(name=fn.__name__, spec={"schema": schema}, run=fn)
    return decorate


def _walk(root: str) -> list[tuple[str, str, str]]:
    """Return sorted (full, relative, basename) file triples, skipping ignored dirs."""
    found: list[tuple[str, str, str]] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [name for name in dirnames if name not in _IGNORE_DIRS]
        for filename in filenames:
            full = os.path.join(dirpath, filename)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            found.append((full, rel, filename))
    return sorted(found, key=lambda item: item[1])


def _matches(rel: str, name: str, pattern: str) -> bool:
    """Match a pattern against relative path, basename, or optional **/ prefix."""
    if fnmatch.fnmatch(rel, pattern) or fnmatch.fnmatch(name, pattern):
        return True
    return pattern.startswith("**/") and fnmatch.fnmatch(rel, pattern[3:])


def core_tools(workdir: str) -> list[Tool]:
    """Build the six core tools, all confined to the real path of `workdir`."""
    root = os.path.realpath(workdir)
    def resolve(path: str) -> str:
        """Resolve `path` under root; reject escapes after symlinks are followed."""
        full = os.path.realpath(os.path.join(root, path))
        try:
            inside = os.path.commonpath([root, full])
        except ValueError:  # different drive on Windows
            inside = ""
        # Compare normalized paths so sibling prefixes like /root2 cannot pass.
        if os.path.normcase(inside) != os.path.normcase(root):
            raise PermissionError(f"{path!r} escapes the working directory")
        return full
    @tool("Read a text file with lines numbered as N<TAB>line", path="File path inside the working directory")
    def read_file(path: str) -> str:
        """Return up to 4000 numbered lines of a file, noting the total if cut."""
        with open(resolve(path), encoding="utf-8", errors="replace") as handle:
            lines = handle.read().splitlines()
        numbered = [f"{number}\t{line}" for number, line in enumerate(lines[:_MAX_READ_LINES], 1)]
        if len(lines) > _MAX_READ_LINES:
            numbered.append(f"... (truncated at {_MAX_READ_LINES} of {len(lines)} lines)")
        return "\n".join(numbered)
    @tool("Write text to a file, creating parent directories", path="File path", content="Text to write")
    def write_file(path: str, content: str) -> str:
        """Write `content` to `path` and report the character count."""
        full = resolve(path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as handle:
            handle.write(content)
        return f"Wrote {len(content)} chars to {path}"
    @tool("Replace a snippet that appears exactly once", path="File path", old="Exact text to replace", new="Replacement text")
    def edit_file(path: str, old: str, new: str) -> str:
        """Replace the unique occurrence of `old` with `new` in `path`."""
        full = resolve(path)
        with open(full, encoding="utf-8") as handle:
            text = handle.read()
        count = text.count(old)
        # Uniqueness rule: never guess which match the caller meant.
        if count == 0:
            return "ERROR: snippet not found — read the file and copy it exactly"
        if count > 1:
            return f"ERROR: snippet appears {count} times — include more context to make it unique"
        with open(full, "w", encoding="utf-8") as handle:
            handle.write(text.replace(old, new, 1))
        return f"Edited {path}"
    @tool("Run a shell command in the working directory", command="Shell command", timeout="Seconds before timeout (default 120)")
    def bash(command: str, timeout: str = "120") -> str:
        """Run `command` in the shell, combining stdout and stderr; bound output."""
        try:
            proc = subprocess.run(
                command, shell=True, cwd=root, capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=float(timeout),
            )
        except subprocess.TimeoutExpired:
            return f"ERROR: timed out after {timeout}s"
        output = (proc.stdout or "") + (proc.stderr or "")
        if not output:
            return f"(exit {proc.returncode}, no output)"
        if len(output) > _MAX_OUTPUT:
            omitted = len(output) - _MAX_OUTPUT
            output = f"{output[:6000]}\n... [truncated {omitted} chars] ...\n{output[-6000:]}"
        return output
    @tool("List files matching a pattern", pattern="fnmatch pattern (default **/*)")
    def list_files(pattern: str = "**/*") -> str:
        """List matching files sorted, capped at 500 entries with an overflow line."""
        matches = [rel for _, rel, name in _walk(root) if _matches(rel, name, pattern)]
        extra = len(matches) - 500
        lines = matches[:500]
        if extra > 0:
            lines.append(f"and {extra} more")
        return "\n".join(lines)
    @tool("Search files with a Python regex", regex="Regular expression", pattern="fnmatch file pattern (default *)")
    def grep(regex: str, pattern: str = "*") -> str:
        """Return up to 200 matching lines as path:lineno:text, clipped to 200 chars."""
        rx = re.compile(regex)
        hits: list[str] = []
        for full, rel, name in _walk(root):
            if not _matches(rel, name, pattern):
                continue
            with open(full, encoding="utf-8", errors="replace") as handle:
                for lineno, line in enumerate(handle, 1):
                    if rx.search(line):
                        hits.append(f"{rel}:{lineno}: {line.rstrip()[:200]}")
                        if len(hits) >= 200:
                            return "\n".join(hits)
        return "\n".join(hits)

    return [read_file, write_file, edit_file, bash, list_files, grep]
