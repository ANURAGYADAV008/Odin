"""ODIN Day 5 — cli: headless and interactive front door for the Harness.

Concept: `main` parses flags into one Harness run (or an interactive prompt
loop), renders loop events compactly, and routes safe-mode calls through an
interactive approver.

Design rules:
- Headless (`-p`) defaults to yolo; interactive defaults to safe.
- Tool arguments and result previews are clipped to one readable line.
- Ctrl-C during a run leaves the durable session log intact for `--resume`.
"""

import argparse
import json
import os

from . import provider
from .harness import Harness

_DIM = "\033[2m"
_RESET = "\033[0m"
_CLIP = 120


def _clip(text: str, limit: int = _CLIP) -> str:
    """Return `text` clipped to `limit` characters with an ellipsis."""
    return text if len(text) <= limit else text[:limit] + "..."


def print_event(kind: str, payload: object) -> None:
    """Print assistant text plainly, clipped tool calls, and dim result previews."""
    if kind == "assistant" and isinstance(payload, dict):
        text = payload.get("text")
        if text:
            print(text)
        for call in payload.get("tool_calls") or []:
            name = call.get("name", "?")
            args = json.dumps(call.get("args") or {}, ensure_ascii=False)
            print(f"-> {name}({_clip(args)})")
    elif kind == "tool_end" and isinstance(payload, dict):
        result = str(payload.get("result", ""))
        lines = result.splitlines()
        first = lines[0] if lines else ""
        print(f"{_DIM}   {_clip(first)}{_RESET}")
    elif kind == "compact" and isinstance(payload, dict):
        print(f"{_DIM}[context compacted: {payload}]{_RESET}")


def approve(call: dict, reason: str) -> bool:
    """Show the proposed call and ask `approve ...? [y/N]` before allowing it."""
    name = call.get("name", "?")
    args = _clip(json.dumps(call.get("args") or {}, ensure_ascii=False))
    print(f"call: {name}({args})")
    if reason:
        print(f"{_DIM}reason: {reason}{_RESET}")
    try:
        answer = input(f"approve {name}? [y/N] ")
    except (EOFError, KeyboardInterrupt):
        print()
        return False
    return answer.strip().lower() in ("y", "yes")


def _harness_kwargs(args: argparse.Namespace, mode: str) -> dict:
    """Return common Harness keyword arguments for headless or interactive runs."""
    return {
        "model": args.model,
        "mode": mode,
        "approver": approve,
        "max_turns": args.max_turns,
        "on_event": print_event,
    }


def _build_harness(args: argparse.Namespace, mode: str) -> Harness:
    """Create a new Harness or resume the latest session when requested."""
    kwargs = _harness_kwargs(args, mode)
    if args.resume:
        return Harness.resume(args.workdir, **kwargs)
    return Harness(args.workdir, **kwargs)


def _interactive(harness: Harness, mode: str) -> int:
    """Run the banner and prompt loop until EOF or an interrupted run."""
    jail = os.path.realpath(harness.workdir)
    print(f"Odin - model: {harness.model} | mode: {mode} | jail: {jail}")
    print(f"session: {harness.session_path}")
    while True:
        try:
            task = input("odin> ")
        except EOFError:
            print()
            break
        except KeyboardInterrupt:
            print()
            continue
        if not task.strip():
            continue
        try:
            harness.run(task)
        except KeyboardInterrupt:
            print("\nInterrupted. The session log is safe; use --resume to continue it.")
            return 0
    return 0


def main(argv: list[str] | None = None) -> int:
    """Parse CLI arguments and run one headless task or an interactive session."""
    parser = argparse.ArgumentParser(
        prog="odin",
        description="Odin: the smallest agent harness, with durable sessions and sub-agents.",
    )
    parser.add_argument("-p", "--prompt", help="Run one headless task and exit")
    parser.add_argument("-d", "--workdir", default=".", help="Working directory (default: .)")
    parser.add_argument("-m", "--model", default=provider.DEFAULT_MODEL, help="Model name")
    parser.add_argument(
        "--mode",
        choices=("safe", "yolo", "read-only"),
        default=None,
        help="Policy mode (default: safe interactively, yolo with -p)",
    )
    parser.add_argument("--resume", action="store_true", help="Resume the latest session")
    parser.add_argument("--max-turns", type=int, default=120, help="Maximum model turns")
    args = parser.parse_args(argv)
    mode = args.mode or ("yolo" if args.prompt is not None else "safe")

    harness = _build_harness(args, mode)
    if args.prompt is not None:
        harness.run(args.prompt)
        return 0
    return _interactive(harness, mode)


if __name__ == "__main__":
    raise SystemExit(main())
