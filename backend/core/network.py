# -*- coding: utf-8 -*-
"""Network access configuration, physical LAN IP detection, scope/passcode gate, and tunnel helpers."""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import logging
import os
import re
import secrets
import shutil
import socket
import subprocess
import threading
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import urlparse

from fastapi import HTTPException, Request

import backend.config as cfg
from backend.config import atomic_write_json, safe_int
from backend.core.security import get_active_web_server_port

logger = logging.getLogger("easy_trpg.network")

NETWORK_GATE_COOKIE = "easy_trpg_net_gate"
_NET_LOCK = threading.RLock()
_ACTIVE_BIND_HOST: str = "0.0.0.0"

_TUNNEL_LOCK = threading.RLock()
_TUNNEL_PROC: Optional[subprocess.Popen[str]] = None
_TUNNEL_URL: str = ""
_TUNNEL_ERROR: str = ""
_TUNNEL_PORT: int = 0

_DEFAULT_NETWORK_CONFIG: Dict[str, Any] = {
    "access_mode": "lan",  # local | lan | public
    "port": 8765,
    "lan_ip_override": "",
    "public_url": "",
    "allowed_origins": [],
    "require_remote_auth": True,
    "access_passcode_hash": "",
    "access_passcode_salt": "",
    "gate_secret": "",
}

_BENCHMARK_NET = ipaddress.ip_network("198.18.0.0/15")
_CGNAT_NET = ipaddress.ip_network("100.64.0.0/10")
_RFC1918_172 = ipaddress.ip_network("172.16.0.0/12")


def set_active_bind_host(host: str) -> None:
    global _ACTIVE_BIND_HOST
    if host:
        _ACTIVE_BIND_HOST = str(host).strip()


def get_active_bind_host() -> str:
    return _ACTIVE_BIND_HOST


def _network_config_path() -> Path:
    return Path(cfg.DATA_DIR) / "network_config.json"


def _normalize_url_or_empty(raw: Any) -> str:
    s = str(raw or "").strip().rstrip("/")
    if not s:
        return ""
    if "://" not in s:
        s = f"http://{s}"
    try:
        p = urlparse(s)
        if p.scheme in ("http", "https") and p.hostname:
            return s
    except ValueError:
        pass
    return ""


def _parse_allowed_origins(raw: Any) -> List[str]:
    if isinstance(raw, str):
        parts = [x.strip() for x in re.split(r"[\s,;，；\n]+", raw) if x.strip()]
    elif isinstance(raw, list):
        parts = [str(x or "").strip() for x in raw if str(x or "").strip()]
    else:
        return []
    out: List[str] = []
    seen: Set[str] = set()
    for p in parts:
        cleaned = p.rstrip("/")
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            out.append(cleaned)
    return out


def _hash_passcode(raw: str, salt: Optional[str] = None) -> Tuple[str, str]:
    s = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", raw.encode("utf-8"), s.encode("utf-8"), 100_000).hex()
    return digest, s


def load_network_config() -> Dict[str, Any]:
    with _NET_LOCK:
        path = _network_config_path()
        raw: Dict[str, Any] = {}
        if path.is_file():
            try:
                loaded = __import__("json").loads(path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    raw = loaded
            except Exception as exc:
                logger.warning("Failed reading network_config.json: %s", exc)
        out = dict(_DEFAULT_NETWORK_CONFIG)
        out.update(raw)

        mode = str(out.get("access_mode") or "lan").strip().lower()
        if mode not in ("local", "lan", "public"):
            mode = "lan"
        out["access_mode"] = mode

        port_val = safe_int(out.get("port"), 8765)
        if port_val < 1024 or port_val > 65535:
            port_val = 8765
        out["port"] = port_val

        out["lan_ip_override"] = str(out.get("lan_ip_override") or "").strip()
        out["public_url"] = _normalize_url_or_empty(out.get("public_url"))
        out["allowed_origins"] = _parse_allowed_origins(out.get("allowed_origins"))
        out["require_remote_auth"] = bool(out.get("require_remote_auth", True))
        out["access_passcode_hash"] = str(out.get("access_passcode_hash") or "")
        out["access_passcode_salt"] = str(out.get("access_passcode_salt") or "")
        out["gate_secret"] = str(out.get("gate_secret") or "")
        return out


def save_network_config(patch: Dict[str, Any]) -> Dict[str, Any]:
    with _NET_LOCK:
        cur = load_network_config()
        p = dict(patch or {})

        if "access_mode" in p:
            m = str(p["access_mode"] or "").strip().lower()
            if m in ("local", "lan", "public"):
                cur["access_mode"] = m

        if "port" in p:
            pv = safe_int(p["port"], cur["port"])
            if pv < 1024 or pv > 65535:
                raise HTTPException(status_code=400, detail="端口号需在 1024 ~ 65535 之间")
            cur["port"] = pv

        if "lan_ip_override" in p:
            ip_ov = str(p["lan_ip_override"] or "").strip()
            if ip_ov:
                try:
                    ipaddress.ip_address(ip_ov)
                except ValueError:
                    raise HTTPException(status_code=400, detail="局域网 IP 格式无效")
            cur["lan_ip_override"] = ip_ov

        if "public_url" in p:
            raw_pub = str(p["public_url"] or "").strip()
            if raw_pub:
                norm_pub = _normalize_url_or_empty(raw_pub)
                if not norm_pub:
                    raise HTTPException(status_code=400, detail="公网地址格式无效，需为 http:// 或 https://")
                cur["public_url"] = norm_pub
            else:
                cur["public_url"] = ""

        if "allowed_origins" in p:
            cur["allowed_origins"] = _parse_allowed_origins(p["allowed_origins"])

        if "require_remote_auth" in p:
            cur["require_remote_auth"] = bool(p["require_remote_auth"])

        if p.get("clear_passcode"):
            cur["access_passcode_hash"] = ""
            cur["access_passcode_salt"] = ""
        elif "new_passcode" in p:
            raw_code = str(p["new_passcode"] or "").strip()
            if raw_code:
                if len(raw_code) < 4:
                    raise HTTPException(status_code=400, detail="访问口令至少 4 位")
                h, salt = _hash_passcode(raw_code)
                cur["access_passcode_hash"] = h
                cur["access_passcode_salt"] = salt
                if not cur.get("gate_secret"):
                    cur["gate_secret"] = secrets.token_hex(32)

        if not cur.get("gate_secret") and cur.get("access_passcode_hash"):
            cur["gate_secret"] = secrets.token_hex(32)

        path = _network_config_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_json(path, cur, indent=2, ensure_ascii=False)
        return cur


def _lan_ip_rank(ip_str: str) -> Tuple[int, str]:
    try:
        ip_obj = ipaddress.IPv4Address(ip_str)
    except ValueError:
        return (99, ip_str)
    if ip_str.startswith("192.168."):
        return (0, ip_str)
    if ip_str.startswith("10."):
        return (1, ip_str)
    if ip_obj in _RFC1918_172:
        return (2, ip_str)
    if ip_obj in _CGNAT_NET:
        return (3, ip_str)
    return (4, ip_str)


def detect_lan_ips() -> Dict[str, Any]:
    """Detect physical LAN IPv4 addresses while filtering out loopback, link-local, and VPN TUN (198.18/15)."""
    candidates: Set[str] = set()

    for target in (("223.5.5.5", 53), ("8.8.8.8", 80)):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect(target)
            candidates.add(sock.getsockname()[0])
        except OSError:
            pass
        finally:
            sock.close()

    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            if info and info[4]:
                candidates.add(str(info[4][0]))
    except OSError:
        pass

    try:
        for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
            candidates.add(str(ip))
    except OSError:
        pass

    lan_ips: List[str] = []
    virtual_ips: List[str] = []
    for raw in sorted(candidates):
        try:
            ip_obj = ipaddress.IPv4Address(raw)
        except ValueError:
            continue
        if ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_unspecified or ip_obj.is_multicast:
            continue
        if ip_obj in _BENCHMARK_NET:
            virtual_ips.append(raw)
            continue
        lan_ips.append(raw)

    lan_ips.sort(key=_lan_ip_rank)
    primary = lan_ips[0] if lan_ips else "127.0.0.1"
    return {
        "primary_ip": primary,
        "lan_ips": lan_ips,
        "filtered_virtual_ips": sorted(virtual_ips),
    }


def _clean_ip_literal(raw: str) -> str:
    s = str(raw or "").strip()
    if not s:
        return ""
    if s.startswith("[") and "]" in s:
        s = s[1 : s.index("]")]
    if "%" in s:
        s = s.split("%", 1)[0]
    if s.lower().startswith("::ffff:"):
        s = s[7:]
    return s.strip()


def classify_ip_scope(ip_str: str) -> str:
    """Classify an IP/host into 'local' | 'lan' | 'public'."""
    s = _clean_ip_literal(ip_str)
    if not s:
        return "local"
    low = s.lower()
    if low in ("127.0.0.1", "::1", "localhost", "testclient"):
        return "local"
    try:
        ip_obj = ipaddress.ip_address(s)
    except ValueError:
        return "public"
    if ip_obj.is_loopback:
        return "local"
    if isinstance(ip_obj, ipaddress.IPv4Address):
        if ip_obj.is_private or ip_obj.is_link_local or ip_obj in _CGNAT_NET:
            return "lan"
        return "public"
    if ip_obj.is_private or ip_obj.is_link_local:
        return "lan"
    return "public"


_SCOPE_RANK = {"local": 0, "lan": 1, "public": 2}


def get_request_client_scope(request: Request) -> Tuple[str, str]:
    """Resolve effective client scope, elevating via forwarded headers when proxied locally."""
    direct_ip = _clean_ip_literal((request.client.host if request.client else "") or "127.0.0.1") or "127.0.0.1"
    direct_scope = classify_ip_scope(direct_ip)

    if direct_scope in ("local", "lan"):
        fwd_raw = (
            request.headers.get("cf-connecting-ip")
            or request.headers.get("x-forwarded-for")
            or request.headers.get("x-real-ip")
            or ""
        ).strip()
        if fwd_raw:
            fwd_first = _clean_ip_literal(fwd_raw.split(",")[0].strip())
            if fwd_first:
                fwd_scope = classify_ip_scope(fwd_first)
                if _SCOPE_RANK.get(fwd_scope, 2) > _SCOPE_RANK.get(direct_scope, 0):
                    return fwd_scope, fwd_first

    return direct_scope, direct_ip


def require_local_client(request: Request) -> None:
    scope, _ = get_request_client_scope(request)
    if scope != "local":
        raise HTTPException(status_code=403, detail="仅限宿主机本机修改网络配置")


def verify_passcode(raw_passcode: str, net_cfg: Optional[Dict[str, Any]] = None) -> bool:
    c = net_cfg or load_network_config()
    ph = str(c.get("access_passcode_hash") or "")
    salt = str(c.get("access_passcode_salt") or "")
    if not ph or not salt:
        return True
    calc, _ = _hash_passcode(str(raw_passcode or "").strip(), salt=salt)
    return secrets.compare_digest(calc, ph)


def make_gate_cookie_token(net_cfg: Optional[Dict[str, Any]] = None) -> str:
    c = net_cfg or load_network_config()
    secret = str(c.get("gate_secret") or "easy-trpg-default-gate")
    ph_prefix = str(c.get("access_passcode_hash") or "")[:12]
    payload = f"ok:{ph_prefix}"
    sig = hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{ph_prefix}.{sig}"


def verify_gate_cookie_token(token: Optional[str], net_cfg: Optional[Dict[str, Any]] = None) -> bool:
    if not token or "." not in token:
        return False
    c = net_cfg or load_network_config()
    expected = make_gate_cookie_token(c)
    return secrets.compare_digest(str(token).strip(), expected)


def _extract_host(raw: str) -> str:
    s = str(raw or "").strip()
    if not s:
        return ""
    if "://" not in s:
        s = f"http://{s}"
    try:
        return (urlparse(s).hostname or "").strip().lower()
    except ValueError:
        return ""


def get_allowed_origin_hosts() -> Set[str]:
    hosts: Set[str] = set()
    c = load_network_config()
    pub = c.get("public_url") or ""
    if pub:
        h = _extract_host(pub)
        if h:
            hosts.add(h)
    for item in c.get("allowed_origins") or []:
        h = _extract_host(item)
        if h:
            hosts.add(h)
    with _TUNNEL_LOCK:
        if _TUNNEL_URL:
            h = _extract_host(_TUNNEL_URL)
            if h:
                hosts.add(h)
    pub_env = os.environ.get("PUBLIC_URL", "").strip()
    if pub_env:
        h = _extract_host(pub_env)
        if h:
            hosts.add(h)
    pub_file = Path(cfg.BASE_DIR) / "public_url.txt"
    if pub_file.is_file():
        h = _extract_host(pub_file.read_text(encoding="utf-8", errors="ignore").strip())
        if h:
            hosts.add(h)
    return hosts


def render_remote_gate_html(error_msg: str = "") -> str:
    safe_err = (error_msg or "").replace("<", "&lt;").replace(">", "&gt;")
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Easy-TRPG 远程访问验证</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0; min-height: 100vh; display: flex; align-items: center; justify-content: center;
      padding: 16px; background: #111214; color: #e8e6e1;
      font-family: "Inter", "PingFang SC", "Microsoft YaHei", system-ui, sans-serif;
    }}
    .card {{
      width: 100%; max-width: 360px; background: #17191d; border: 1px solid rgba(255,255,255,0.12);
      border-radius: 16px; padding: 24px; box-shadow: 0 20px 50px rgba(0,0,0,0.45);
    }}
    h1 {{ margin: 0 0 8px; font-size: 16px; color: #d4a359; }}
    p {{ margin: 0 0 16px; font-size: 12px; color: #a4a19a; line-height: 1.5; }}
    input {{
      width: 100%; padding: 10px 12px; border-radius: 10px; border: 1px solid rgba(255,255,255,0.16);
      background: #111214; color: #e8e6e1; font-size: 14px; outline: none; margin-bottom: 12px;
    }}
    input:focus {{ border-color: #d4a359; }}
    button {{
      width: 100%; padding: 10px; border: none; border-radius: 10px; cursor: pointer;
      background: #d4a359; color: #14120f; font-size: 13px; font-weight: 600;
    }}
    .err {{ min-height: 18px; margin-top: 10px; font-size: 12px; color: #e06c75; text-align: center; }}
  </style>
</head>
<body>
  <div class="card">
    <h1>Easy-TRPG 远程访问口令</h1>
    <p>当前服务已开启远程访问保护，请输入宿主机设定的访问口令以继续。</p>
    <form id="f">
      <input id="pw" type="password" placeholder="输入访问口令..." autocomplete="current-password" autofocus required />
      <button type="submit">验证进入</button>
    </form>
    <div id="err" class="err">{safe_err}</div>
  </div>
  <script>
    document.getElementById('f').addEventListener('submit', async (e) => {{
      e.preventDefault();
      const err = document.getElementById('err');
      err.textContent = '';
      try {{
        const r = await fetch('/api/network/unlock', {{
          method: 'POST',
          credentials: 'same-origin',
          headers: {{ 'Content-Type': 'application/json' }},
          body: JSON.stringify({{ passcode: document.getElementById('pw').value }})
        }});
        if (r.ok) {{ window.location.reload(); return; }}
        const j = await r.json().catch(() => ({{}}));
        err.textContent = j.detail || '口令错误';
      }} catch (ex) {{
        err.textContent = '连接失败，请重试';
      }}
    }});
  </script>
</body>
</html>"""


def detect_public_ip_direct() -> Dict[str, Any]:
    """Probe public IPv4 strictly via direct connection (no proxy traffic consumed)."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    endpoints = (
        "https://4.ipw.cn",
        "https://api-ipv4.ip.sb/ip",
        "https://ifconfig.me/ip",
    )
    last_err = ""
    for url in endpoints:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "curl/8.0"})
            with opener.open(req, timeout=4.0) as resp:
                raw = resp.read().decode("utf-8", errors="ignore").strip().splitlines()[0].strip()
                ipaddress.ip_address(raw)
                return {"ok": True, "ip": raw, "source": url}
        except Exception as exc:
            last_err = str(exc)
    return {"ok": False, "ip": "", "error": last_err or "直连探测公网 IP 超时或无公网出口"}


def find_cloudflared_binary() -> Optional[Path]:
    found = shutil.which("cloudflared")
    if found:
        return Path(found)
    for cand in (
        Path(cfg.BASE_DIR) / "engine" / "cloudflared.exe",
        Path(cfg.BASE_DIR) / "engine" / "cloudflared",
    ):
        if cand.is_file():
            return cand
    return None


def _tunnel_reader(proc: subprocess.Popen[str]) -> None:
    global _TUNNEL_URL, _TUNNEL_ERROR
    try:
        if proc.stdout is None:
            return
        for line in proc.stdout:
            m = re.search(r"(https://[a-z0-9-]+\.trycloudflare\.com)", line, re.I)
            if m:
                with _TUNNEL_LOCK:
                    _TUNNEL_URL = m.group(1)
                    _TUNNEL_ERROR = ""
    except Exception:
        pass


def start_quick_tunnel(port: int) -> Dict[str, Any]:
    global _TUNNEL_PROC, _TUNNEL_URL, _TUNNEL_ERROR, _TUNNEL_PORT
    bin_path = find_cloudflared_binary()
    if not bin_path:
        raise HTTPException(status_code=400, detail="未检测到本机 cloudflared，可直接填写公网地址或映射域名")
    with _TUNNEL_LOCK:
        if _TUNNEL_PROC is not None and _TUNNEL_PROC.poll() is None and _TUNNEL_PORT == port:
            return get_tunnel_status()
        stop_quick_tunnel()
        _TUNNEL_URL = ""
        _TUNNEL_ERROR = ""
        _TUNNEL_PORT = port
        cmd = [str(bin_path), "tunnel", "--url", f"http://127.0.0.1:{port}", "--no-autoupdate"]
        cf = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) if os.name == "nt" else 0
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="ignore",
            creationflags=cf,
        )
        _TUNNEL_PROC = proc
        threading.Thread(target=_tunnel_reader, args=(proc,), daemon=True).start()

    # Wait briefly for trycloudflare URL assignment
    for _ in range(25):
        with _TUNNEL_LOCK:
            if _TUNNEL_URL:
                break
            if _TUNNEL_PROC and _TUNNEL_PROC.poll() is not None:
                _TUNNEL_ERROR = "cloudflared 隧道启动退出，请检查网络连通性"
                break
        __import__("time").sleep(0.25)
    return get_tunnel_status()


def stop_quick_tunnel() -> Dict[str, Any]:
    global _TUNNEL_PROC, _TUNNEL_URL, _TUNNEL_ERROR, _TUNNEL_PORT
    with _TUNNEL_LOCK:
        if _TUNNEL_PROC is not None:
            try:
                _TUNNEL_PROC.terminate()
                _TUNNEL_PROC.wait(timeout=2.0)
            except Exception:
                try:
                    _TUNNEL_PROC.kill()
                except Exception:
                    pass
            _TUNNEL_PROC = None
        _TUNNEL_URL = ""
        _TUNNEL_ERROR = ""
        _TUNNEL_PORT = 0
    return get_tunnel_status()


def get_tunnel_status() -> Dict[str, Any]:
    with _TUNNEL_LOCK:
        running = bool(_TUNNEL_PROC is not None and _TUNNEL_PROC.poll() is None)
        return {
            "tunnel_available": find_cloudflared_binary() is not None,
            "tunnel_running": running,
            "tunnel_url": _TUNNEL_URL if running else "",
            "tunnel_error": _TUNNEL_ERROR,
        }


def build_network_info_payload(request: Optional[Request] = None) -> Dict[str, Any]:
    net_cfg = load_network_config()
    active_port = get_active_web_server_port() or net_cfg["port"]
    lan_info = detect_lan_ips()
    effective_ip = net_cfg["lan_ip_override"] or lan_info["primary_ip"]

    pub_file_url = ""
    pub_file = Path(cfg.BASE_DIR) / "public_url.txt"
    if pub_file.is_file():
        pub_file_url = pub_file.read_text(encoding="utf-8", errors="ignore").strip()

    tunnel = get_tunnel_status()
    effective_public_url = (
        tunnel["tunnel_url"]
        or net_cfg["public_url"]
        or os.environ.get("PUBLIC_URL", "").strip()
        or pub_file_url
    )

    bind_host = get_active_bind_host()
    needs_restart = bool(
        (net_cfg["port"] != active_port)
        or (net_cfg["access_mode"] in ("lan", "public") and bind_host == "127.0.0.1")
        or (net_cfg["access_mode"] == "local" and bind_host != "127.0.0.1")
    )

    client_scope = "local"
    client_ip = "127.0.0.1"
    if request is not None:
        client_scope, client_ip = get_request_client_scope(request)

    return {
        "local_url": f"http://127.0.0.1:{active_port}",
        "lan_url": f"http://{effective_ip}:{active_port}",
        "public_url": effective_public_url,
        "access_mode": net_cfg["access_mode"],
        "port": net_cfg["port"],
        "active_port": active_port,
        "bind_host": bind_host,
        "needs_restart": needs_restart,
        "lan_ip": effective_ip,
        "lan_ips": lan_info["lan_ips"],
        "filtered_virtual_ips": lan_info["filtered_virtual_ips"],
        "lan_ip_override": net_cfg["lan_ip_override"],
        "configured_public_url": net_cfg["public_url"],
        "allowed_origins": net_cfg["allowed_origins"],
        "require_remote_auth": net_cfg["require_remote_auth"],
        "has_passcode": bool(net_cfg["access_passcode_hash"]),
        "client_scope": client_scope,
        "client_ip": client_ip,
        "firewall_cmd": (
            f'netsh advfirewall firewall add rule name="Easy-TRPG {active_port}" '
            f'dir=in action=allow protocol=TCP localport={active_port}'
        ),
        **tunnel,
    }
