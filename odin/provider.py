"""ODIN Day 1 — provider: Gemini HTTP transport and wire-format translation.

Concept: one standard-library seam owns Gemini HTTP and JSON so the loop stays
provider-neutral. Design rules:
- Neutral messages in, neutral reply out; no Gemini JSON escapes the seam.
- Gemini 3 thought signatures are stored on tool calls and echoed on replay.
- Retry transient failures with backoff; fail fast with status and body excerpt.
"""

import json
import os
import time
import urllib.error
import urllib.request

API_ROOT = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_MODEL = "gemini-3.1-pro-preview"
_RETRYABLE = frozenset({429, 500, 502, 503})


def api_key() -> str:
    """Return ODYSSEUS_API_KEY or GEMINI_API_KEY; raise RuntimeError if unset."""
    for name in ("ODYSSEUS_API_KEY", "GEMINI_API_KEY"):
        key = os.environ.get(name, "").strip()
        if key:
            return key
    raise RuntimeError(
        "No API key set: export ODYSSEUS_API_KEY or GEMINI_API_KEY to a Gemini API key."
    )


def _to_wire(messages: list[dict]) -> list[dict]:
    """Translate neutral session messages into Gemini `contents` entries."""
    contents: list[dict] = []
    for message in messages:
        role = message.get("role")
        if role == "user":
            contents.append({"role": "user", "parts": [{"text": message["text"]}]})
        elif role == "assistant":
            parts = [{"text": message["text"]}] if message.get("text") else []
            for call in message.get("tool_calls") or []:
                part = {"functionCall": {"name": call["name"], "args": call.get("args") or {}}}
                # Gemini 3 requires the stored signature echoed on each replayed call.
                if call.get("signature"):
                    part["thoughtSignature"] = call["signature"]
                parts.append(part)
            contents.append({"role": "model", "parts": parts})
        elif role == "tool":
            part = {"functionResponse": {"name": message["name"], "response": {"result": message["text"]}}}
            contents.append({"role": "user", "parts": [part]})
        else:
            raise ValueError(f"unknown message role: {role!r}")
    return contents


def complete(model: str, system: str, messages: list[dict], tools: list[dict] | None = None) -> dict:
    """Call Gemini once and return {"text", "tool_calls", "usage"}.

    `tools` holds {"schema": ...} specs, unwrapped into functionDeclarations.
    """
    body: dict = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": _to_wire(messages),
        "generationConfig": {"temperature": 0.4, "maxOutputTokens": 65536},
    }
    if tools:
        body["tools"] = [{"functionDeclarations": [t["schema"] for t in tools]}]
    data = _post(f"{API_ROOT}/{model}:generateContent", body)

    parts = ((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
    text: list[str] = []
    calls: list[dict] = []
    for part in parts:
        if part.get("thought"):  # skip thought summaries, not answer text
            continue
        if "text" in part:
            text.append(part["text"])
        if fc := part.get("functionCall"):
            calls.append({"name": fc.get("name", ""), "args": fc.get("args") or {},
                          "signature": part.get("thoughtSignature")})
    usage = data.get("usageMetadata") or {}
    return {
        "text": "".join(text),
        "tool_calls": calls,
        "usage": {"input": int(usage.get("promptTokenCount") or 0),
                  "output": int(usage.get("candidatesTokenCount") or 0)},
    }


def _post(url: str, body: dict, retries: int = 5) -> dict:
    """POST JSON to `url`, retrying transient HTTP and network failures."""
    payload = json.dumps(body).encode("utf-8")
    headers = {"Content-Type": "application/json", "x-goog-api-key": api_key()}
    for attempt in range(retries + 1):
        request = urllib.request.Request(url, data=payload, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=600) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:400]
            if exc.code not in _RETRYABLE or attempt == retries:
                raise RuntimeError(f"Gemini API HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            if attempt == retries:
                raise RuntimeError(f"Gemini API request failed: {exc}") from exc
        time.sleep(2**attempt * 2)
    raise RuntimeError("Gemini API request failed after retries")
