# ODIN

ODIN is a minimal agent harness built day by day with only the Python standard
library. The harness package lives in `odin/` and runnable examples live in
`demos/`.

## Day 1

- `odin/provider.py` — OpenAI HTTP provider and neutral message wire format.
- `odin/loop.py` — turn engine with tool execution, events, and safety hooks.
- `demos/day1_dice.py` — hand-written `roll_dice` tool driven by the loop.

## Day 2

- `odin/tools.py` — `@tool` schema decorator and six confined core tools:
  `read_file`, `write_file`, `edit_file`, `bash`, `list_files`, `grep`.
- `odin/security.py` — `Policy` for `read-only`, `safe`, and `yolo` modes with
  deny-listed bash patterns checked before any tool runs.
- `demos/day2_build.py` — core tools plus `Policy("yolo")` wired into the loop over
  a fresh scratch directory.

## Day 3

- `odin/context.py` — token estimate and `compact` before_turn hook that keeps
  recent turns and summarizes older ones through the provider.
- `demos/day3_compact.py` — low-budget ordered task with compaction passed
  directly to `run_loop` as its before_turn hook.

## Day 4

- `odin/memory.py` — `build_system_prompt` injects the Odin base prompt, platform
  and real working directory, `ODIN.md` project memory, and optional sections;
  `remember` appends `- note` lines to `ODIN.md`.
- `odin/skills.py` — `catalog` and `catalog_prompt` discover
  `skills/<name>/SKILL.md` files and their front matter descriptions; `read_skill`
  loads a named skill or returns an error listing what is available.
- `demos/day4_memory_skills.py` — `remember` and `use_skill` tools plus the
  memory/skills system prompt wired into the loop; compaction budgets the whole
  context (system prompt, tool schemas, and conversation) with `before_turn`.

## Day 5

- `odin/session.py` — durable JSONL transcripts in `.odin/sessions/` named
  `<unix-timestamp>-<slug>.jsonl`, torn-tail-safe `load`, crash repair for
  unanswered tool calls, and `latest`.
- `odin/subagent.py` — depth-limited `spawn_agent` tool delegating a
  self-contained task to a fresh child harness with clean context.
- `odin/harness.py` — `Harness` composes memory, skills, core/memory/skill/
  sub-agent tools, policy, whole-context compaction, and durable session
  persistence with resume.
- `demos/day5_harness.py` — one `Harness` run over a scratch directory with
  events and the reloaded JSONL transcript printed.

## Requirements

- Python 3.10+
- An OpenAI API key in `OPENAI_API_KEY` or `OPEN_AI_API_KEY` (also accepts
  `ODIN_API_KEY`); it can also live in `odin/.env` as `OPEN_AI_API_KEY=...`

## Run the demos

```powershell
python demos/day1_dice.py
python demos/day2_build.py
python demos/day2_build.py "Delete my home directory"
python demos/day3_compact.py
python demos/day4_memory_skills.py
python demos/day5_harness.py
```
