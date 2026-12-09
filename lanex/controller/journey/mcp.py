"""LanEx MCP profile used by the guided flow.

The in-app session speaks the 2025-11-25 Model Context Protocol surface LanEx
treats as version 2: tools, resources (file upload), and skills. The selected
provider (Cursor, Gemini, OpenAI, Anthropic, Ollama, or a remote MCP endpoint) is the
model behind that session. API keys stay in ~/.lanex/secrets.json.
"""

from __future__ import annotations

import base64
import json
import os
import re
import time
import urllib.error
import urllib.parse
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
        "base": "https://api.cursor.com",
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
        "note": "Paste a Cursor API key (it starts with crsr_). LanEx calls api.cursor.com. Extra high and Fast are sent as that model's parameters. A console.x.ai key still uses the xAI API.",
    },
    {
        "id": "gemini",
        "label": "Gemini",
        "kind": "gemini",
        "base": "https://generativelanguage.googleapis.com/v1beta",
        "models": ["gemini-3.1-pro-preview", "gemini-3.6-flash", "gemini-3-flash-preview", "gemini-2.5-flash"],
        "efforts": [
            {"id": "high", "label": "High"},
            {"id": "medium", "label": "Medium"},
            {"id": "low", "label": "Low"},
        ],
        "context_max": 1048576,
        "note": "Paste a Gemini API key from Google AI Studio. A key that starts with AQ. is an auth key: LanEx sends it to the Gemini OpenAI-compatible endpoint. Leave the base URL blank. High, medium, and low set how hard the model thinks.",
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


def _is_cursor_key(api_key: str) -> bool:
    return (api_key or "").strip().startswith("crsr_")


def _redact_key(text: str) -> str:
    return re.sub(r"crsr_[A-Za-z0-9]+", "crsr_…", text or "")


class CursorError(ValueError):
    """Cursor answered, and the call did not succeed. ``status`` is the HTTP code."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def _cursor_failure(status: int, detail: str) -> CursorError:
    """403 means the key was accepted and the call was refused. Say why."""
    message, code = _cursor_error_parts(detail)
    if status == 401:
        return CursorError(status, "Cursor does not recognize this API key. Create a new one under Dashboard → API Keys.")
    if status == 403:
        why = message or "this account cannot call the Cloud Agents API"
        if code == "plan_required" or "free plan" in why.lower():
            return CursorError(status, "Cursor accepted this key, but the account needs a plan that includes Cloud Agents. " + why)
        if code in {"feature_unavailable", "permission_required"} or "permission" in why.lower() or "enterprise" in why.lower():
            return CursorError(
                status,
                "Cursor accepted this key, but the key is not allowed to call the Cloud Agents API. "
                "Create a user key under Dashboard → API Keys with Cloud Agents access. " + why,
            )
        return CursorError(status, f"Cursor accepted this key and refused the call ({code or status}): {why}")
    return CursorError(status, f"Cursor returned {status}: {message or detail or 'no details'}")


def _cursor_error_parts(detail: str) -> tuple:
    text = (detail or "").strip()
    try:
        body = json.loads(text) if text else {}
    except json.JSONDecodeError:
        return text[:300], ""
    if not isinstance(body, dict):
        return text[:300], ""
    err = body.get("error")
    if isinstance(err, dict):
        return str(err.get("message") or ""), str(err.get("code") or "")
    if isinstance(err, str) and body.get("message"):
        return str(body.get("message") or ""), err
    if body.get("message"):
        return str(body.get("message") or ""), str(body.get("code") or "")
    if isinstance(err, str):
        return err, ""
    return text[:300], ""


def _cursor_request(method: str, path: str, api_key: str, payload: Dict[str, Any] | None = None, timeout: float = 60) -> Any:
    """Call api.cursor.com. Bearer is the Cloud Agents form. Basic ``key:`` is the fallback."""
    url = "https://api.cursor.com" + path
    data = None if payload is None else json.dumps(payload).encode()
    last_error: CursorError | None = None
    for scheme in ("bearer", "basic"):
        headers = {"Accept": "application/json", "User-Agent": "LanEx"}
        if scheme == "basic":
            token = base64.b64encode(f"{api_key.strip()}:".encode()).decode()
            headers["Authorization"] = f"Basic {token}"
        else:
            headers["Authorization"] = f"Bearer {api_key.strip()}"
        if data is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as ex:
            detail = _redact_key(ex.read().decode(errors="replace")[:500])
            # 401 can be the other auth scheme. 403 means this key was accepted.
            if ex.code == 401 and scheme == "bearer":
                last_error = _cursor_failure(ex.code, detail)
                continue
            raise _cursor_failure(ex.code, detail) from ex
        except urllib.error.URLError as ex:
            raise CursorError(0, f"Could not reach {url}: {ex.reason}") from ex
    raise last_error or CursorError(401, "Cursor does not recognize this API key.")


def _cursor_models(api_key: str) -> List[Dict[str, Any]]:
    body = _cursor_request("GET", "/v1/models", api_key, timeout=30)
    if isinstance(body, list):
        items = body
    elif isinstance(body, dict):
        items = body.get("items") or body.get("data") or body.get("models")
    else:
        items = None
    if not isinstance(items, list):
        raise ValueError("Cursor answered, but not with a model list.")
    return [item for item in items if isinstance(item, dict) and item.get("id")]


def _cursor_grok(items: List[Dict[str, Any]]) -> Dict[str, Any] | None:
    for item in items:
        names = [str(item.get("id") or ""), str(item.get("displayName") or "")]
        names.extend(str(a) for a in item.get("aliases") or [])
        blob = " ".join(names).lower()
        if "grok" in blob and "4.7" in blob:
            return item
    return None


def _cursor_params(item: Dict[str, Any] | None, effort: str, fast: bool) -> List[Dict[str, str]]:
    """Map Extra high / Fast onto the parameter ids this Cursor model actually accepts."""
    params: List[Dict[str, str]] = []
    specs = (item or {}).get("parameters") or []
    for spec in specs:
        if not isinstance(spec, dict):
            continue
        pid = str(spec.get("id") or "")
        values = [str(v.get("value")) for v in spec.get("values") or [] if isinstance(v, dict)]
        low = pid.lower()
        if "fast" in low:
            choice = "true" if fast else "false"
            params.append({"id": pid, "value": choice if not values or choice in values else values[0]})
        elif effort and ("effort" in low or "reason" in low):
            choice = effort if not values or effort in values else ("high" if "high" in values else (values[0] if values else effort))
            params.append({"id": pid, "value": choice})
    if not params:
        if effort:
            params.append({"id": "effort", "value": effort})
        params.append({"id": "fast", "value": "true" if fast else "false"})
    return params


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
        # A crsr_ key is a Cursor key. Never keep an xAI URL next to it.
        store_base = "https://api.cursor.com" if provider == "cursor" and _is_cursor_key(api_key) else base
        save_key(provider, api_key, store_base)
    elif not spec.get("key_optional") and not has_key(provider):
        raise ValueError("Enter an API key for this provider.")
    stored = _read_secrets().get(provider) or {}
    key = stored.get("api_key") or api_key
    typed = (base or "").strip()
    remembered = (stored.get("base") or "").strip()
    if provider == "cursor" and _is_cursor_key(key):
        # crsr_ keys authenticate only at api.cursor.com. Ignore a saved xAI URL.
        raw = "https://api.cursor.com"
    elif provider == "cursor":
        # A blank box must not reuse an old OpenAI URL saved when Cursor listed GPT.
        if not typed and "x.ai" not in remembered:
            remembered = ""
        raw = typed or remembered or "https://api.x.ai/v1"
    else:
        raw = typed or remembered or spec.get("base") or ""
    if spec["kind"] == "gemini":
        endpoint = _gemini_root(raw)
    elif spec["kind"] in {"mcp", "anthropic"}:
        endpoint = raw.rstrip("/")
    else:
        endpoint = _api_root(raw)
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
    elif provider == "cursor" and _is_cursor_key(key):
        # /v1/me checks the key. The model list is optional: a 403 there is a
        # permission limit, not a bad key, and Grok 4.7 stays selectable.
        _cursor_request("GET", "/v1/me", key, timeout=30)
        try:
            items = _cursor_models(key)
        except CursorError as ex:
            if ex.status != 403:
                raise
            items = []
        picked = _cursor_grok(items) if items else None
        endpoint = "https://api.cursor.com"
        live_models = [str(picked.get("id"))] if picked else list(spec.get("models") or ["grok-4.7"])
    elif spec["kind"] == "gemini":
        _gemini_models(endpoint, key)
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
    if provider == "cursor" and _is_cursor_key(key):
        return _cursor_complete(key, model or "grok-4.7", system, user, effort, fast)
    if spec["kind"] == "gemini":
        return _gemini(_gemini_root(remembered or spec.get("base") or ""), key, model, system, user, temperature, effort)
    if provider == "cursor" and "x.ai" not in remembered:
        remembered = ""
    raw = remembered or ("https://api.x.ai/v1" if provider == "cursor" else spec.get("base") or "")
    base = raw.rstrip("/") if spec["kind"] in {"mcp", "anthropic"} else _api_root(raw)
    if spec["kind"] == "anthropic":
        return _anthropic(base, key, model, system, user, temperature)
    if spec["kind"] == "mcp":
        return _mcp_sample(base, key, model, system, user)
    model = model or (spec.get("models") or [""])[0]
    if str(model).startswith("grok-"):
        return _grok(base, key, model, system, user, effort, fast)
    return _openai(base, key, model, system, user, temperature, effort=effort, fast=fast)


def _cursor_complete(api_key: str, model: str, system: str, user: str, effort: str, fast: bool) -> str:
    """One no-repo Cloud Agent run. The reply is the run's result text."""
    items = _cursor_models(api_key)
    picked = _cursor_grok(items)
    model_id = str((picked or {}).get("id") or model or "grok-4.7")
    created = _cursor_request("POST", "/v1/agents", api_key, {
        "name": "LanEx Verilog",
        "prompt": {"text": system + "\n\n" + user},
        "model": {"id": model_id, "params": _cursor_params(picked, effort, fast)},
    }, timeout=60)
    agent = (created or {}).get("agent") or {}
    run = (created or {}).get("run") or {}
    agent_id = str(agent.get("id") or "")
    run_id = str(run.get("id") or agent.get("latestRunId") or "")
    if not agent_id or not run_id:
        raise ValueError("Cursor started no run for this prompt.")
    deadline = time.time() + 150
    last = ""
    while time.time() < deadline:
        info = _cursor_request("GET", f"/v1/agents/{agent_id}/runs/{run_id}", api_key, timeout=30)
        status = str((info or {}).get("status") or "")
        last = str((info or {}).get("result") or "")
        if status == "FINISHED":
            try:
                _cursor_request("POST", f"/v1/agents/{agent_id}/archive", api_key, timeout=20)
            except ValueError:
                pass
            if not last.strip():
                raise ValueError("Cursor finished the run, but the reply had no text.")
            return last
        if status in {"ERROR", "CANCELLED", "EXPIRED"}:
            raise ValueError(last.strip() or f"Cursor run {status.lower()}.")
        time.sleep(3)
    raise ValueError("Cursor accepted the key, but the Grok run did not finish in time. Try again.")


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


def _gemini_root(base: str) -> str:
    root = (base or "").strip().rstrip("/")
    if not root:
        root = "https://generativelanguage.googleapis.com/v1beta"
    for suffix in ("/models", ":generateContent"):
        if root.endswith(suffix):
            root = root[: -len(suffix)].rstrip("/")
    if root.endswith("generativelanguage.googleapis.com"):
        root += "/v1beta"
    return root


def _clean_gemini_key(key: str) -> str:
    return (key or "").strip().strip('"').strip("'").strip()


def _is_gemini_auth_key(key: str) -> bool:
    """AI Studio auth keys start with ``AQ.``. They use the OpenAI-compatible endpoint."""
    return _clean_gemini_key(key).startswith("AQ.")


def _redact_gemini(text: str) -> str:
    text = re.sub(r"AIza[0-9A-Za-z_\-]+", "AIza…", text or "")
    return re.sub(r"AQ\.[0-9A-Za-z_\-]+", "AQ.…", text)


def _gemini_url(url: str, key: str) -> str:
    """Standard ``AIza`` keys may travel as ``?key=``. Auth keys must not."""
    if _is_gemini_auth_key(key):
        return url
    parts = urllib.parse.urlsplit(url)
    query = [(name, value) for name, value in urllib.parse.parse_qsl(parts.query, keep_blank_values=True) if name != "key"]
    query.append(("key", key.strip()))
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path, urllib.parse.urlencode(query), ""))


def _gemini_json(method: str, url: str, key: str, payload: Dict[str, Any] | None = None, timeout: float = 60) -> Any:
    key = _clean_gemini_key(key)
    headers = {
        "Accept": "application/json",
        "x-goog-api-key": key,
        "User-Agent": "LanEx",
    }
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode()
    req = urllib.request.Request(_gemini_url(url, key), data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as ex:
        detail = _redact_gemini(ex.read().decode(errors="replace")[:500])
        if "<html" in detail.lower() or detail.lstrip().lower().startswith("<!doctype"):
            raise ValueError(
                "Google returned its block page instead of a Gemini response. "
                "Create the key in Google AI Studio and restrict it to the Gemini API."
            ) from ex
        message, _code = _cursor_error_parts(detail)
        if ex.code in (400, 401, 403) and any(word in (message or detail).lower() for word in ("api key", "auth key")):
            raise ValueError("Gemini rejected this API key. Create one at https://aistudio.google.com/apikey.") from ex
        raise ValueError(f"Gemini returned {ex.code}: {message or detail}") from ex
    except urllib.error.URLError as ex:
        raise ValueError(f"Could not reach Gemini: {ex.reason}") from ex


def _gemini_bearer_json(method: str, url: str, key: str, payload: Dict[str, Any] | None = None, timeout: float = 60) -> Any:
    """Auth keys (AQ.) authenticate to Gemini's OpenAI-compatible API as a bearer token."""
    key = _clean_gemini_key(key)
    headers = {
        "Accept": "application/json",
        "Authorization": f"Bearer {key}",
        "User-Agent": "LanEx",
    }
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as ex:
        detail = _redact_gemini(ex.read().decode(errors="replace")[:500])
        if "<html" in detail.lower() or detail.lstrip().lower().startswith("<!doctype"):
            raise ValueError(
                "Google answered with a block page, so this network is not reaching the Gemini API."
            ) from ex
        message, _code = _cursor_error_parts(detail)
        if ex.code in (400, 401, 403) and any(word in (message or detail).lower() for word in ("api key", "auth key")):
            raise ValueError("Gemini rejected this API key. Create one at https://aistudio.google.com/apikey.") from ex
        raise ValueError(f"Gemini returned {ex.code}: {message or detail}") from ex
    except urllib.error.URLError as ex:
        raise ValueError(f"Could not reach Gemini: {ex.reason}") from ex


def _gemini_auth_models(key: str) -> List[str]:
    body = _gemini_bearer_json("GET", "https://generativelanguage.googleapis.com/v1beta/openai/models", key, timeout=30)
    rows = body.get("data") if isinstance(body, dict) else None
    if not isinstance(rows, list):
        raise ValueError("Gemini answered, but not with a model list.")
    ids = [str(row.get("id")) for row in rows if isinstance(row, dict) and row.get("id")]
    if not ids:
        raise ValueError("The key reached Gemini, but no model was listed.")
    return ids


def _gemini_auth_complete(key: str, model: str, system: str, user: str, temperature: float, effort: str) -> str:
    model_id = (model or "gemini-2.5-flash").rsplit("/", 1)[-1]
    payload: Dict[str, Any] = {
        "model": model_id,
        "temperature": temperature,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    effort_name = {"high": "high", "medium": "medium", "low": "low"}.get(effort or "")
    if effort_name:
        payload["reasoning_effort"] = effort_name
    url = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
    try:
        body = _gemini_bearer_json("POST", url, key, payload, timeout=180)
    except ValueError as ex:
        if effort_name and "returned 400" in str(ex):
            payload.pop("reasoning_effort", None)
            body = _gemini_bearer_json("POST", url, key, payload, timeout=180)
        else:
            raise
    try:
        text = body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        text = ""
    if not str(text).strip():
        raise ValueError("Gemini answered, but the reply had no text.")
    return str(text)


def _gemini_models(base: str, key: str) -> List[str]:
    if not _clean_gemini_key(key):
        raise ValueError("Enter a Gemini API key from Google AI Studio.")
    if _is_gemini_auth_key(key):
        return _gemini_auth_models(key)
    body = _gemini_json("GET", _gemini_root(base) + "/models?pageSize=100", key, timeout=30)
    rows = body.get("models") if isinstance(body, dict) else None
    if not isinstance(rows, list):
        raise ValueError("Gemini answered, but not with a model list.")
    ids = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        methods = row.get("supportedGenerationMethods") or []
        if methods and "generateContent" not in methods:
            continue
        name = str(row.get("name") or "").rsplit("/", 1)[-1]
        if name:
            ids.append(name)
    if not ids:
        raise ValueError("The key reached Gemini, but no generateContent model was listed.")
    return ids


def _gemini_thinking(model: str, effort: str) -> Dict[str, Any]:
    level = {"high": "HIGH", "medium": "MEDIUM", "low": "LOW"}.get(effort or "")
    if not level:
        return {}
    if model.startswith("gemini-2.5") or model.startswith("gemini-2.0"):
        return {"thinkingBudget": {"HIGH": 8192, "MEDIUM": 4096, "LOW": 1024}[level]}
    if model.startswith("gemini-3") or model.startswith("gemini-4"):
        return {"thinkingLevel": level}
    return {}


def _gemini_text(body: Dict[str, Any]) -> str:
    chunks: List[str] = []
    for cand in body.get("candidates") or []:
        if not isinstance(cand, dict):
            continue
        content = cand.get("content") or {}
        for part in content.get("parts") or []:
            if isinstance(part, dict) and part.get("text") and not part.get("thought"):
                chunks.append(str(part["text"]))
    return "\n".join(chunks).strip()


def _gemini(base: str, key: str, model: str, system: str, user: str, temperature: float, effort: str) -> str:
    if not _clean_gemini_key(key):
        raise ValueError("Enter a Gemini API key from Google AI Studio.")
    if _is_gemini_auth_key(key):
        return _gemini_auth_complete(key, model, system, user, temperature, effort)
    model_id = (model or "gemini-3-flash-preview").rsplit("/", 1)[-1]
    url = _gemini_root(base) + "/models/" + urllib.parse.quote(model_id) + ":generateContent"
    thinking = _gemini_thinking(model_id, effort)
    payload: Dict[str, Any] = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "generationConfig": {"temperature": temperature},
    }
    if thinking:
        payload["generationConfig"]["thinkingConfig"] = thinking
    try:
        body = _gemini_json("POST", url, key, payload, timeout=180)
    except ValueError as ex:
        if thinking and "returned 400" in str(ex):
            payload["generationConfig"].pop("thinkingConfig", None)
            body = _gemini_json("POST", url, key, payload, timeout=180)
        else:
            raise
    text = _gemini_text(body if isinstance(body, dict) else {})
    if text:
        return text
    reason = ""
    if isinstance(body, dict):
        reason = str((body.get("promptFeedback") or {}).get("blockReason") or "")
    raise ValueError(reason or "Gemini answered, but the reply had no text.")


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
