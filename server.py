# -*- coding: utf-8 -*-
"""Easy-TRPG 2.1 thin server entrypoint (backwards compatible with run.bat / run.sh)."""
from __future__ import annotations

import argparse
import importlib
import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path
from typing import Any, Dict, List

import uvicorn

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.api.system import set_hot_reload_callback  # noqa: E402
from backend.app import create_app  # noqa: E402
from backend.config import ACTIVE_PORT_FILE, APP_VERSION  # noqa: E402
from backend.core.network import detect_lan_ips, load_network_config, set_active_bind_host  # noqa: E402
from backend.core.security import set_active_web_server_port  # noqa: E402
from backend.core.updater import get_local_version, run_cli_update  # noqa: E402


class _HotSwappableASGI:
    """Zero-downtime ASGI wrapper allowing in-memory hot swap without unloading local GPU models."""

    def __init__(self, target_app: Any) -> None:
        self.target_app = target_app
        self.reload_count = 0

    async def __call__(self, scope: Dict[str, Any], receive: Any, send: Any) -> None:
        await self.target_app(scope, receive, send)


app = create_app()
_DISPATCHER = _HotSwappableASGI(app)

# Bottom-up dependency order for zero-downtime Python module hot-reload.
# Excludes backend.engines.* and backend.providers.base so live GPU subprocesses and HTTP pools stay intact.
_HOT_RELOAD_MODULES: List[str] = [
    "backend.config",
    "backend.core.security",
    "backend.core.network",
    "backend.core.context_guard",
    "backend.core.history_optimizer",
    "backend.core.tokenizer",
    "backend.core.variables",
    "backend.core.regex_engine",
    "backend.core.worldbook",
    "backend.core.memory",
    "backend.core.card_codec",
    "backend.core.media",
    "backend.core.video_processor",
    "backend.core.auth",
    "backend.core.updater",
    "backend.storage.db",
    "backend.storage.backup",
    "backend.storage.migrator",
    "backend.trpg.dice",
    "backend.trpg.formula_engine",
    "backend.trpg.setup_deck",
    "backend.trpg.swat2_dice",
    "backend.trpg.state_engine",
    "backend.trpg.stream_parser",
    "backend.content.swat2_preset",
    "backend.content.swat2_preset_en",
    "backend.content.catalog_en",
    "backend.content.catalog",
    "backend.core.prompt_builder",
    "backend.providers.openai_adapter",
    "backend.providers.anthropic_adapter",
    "backend.providers.gemini_adapter",
    "backend.providers.router",
    "backend.api.auth",
    "backend.api.settings",
    "backend.api.models",
    "backend.api.projects",
    "backend.api.chats",
    "backend.api.trpg",
    "backend.api.cards",
    "backend.api.gallery",
    "backend.api.ai_tools",
    "backend.api.system",
    "backend.app",
]


def _perform_hot_reload(changed_files: List[str], target_version: str = "") -> Dict[str, Any]:
    global app
    try:
        norm_files = [str(f).replace("\\", "/") for f in (changed_files or [])]
        needs_py_reload = any(f.startswith("backend/") and f.endswith(".py") for f in norm_files)
        restart_recommended = any(
            f == "server.py" or f.startswith("backend/engines/") or f == "backend/providers/base.py"
            for f in norm_files
        )

        reloaded: List[str] = []
        if needs_py_reload:
            importlib.invalidate_caches()
            sec_old = sys.modules.get("backend.core.security")
            saved_web_port = getattr(sec_old, "_ACTIVE_WEB_PORT", None) if sec_old is not None else None

            net_old = sys.modules.get("backend.core.network")
            saved_net = (
                {
                    "_ACTIVE_BIND_HOST": getattr(net_old, "_ACTIVE_BIND_HOST", "0.0.0.0"),
                    "_TUNNEL_PROC": getattr(net_old, "_TUNNEL_PROC", None),
                    "_TUNNEL_URL": getattr(net_old, "_TUNNEL_URL", ""),
                    "_TUNNEL_ERROR": getattr(net_old, "_TUNNEL_ERROR", ""),
                    "_TUNNEL_PORT": getattr(net_old, "_TUNNEL_PORT", 0),
                }
                if net_old is not None
                else None
            )

            chats_old = sys.modules.get("backend.api.chats")
            saved_chats = (
                {
                    "ACTIVE_BG_TASKS": getattr(chats_old, "ACTIVE_BG_TASKS", {}),
                    "ACTIVE_PARTIAL_TEXT": getattr(chats_old, "ACTIVE_PARTIAL_TEXT", {}),
                    "ACTIVE_STATUS_TEXT": getattr(chats_old, "ACTIVE_STATUS_TEXT", {}),
                    "ACTIVE_LAST_ERROR": getattr(chats_old, "ACTIVE_LAST_ERROR", {}),
                    "GEN_SEQ": getattr(chats_old, "GEN_SEQ", {}),
                }
                if chats_old is not None
                else None
            )

            sys_old = sys.modules.get("backend.api.system")
            saved_boot_id = getattr(sys_old, "SERVER_BOOT_ID", None) if sys_old is not None else None

            for mod_name in _HOT_RELOAD_MODULES:
                mod = sys.modules.get(mod_name)
                if mod is None:
                    continue
                mod = importlib.reload(mod)
                reloaded.append(mod_name)

                if mod_name == "backend.core.security" and saved_web_port is not None:
                    mod._ACTIVE_WEB_PORT = saved_web_port
                elif mod_name == "backend.core.network" and saved_net is not None:
                    for attr, val in saved_net.items():
                        setattr(mod, attr, val)
                elif mod_name == "backend.api.chats" and saved_chats is not None:
                    for attr, val in saved_chats.items():
                        setattr(mod, attr, val)
                elif mod_name == "backend.api.system":
                    if saved_boot_id is not None:
                        mod.SERVER_BOOT_ID = saved_boot_id
                    mod.set_hot_reload_callback(_perform_hot_reload)

            # Also reload any extra loaded backend.* modules outside protected engine/base singletons
            known_set = set(_HOT_RELOAD_MODULES)
            extra_mods = sorted(
                m_name
                for m_name in list(sys.modules.keys())
                if m_name.startswith("backend.")
                and m_name not in known_set
                and not m_name.startswith("backend.engines.")
                and m_name != "backend.providers.base"
                and sys.modules.get(m_name) is not None
            )
            for mod_name in extra_mods:
                mod = sys.modules.get(mod_name)
                if mod is None:
                    continue
                importlib.reload(mod)
                reloaded.append(mod_name)

        app_mod = sys.modules.get("backend.app") or importlib.import_module("backend.app")
        new_app = app_mod.create_app()
        _DISPATCHER.target_app = new_app
        _DISPATCHER.reload_count += 1
        app = new_app
        cfg_mod = sys.modules.get("backend.config")
        eff_ver = target_version or (getattr(cfg_mod, "APP_VERSION", APP_VERSION) if cfg_mod else APP_VERSION)
        return {
            "hot_updated": True,
            "mode": "asgi_hot_swap",
            "version": eff_ver,
            "reload_count": _DISPATCHER.reload_count,
            "reloaded_modules": reloaded,
            "restart_recommended": restart_recommended,
        }
    except Exception as exc:
        return {"hot_updated": False, "reason": str(exc)}


set_hot_reload_callback(_perform_hot_reload)


def _pick_web_port(preferred: int = 8765) -> int:
    for port in [preferred] + list(range(8766, 8799)):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.bind(("0.0.0.0", port))
                return port
        except OSError:
            continue
    return preferred


def main() -> None:
    parser = argparse.ArgumentParser(description="Easy-TRPG Server")
    parser.add_argument("--host", default="")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--update", action="store_true")
    parser.add_argument("--check-update", action="store_true")
    args, _ = parser.parse_known_args()

    if args.update or args.check_update:
        sys.exit(run_cli_update(check_only=bool(args.check_update)))

    net_cfg = load_network_config()
    bind_host = (args.host or "").strip() or ("127.0.0.1" if net_cfg.get("access_mode") == "local" else "0.0.0.0")
    preferred_port = int(net_cfg.get("port") or 8765)
    port = args.port if args.port > 0 else _pick_web_port(preferred_port)
    set_active_web_server_port(port)
    set_active_bind_host(bind_host)
    ACTIVE_PORT_FILE.parent.mkdir(parents=True, exist_ok=True)
    ACTIVE_PORT_FILE.write_text(str(port), encoding="utf-8")

    local_url = f"http://127.0.0.1:{port}"
    print(f"\n  Easy-TRPG ({get_local_version()}) 已就绪: {local_url}")
    if bind_host != "127.0.0.1":
        lan_ip = net_cfg.get("lan_ip_override") or detect_lan_ips().get("primary_ip") or "127.0.0.1"
        print(f"  局域网地址: http://{lan_ip}:{port}")
    if net_cfg.get("public_url"):
        print(f"  公网地址:   {net_cfg['public_url']}")
    print()

    if not args.no_browser:
        def _open():
            time.sleep(0.9)
            try:
                webbrowser.open(local_url)
            except Exception:
                pass
        threading.Thread(target=_open, daemon=True).start()

    uvicorn.run(_DISPATCHER, host=bind_host, port=port, log_level="warning", timeout_keep_alive=75)


if __name__ == "__main__":
    main()
