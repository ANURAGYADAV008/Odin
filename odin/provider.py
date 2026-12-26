"""ODIN Day 1 — provider: OpenAI HTTP transport and wire-format translation.

Concept: one standard-library seam owns OpenAI Chat Completions HTTP and JSON
so the loop stays provider-neutral.

Design rules:
- Neutral messages in, neutral reply out; no OpenAI JSON escapes the seam.
- Tool call ids are kept in the neutral signature slot and echoed on replay.
- API keys come from OPENAI_API_KEY / OPEN_AI_API_KEY / ODIN_API_KEY or odin/.env.
- Retry transient failures with backoff; fail fast with status and body excerpt.
"""

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

API_ROOT = "https://api.openai.com/v1"
DEFAULT_MODEL = "gpt-5.4"
_RETRYABLE = frozenset({429, 500, 502, 503})
_KEY_NAMES = ("OPENAI_API_KEY", "OPEN_AI_API_KEY", "ODIN_API_KEY")
_DOTENV_PATH = Path(__file__).with_name(".env")


def _dotenv() -> dict[str, str]:
    """Read simple KEY=VALUE pairs from odin/.env; ignore comments and blanks."""
    try:
        lines = _DOTENV_PATH.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return {}
    values: dict[str, str] = {}
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        key, sep, value = line.partition("=")
        if not sep:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key.strip()] = value
    return values


def api_key() -> str:
    """Return an OpenAI key from env or odin/.env; raise RuntimeError if unset."""
    dotenv = None
    for name in _KEY_NAMES:
        key = os.environ.get(name, "").strip()
        if not key:
            if dotenv is None:
                dotenv = _dotenv()
            key = dotenv.get(name, "").strip()
        if key:
            return key
    raise RuntimeError(
        "No API key set: export OPENAI_API_KEY or OPEN_AI_API_KEY, or add it to odin/.env."
    )


def _to_wire(messages: list[dict]) -> list[dict]:
    """Translate neutral session messages into OpenAI chat `messages`."""
    wire: list[dict] = []
    pending: list[str] = []
    call_seq = 0
    for message in messages:
        role = message.get("role")
        if role == "user":
            wire.append({"role": "user", "content": message["text"]})
        elif role == "assistant":
            calls = message.get("tool_calls") or []
            out: dict = {"role": "assistant", "content": message.get("text") or ""}
            pending = []
            if calls:
                out["content"] = message.get("text") or None
                wire_calls: list[dict] = []
                for call in calls:
                    call_seq += 1
                    call_id = call.get("signature") or f"call_{call_seq}"
                    pending.append(call_id)
                    wire_calls.append({
                        "id": call_id,
                        "type": "function",
                        "function": {
                            "name": call["name"],
                            "arguments": json.dumps(call.get("args") or {}),
                        },
                    })
                out["tool_calls"] = wire_calls
            wire.append(out)
        elif role == "tool":
            # The loop appends tool results in call order; reuse the queued id.
            call_id = pending.pop(0) if pending else f"call_{message.get('name', 'tool')}"
            wire.append({
                "role": "tool",
                "tool_call_id": call_id,
                "content": message["text"],
            })
        else:
            raise ValueError(f"unknown message role: {role!r}")
    return wire


def complete(model: str, system: str, messages: list[dict], tools: list[dict] | None = None) -> dict:
    """Call OpenAI once and return {"text", "tool_calls", "usage"}.

    `tools` holds {"schema": ...} specs, wrapped as OpenAI function tools.
    """
    wire = _to_wire(messages)
    if system:
        wire.insert(0, {"role": "system", "content": system})
    body: dict = {
        "model": model,
        "messages": wire,
        "temperature": 0.4,
        "max_completion_tokens": 65536,
    }
    if tools:
        body["tools"] = [
            {"type": "function", "function": tool["schema"]} for tool in tools
        ]
    data = _post(f"{API_ROOT}/chat/completions", body)

    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError(f"OpenAI API returned no choices: {str(data)[:400]}")
    message = choices[0].get("message") or {}
    text = message.get("content") or message.get("refusal") or ""
    calls: list[dict] = []
    for call in message.get("tool_calls") or []:
        function = call.get("function") or {}
        arguments = function.get("arguments") or "{}"
        # Arguments arrive as a JSON string; malformed arguments fall back to {}.
        try:
            args = json.loads(arguments) if isinstance(arguments, str) else arguments
        except json.JSONDecodeError:
            args = {}
        calls.append({
            "name": function.get("name", ""),
            "args": args if isinstance(args, dict) else {},
            "signature": call.get("id"),
        })
    usage = data.get("usage") or {}
    return {
        "text": text,
        "tool_calls": calls,
        "usage": {
            "input": int(usage.get("prompt_tokens") or 0),
            "output": int(usage.get("completion_tokens") or 0),
        },
    }


def _post(url: str, body: dict, retries: int = 5) -> dict:
    """POST JSON to `url`, retrying transient HTTP and network failures."""
    payload = json.dumps(body).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key()}",
    }
    for attempt in range(retries + 1):
        request = urllib.request.Request(url, data=payload, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=600) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:400]
            if exc.code not in _RETRYABLE or attempt == retries:
                raise RuntimeError(f"OpenAI API HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            if attempt == retries:
                raise RuntimeError(f"OpenAI API request failed: {exc}") from exc
        time.sleep(2**attempt * 2)
    raise RuntimeError("OpenAI API request failed after retries")
