# -*- coding: utf-8 -*-
"""FastAPI application factory, middleware, static hosting, and lifecycle management."""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.api import ai_tools, auth, cards, chats, gallery, models, projects, settings, system, trpg
from backend.config import APP_VERSION, STATIC_DIR, configure_logging
from backend.core.auth import ensure_user_workspace
from backend.core.network import (
    NETWORK_GATE_COOKIE,
    get_request_client_scope,
    load_network_config,
    render_remote_gate_html,
    stop_quick_tunnel,
    verify_gate_cookie_token,
)
from backend.core.security import is_same_origin_request
from backend.engines.supervisor import shutdown_local_engines
from backend.providers.base import close_http_clients

logger = configure_logging()


@asynccontextmanager
async def _app_lifespan(_app: FastAPI):
    ensure_user_workspace("player")
    yield
    for t in list(chats.ACTIVE_BG_TASKS.values()):
        if not t.done():
            t.cancel()
    chats.ACTIVE_BG_TASKS.clear()
    chats.ACTIVE_PARTIAL_TEXT.clear()
    await close_http_clients()
    await shutdown_local_engines()
    stop_quick_tunnel()


def create_app() -> FastAPI:
    app = FastAPI(title="Easy-TRPG", version=APP_VERSION, lifespan=_app_lifespan)

    for mod in (auth, settings, models, projects, chats, trpg, cards, gallery, ai_tools, system):
        app.include_router(mod.router)

    @app.middleware("http")
    async def security_and_cache_middleware(request: Request, call_next):
        path = request.url.path
        if not path.startswith("/static/"):
            scope, _ = get_request_client_scope(request)
            net_cfg = load_network_config()
            mode = net_cfg.get("access_mode", "lan")
            if mode == "local" and scope != "local":
                return JSONResponse(status_code=403, content={"detail": "当前仅限本机访问，已拒绝远程请求"})
            if mode == "lan" and scope == "public":
                return JSONResponse(status_code=403, content={"detail": "当前仅开放局域网，已拦截公网访问"})
            if (
                path not in ("/api/network/unlock", "/api/network/gate_status")
                and scope != "local"
                and net_cfg.get("require_remote_auth")
                and net_cfg.get("access_passcode_hash")
            ):
                token = request.cookies.get(NETWORK_GATE_COOKIE)
                if not verify_gate_cookie_token(token, net_cfg):
                    if path.startswith("/api/"):
                        return JSONResponse(
                            status_code=401,
                            content={"detail": "需要访问口令", "code": "NETWORK_AUTH_REQUIRED"},
                        )
                    return HTMLResponse(content=render_remote_gate_html(), status_code=401)
        if request.method.upper() in ("POST", "PUT", "DELETE", "PATCH") and path.startswith("/api/"):
            if not is_same_origin_request(request):
                return JSONResponse(status_code=403, content={"detail": "跨站请求已被拦截 (CSRF)"})
        response = await call_next(request)
        if path == "/" or path.endswith((".html", ".js", ".css")) or "/configuration" in path:
            if path == "/" or path.endswith(".html") or "/configuration" in path:
                response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
                response.headers["Pragma"] = "no-cache"
                response.headers["Expires"] = "0"
        return response

    STATIC_DIR.mkdir(parents=True, exist_ok=True)
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/", response_class=HTMLResponse)
    @app.get("/zh/app/{app_id}/configuration", response_class=HTMLResponse)
    @app.get("/app/{app_id}/configuration", response_class=HTMLResponse)
    def read_root(app_id: Optional[str] = None):
        idx = STATIC_DIR / "index.html"
        if idx.is_file():
            return HTMLResponse(
                content=idx.read_text(encoding="utf-8"),
                headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
            )
        return HTMLResponse("<h1>Easy-TRPG 正在初始化前端资源...</h1>")

    return app
