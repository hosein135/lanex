"""LanEx MCP profile used by the guided flow.

The in-app session speaks the 2025-11-25 Model Context Protocol surface LanEx
treats as version 2: tools, resources (file upload), and skills. The selected
provider (Cursor, OpenAI, Anthropic, Ollama, or a remote MCP endpoint) is the
model behind that session. API keys stay in ~/.lanex/secrets.json.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List

PROTOCOL = "2025-11-25"
VERSION_LABEL = "v2"

PROVIDERS = (
    {
        "id": "cursor",
        "label": "Cursor (Grok)",
        "kind": "openai",
        "base": "https://api.x.ai/v1",
        "models": ["grok-4.7"],
        "efforts": [
            {"id": "xhigh", "label": "Extra high"},
            {"id": "high", "label": "High"},
            {"id": "medium", "label": "Medium"},
            {"id": "low", "label": "Low"},
        ],
        "speeds": [
            {"id": "fast", "label": "Fast"},
            {"id": "standard", "label": "Standard"},
        ],
        "context_max": 500000,
        "note": "Grok 4.7. Extra high is the deepest effort. Fast is the quicker serving tier (Cursor and Grok Build). Context is 500k. Tools, file upload, and skills stay on.",
    },
    {"id": "openai", "label": "OpenAI", "kind": "openai", "base": "https://api.openai.com/v1", "models": ["gpt-4.1", "gpt-4.1-mini"]},
    {"id": "anthropic", "label": "Anthropic", "kind": "anthropic", "base": "https://api.anthropic.com", "models": ["claude-sonnet-4-5", "claude-3-5-haiku-latest"]},
    {"id": "openrouter", "label": "OpenRouter", "kind": "openai", "base": "https://openrouter.ai/api/v1", "models": ["x-ai/grok-4-fast", "openai/gpt-4.1-mini"]},
    {"id": "ollama", "label": "Ollama (local)", "kind": "openai", "base": "http://127.0.0.1:11434/v1", "models": ["qwen2.5-coder"], "key_optional": True},
    {"id": "mcp", "label": "Custom MCP HTTP endpoint", "kind": "mcp", "base": "", "models": ["server-default"]},
)

_SKILL_DIR = Path(__file__).resolve().parents[2] / "data" / "mcp-skills"


def list_skills() -> List[Dict[str, str]]:
    found = []
    if not _SKILL_DIR.is_dir():
        return found
    for path in sorted(_SKILL_DIR.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        found.append({"id": path.stem, "title": text.splitlines()[0].lstrip("# ").strip() if text else path.stem, "body": text})
    return found


def capabilities() -> List[str]:
    return ["tools", "resources", "skills", "file_upload"]


def secrets_path() -> Path:
    return Path.home() / ".lanex" / "secrets.json"


def _read_secrets() -> Dict[str, Any]:
    path = secrets_path()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_key(provider: str, api_key: str, base: str = "") -> None:
    data = _read_secrets()
    data[provider] = {"api_key": api_key, "base": base}
    path = secrets_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def has_key(provider: str) -> bool:
    item = _read_secrets().get(provider) or {}
    return bool(item.get("api_key"))


def provider_by_id(provider: str) -> Dict[str, Any]:
    for item in PROVIDERS:
        if item["id"] == provider:
            return dict(item)
    raise ValueError(f"Unknown provider {provider}.")


def _api_root(base: str) -> str:
    """Normalize a console URL to the xAI / OpenAI-compatible ``.../v1`` root."""
    root = (base or "").strip().rstrip("/")
    for suffix in ("/chat/completions", "/responses", "/models"):
        if root.endswith(suffix):
            root = root[: -len(suffix)].rstrip("/")
    if not root:
        return ""
    if not root.endswith("/v1"):
        root += "/v1"
    return root


def _request_json(url: str, key: str, payload: Dict[str, Any] | None = None, timeout: float = 30) -> Any:
    headers = {"Accept": "application/json", "User-Agent": "LanEx"}
    data = None
    method = "GET"
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode()
        method = "POST"
    if key:
        headers["Authorization"] = f"Bearer {key}"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as ex:
        detail = ex.read().decode(errors="replace")[:500]
        if ex.code in (401, 403):
            raise ValueError(
                "The Grok console rejected this API key. "
                "Create a key at https://console.x.ai and paste that key here. "
                f"({ex.code})"
            ) from ex
        raise ValueError(f"The model API returned {ex.code}: {detail}") from ex
    except urllib.error.URLError as ex:
        raise ValueError(f"Could not reach {url}: {ex.reason}") from ex


def probe_models(base: str, api_key: str) -> List[str]:
    """Confirm the key with the console's model list. Returns model ids."""
    root = _api_root(base)
    if not root:
        raise ValueError("This provider has no API base URL.")
    if not api_key:
        raise ValueError("Enter the API key from the Grok console.")
    body = _request_json(root + "/models", api_key, timeout=20)
    rows = body.get("data") if isinstance(body, dict) else None
    if not isinstance(rows, list):
        raise ValueError("The Grok console answered, but not with a model list.")
    return [str(row.get("id")) for row in rows if isinstance(row, dict) and row.get("id")]


def connect(provider: str, api_key: str, base: str = "") -> Dict[str, Any]:
    spec = provider_by_id(provider)
    if api_key:
        save_key(provider, api_key, base)
    elif not spec.get("key_optional") and not has_key(provider):
        raise ValueError("Enter an API key for this provider.")
    stored = _read_secrets().get(provider) or {}
    key = stored.get("api_key") or api_key
    typed = (base or "").strip()
    remembered = (stored.get("base") or "").strip()
    # A blank box must not reuse an old OpenAI URL saved when Cursor listed GPT.
    if provider == "cursor" and not typed and "x.ai" not in remembered:
        remembered = ""
    raw = typed or remembered or spec.get("base") or ""
    endpoint = raw.rstrip("/") if spec["kind"] in {"mcp", "anthropic"} else _api_root(raw)
    remote = None
    live_models: List[str] = []
    if spec["kind"] == "mcp":
        if not endpoint:
            raise ValueError("A custom MCP provider needs its HTTP endpoint.")
        remote = _mcp_initialize(endpoint, key)
        caps = remote.get("capabilities") or {}
        missing = [name for name in ("tools", "resources") if name not in caps]
        skills = caps.get("skills") or caps.get("experimental", {}).get("skills")
        if missing or not skills:
            raise ValueError(
                "That MCP server does not advertise version-2 tools, resources, and skills "
                f"(missing: {', '.join(missing + ([] if skills else ['skills']))})."
            )
    elif spec["kind"] == "openai" and provider == "cursor":
        live_models = probe_models(endpoint, key)
        wanted = list(spec.get("models") or [])
        if wanted and not any(any(want in name for want in wanted) for name in live_models):
            shown = ", ".join(live_models[:8]) or "none"
            raise ValueError(
                "The key reached the Grok console, but grok-4.7 is not on this account. "
                f"Models returned: {shown}."
            )
    return {
        "connected": True,
        "protocol": PROTOCOL,
        "version_label": VERSION_LABEL,
        "capabilities": capabilities(),
        "skills": [s["id"] for s in list_skills()],
        "has_key": bool(key or spec.get("key_optional")),
        "provider": provider,
        "base": endpoint,
        "models": list(spec.get("models") or []) or live_models,
        "remote": remote,
    }


def _mcp_initialize(endpoint: str, api_key: str) -> Dict[str, Any]:
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": PROTOCOL,
            "capabilities": {"tools": {}, "resources": {}, "skills": {}},
            "clientInfo": {"name": "lanex", "version": "1.0.0"},
        },
    }
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    req = urllib.request.Request(endpoint, data=json.dumps(payload).encode(), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = json.loads(resp.read().decode())
    except urllib.error.URLError as ex:
        raise ValueError(f"MCP endpoint did not answer: {ex}") from ex
    result = body.get("result") if isinstance(body, dict) else None
    if not isinstance(result, dict):
        raise ValueError("MCP initialize did not return a result object.")
    return result


def complete(provider: str, model: str, system: str, user: str, temperature: float, effort: str = "", fast: bool = False) -> str:
    spec = provider_by_id(provider)
    stored = _read_secrets().get(provider) or {}
    key = stored.get("api_key") or ""
    remembered = (stored.get("base") or "").strip()
    if provider == "cursor" and "x.ai" not in remembered:
        remembered = ""
    raw = remembered or spec.get("base") or ""
    base = raw.rstrip("/") if spec["kind"] in {"mcp", "anthropic"} else _api_root(raw)
    if spec["kind"] == "anthropic":
        return _anthropic(base, key, model, system, user, temperature)
    if spec["kind"] == "mcp":
        return _mcp_sample(base, key, model, system, user)
    model = model or (spec.get("models") or [""])[0]
    if str(model).startswith("grok-"):
        return _grok(base, key, model, system, user, effort, fast)
    return _openai(base, key, model, system, user, temperature, effort=effort, fast=fast)


def _grok_text(body: Dict[str, Any]) -> str:
    if isinstance(body.get("output_text"), str) and body["output_text"].strip():
        return body["output_text"]
    chunks: List[str] = []
    for item in body.get("output") or []:
        if not isinstance(item, dict):
            continue
        content = item.get("content")
        if isinstance(content, str):
            chunks.append(content)
        elif isinstance(content, list):
            for part in content:
                if isinstance(part, dict) and part.get("text"):
                    chunks.append(str(part["text"]))
                elif isinstance(part, str):
                    chunks.append(part)
    if chunks:
        return "\n".join(chunks)
    try:
        return body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return ""


def _grok(base: str, key: str, model: str, system: str, user: str, effort: str, fast: bool) -> str:
    """Grok 4.7 on the console Responses API, then Chat Completions."""
    if not key:
        raise ValueError("Enter the API key from the Grok console (console.x.ai).")
    effort = effort or "high"
    responses = {
        "model": model,
        "reasoning": {"effort": effort},
        "input": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    if fast:
        responses["speed"] = "fast"
    try:
        body = _request_json(base + "/responses", key, responses, timeout=180)
        text = _grok_text(body if isinstance(body, dict) else {})
        if text.strip():
            return text
    except ValueError as ex:
        if "rejected this API key" in str(ex):
            raise
    chat = {
        "model": model,
        "reasoning_effort": effort,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
    }
    body = _request_json(base + "/chat/completions", key, chat, timeout=180)
    text = _grok_text(body if isinstance(body, dict) else {})
    if not text.strip():
        raise ValueError("The Grok console answered, but the reply had no text.")
    return text


def _post_openai(base: str, key: str, payload: Dict[str, Any]) -> str:
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    req = urllib.request.Request(base + "/chat/completions", data=json.dumps(payload).encode(), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            body = json.loads(resp.read().decode())
    except urllib.error.HTTPError as ex:
        detail = ex.read().decode(errors="replace")[:500]
        raise ValueError(f"The model API returned {ex.code}: {detail}") from ex
    except urllib.error.URLError as ex:
        raise ValueError(f"The model API did not answer: {ex}") from ex
    try:
        return body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as ex:
        raise ValueError("The model API reply had no message text.") from ex


def _openai(base: str, key: str, model: str, system: str, user: str, temperature: float, effort: str = "", fast: bool = False) -> str:
    if not base:
        raise ValueError("This provider has no API base URL.")
    payload: Dict[str, Any] = {
        "model": model,
        "temperature": temperature,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
    }
    if effort:
        payload["reasoning_effort"] = effort
    if fast:
        payload["speed"] = "fast"
    try:
        return _post_openai(base, key, payload)
    except ValueError as ex:
        # The public xAI API takes reasoning_effort. Fast is a Cursor / Grok Build
        # tier; if this endpoint rejects that field, keep the effort and retry.
        if fast and payload.get("speed") == "fast" and "returned 400" in str(ex):
            payload.pop("speed", None)
            return _post_openai(base, key, payload)
        raise


def _anthropic(base: str, key: str, model: str, system: str, user: str, temperature: float) -> str:
    if not key:
        raise ValueError("Anthropic needs an API key.")
    payload = {
        "model": model or "claude-sonnet-4-5",
        "max_tokens": 4096,
        "temperature": temperature,
        "system": system,
        "messages": [{"role": "user", "content": user}],
    }
    headers = {
        "Content-Type": "application/json",
        "x-api-key": key,
        "anthropic-version": "2023-06-01",
    }
    req = urllib.request.Request(base + "/v1/messages", data=json.dumps(payload).encode(), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            body = json.loads(resp.read().decode())
    except urllib.error.HTTPError as ex:
        detail = ex.read().decode(errors="replace")[:500]
        raise ValueError(f"Anthropic returned {ex.code}: {detail}") from ex
    text = []
    for block in body.get("content") or []:
        if isinstance(block, dict) and block.get("type") == "text":
            text.append(block.get("text") or "")
    if not text:
        raise ValueError("Anthropic returned no text.")
    return "\n".join(text)


def _mcp_sample(base: str, key: str, model: str, system: str, user: str) -> str:
    payload = {
        "jsonrpc": "2.0",
        "id": 2,
        "method": "sampling/createMessage",
        "params": {
            "model": model,
            "systemPrompt": system,
            "messages": [{"role": "user", "content": {"type": "text", "text": user}}],
        },
    }
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    req = urllib.request.Request(base, data=json.dumps(payload).encode(), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            body = json.loads(resp.read().decode())
    except urllib.error.URLError as ex:
        raise ValueError(f"MCP sampling failed: {ex}") from ex
    result = (body or {}).get("result") or {}
    content = result.get("content")
    if isinstance(content, dict):
        return content.get("text") or ""
    if isinstance(content, str):
        return content
    raise ValueError("MCP sampling returned no text.")
