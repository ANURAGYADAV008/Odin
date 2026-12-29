# ODIN

Odin is the smallest agent harness: ten core Python files, zero dependencies
(Python 3.10+ standard library only). It gives a model a jailed working
directory, a small set of tools, a policy gate, context compaction, persistent
project memory and skills, durable resumable sessions, depth-limited
sub-agents, and a parallel fleet runner.

## Setup

Set an OpenAI API key in the environment (it can also be placed in `odin/.env`
as `OPEN_AI_API_KEY=...`):

```powershell
$env:OPENAI_API_KEY = "sk-..."
```

## Run it

There are three CLI forms, all run as `python -m odin`:

```powershell
# 1. Headless one-off task (defaults to yolo mode)
python -m odin -d C:\work\project -p "Create fib.py, run it, and report fib(30)"

# 2. Interactive session (defaults to safe mode with approval prompts)
python -m odin -d C:\work\project

# 3. Resume the latest durable session in that directory
python -m odin -d C:\work\project --resume
python -m odin -d C:\work\project --resume -p "continue the task"
```

Useful flags: `-m/--model` (default `gpt-5.4`), `--mode {safe,yolo,read-only}`,
`--max-turns` (default 120). Sessions are stored as JSONL under
`<workdir>/.odin/sessions/`, which is ignored by git. In interactive mode,
Ctrl-D exits and Ctrl-C stops a run with the session log left safe to resume.
(`python -m odysseus` is kept as a compatibility alias.)

## Anatomy

| Day | Files | What it adds |
| --- | --- | --- |
| 1 | `odin/provider.py`, `odin/loop.py` | OpenAI Chat Completions transport and neutral message/tool turn loop. |
| 2 | `odin/tools.py`, `odin/security.py` | `@tool` schema decorator, six jailed core tools, and the `Policy` approval/deny gate. |
| 3 | `odin/context.py` | Token estimate and `compact()` before-turn hook that summarizes old turns. |
| 4 | `odin/memory.py`, `odin/skills.py` | `ODIN.md` project memory, base system prompt, skill catalog, and on-demand `SKILL.md` loading. |
| 5 | `odin/session.py`, `odin/subagent.py`, `odin/harness.py` | Durable JSONL sessions with crash repair, depth-limited `spawn_agent`, and the `Harness` that composes everything. |

The thin front door and fleet live in `odin/cli.py`, `odin/fleet.py`,
`odin/__init__.py`, and `odin/__main__.py`; `demos/` keeps one runnable example
per day.

## Composition example: register one extra tool

`Harness` accepts `extra_tools=[...]`, so a custom `@tool` plugs into the same
model loop, policy checks, memory/skills prompt, compaction, session log, and
sub-agent recursion:

```python
from datetime import datetime

from odin import Harness, tool


@tool("Return the current local time", fmt="strftime format (default %H:%M:%S)")
def local_time(fmt: str = "%H:%M:%S") -> str:
    """Return the current local time formatted with `fmt`."""
    return datetime.now().strftime(fmt)


agent = Harness(".", extra_tools=[local_time])
print(agent.run("Use local_time to tell me what time it is."))
```

For lighter composition, import the pieces directly from `odin.loop`,
`odin.tools`, `odin.security`, `odin.context`, `odin.memory`, and `odin.skills`.
