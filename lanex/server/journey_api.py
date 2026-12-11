"""HTTP handlers for the guided journey. Registered from routes.py."""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Set, Tuple

from ..controller.journey import service

JOURNEY_GET = {
    "/api/journey/state",
    "/api/journey/file",
}
JOURNEY_POST = {
    "/api/journey/select-pdk",
    "/api/journey/connect",
    "/api/journey/upload",
    "/api/journey/chat",
    "/api/journey/commit-verilog",
    "/api/journey/use-sample",
    "/api/journey/simulate",
    "/api/journey/ack-waves",
    "/api/journey/design-save",
    "/api/journey/diagram",
    "/api/journey/flow-status",
    "/api/journey/harness",
    "/api/journey/layout",
    "/api/journey/cell-logic",
    "/api/journey/catalog",
    "/api/journey/ensure-project",
}


def _routes():
    from . import routes as routes_mod
    return routes_mod


def h_journey_state(handler: Any) -> None:
    routes = _routes()
    design = routes._get_active_design_dir()
    routes._respond(handler, service.dispatch("state", {}, design))


def h_journey_file(handler: Any) -> None:
    routes = _routes()
    design = routes._get_active_design_dir()
    rel = routes._query_param(handler.path, "rel")
    if not design or not rel:
        routes._respond(handler, "missing project or file", 400)
        return
    try:
        path = service.read_file(design, rel)
    except ValueError as ex:
        routes._respond(handler, str(ex), 400)
        return
    data = path.read_bytes()
    ctype = "application/zip" if path.suffix == ".zip" else "application/octet-stream"
    if path.suffix in {".v", ".md", ".json", ".svg", ".vcd", ".txt"}:
        ctype = "text/plain; charset=utf-8"
    handler.send_response(200)
    handler.send_header("Content-Type", ctype)
    handler.send_header("Content-Disposition", f'attachment; filename="{path.name}"')
    handler.send_header("Content-Length", str(len(data)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(data)
    handler._responded = True


def _action(handler: Any, name: str) -> None:
    routes = _routes()
    body = getattr(handler, "_body", {}) or {}
    if not isinstance(body, dict):
        routes._respond(handler, "JSON object required", 400)
        return
    design = routes._get_active_design_dir()
    try:
        if name == "ensure-project":
            design = _ensure_project(routes, body, design)
            payload = service.dispatch("state", {}, design)
        else:
            payload = service.dispatch(name, body, design)
    except ValueError as ex:
        routes._respond(handler, str(ex), 400)
        return
    except Exception as ex:  # noqa: BLE001 — surface provider/tool failures as text
        routes._respond(handler, str(ex), 500)
        return
    routes._respond(handler, payload)


def _ensure_project(routes: Any, body: Dict[str, Any], design: Any) -> str:
    if design:
        return design
    from ..controller import scaffold
    pdk = str(body.get("pdk") or "sky130A")
    scl = str(body.get("scl") or "sky130_fd_sc_hd")
    dest = routes._default_write_base() / "lanex-designs" / f"journey-{pdk}"
    n = 1
    chosen = dest
    while chosen.exists():
        n += 1
        chosen = dest.parent / f"{dest.name}-{n}"
    result = scaffold.create_project(chosen, "empty", top="user_module", pdk=pdk, scl=scl, clock_period=10)
    if not result.get("ok"):
        raise ValueError(result.get("error") or "Could not create a project.")
    routes._set_active_design_dir(result["design_dir"])
    return result["design_dir"]


def h_select_pdk(handler: Any) -> None:
    routes = _routes()
    body = getattr(handler, "_body", {}) or {}
    try:
        design = _ensure_project(routes, body, routes._get_active_design_dir())
        payload = service.dispatch("select-pdk", body, design)
    except ValueError as ex:
        routes._respond(handler, str(ex), 400)
        return
    routes._respond(handler, payload)


def _post(name: str) -> Callable[[Any], None]:
    def handler(h: Any) -> None:
        _action(h, name)
    return handler


JOURNEY_ROUTES: List[Tuple[str, Callable[[Any], None]]] = [
    ("/api/journey/state", h_journey_state),
    ("/api/journey/file", h_journey_file),
    ("/api/journey/ensure-project", _post("ensure-project")),
    ("/api/journey/select-pdk", h_select_pdk),
    ("/api/journey/connect", _post("connect")),
    ("/api/journey/upload", _post("upload")),
    ("/api/journey/chat", _post("chat")),
    ("/api/journey/commit-verilog", _post("commit-verilog")),
    ("/api/journey/use-sample", _post("use-sample")),
    ("/api/journey/simulate", _post("simulate")),
    ("/api/journey/ack-waves", _post("ack-waves")),
    ("/api/journey/design-save", _post("design-save")),
    ("/api/journey/diagram", _post("diagram")),
    ("/api/journey/flow-status", _post("flow-status")),
    ("/api/journey/harness", _post("harness")),
    ("/api/journey/layout", _post("layout")),
    ("/api/journey/cell-logic", _post("cell-logic")),
    ("/api/journey/catalog", _post("catalog")),
]
