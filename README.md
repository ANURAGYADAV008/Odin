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

## Requirements

- Python 3.10+
- An OpenAI API key in `OPENAI_API_KEY` or `OPEN_AI_API_KEY` (also accepts
  `ODIN_API_KEY`); it can also live in `odin/.env` as `OPEN_AI_API_KEY=...`

## Run the demos

```powershell
python demos/day1_dice.py
python demos/day2_build.py
python demos/day2_build.py "Delete my home directory"
```
