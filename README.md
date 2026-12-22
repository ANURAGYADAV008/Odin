# ODIN

ODIN is a minimal agent harness built day by day with only the Python standard
library. The harness package lives in `odin/` and runnable examples live in
`demos/`.

## Day 1

- `odin/provider.py` — Gemini HTTP provider and neutral message wire format.
- `odin/loop.py` — turn engine with tool execution, events, and safety hooks.
- `demos/day1_dice.py` — hand-written `roll_dice` tool driven by the loop.

## Requirements

- Python 3.10+
- A Gemini API key in `ODYSSEUS_API_KEY` (falls back to `GEMINI_API_KEY`)

## Run the demo

```powershell
python demos/day1_dice.py
```
