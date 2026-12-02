# -*- coding: utf-8 -*-
"""Tests for LAN IP filtering, local/lan/public scope gate, remote passcode, and allowed proxy origins."""
from __future__ import annotations

import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import backend.config as cfg
import backend.core.auth as core_auth
import backend.core.network as net
import backend.core.security as sec
from backend.app import create_app
from backend.storage.db import reset_db_cache


class NetworkAccessTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name) / "data"
        self.users_dir = self.data_dir / "users"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.users_dir.mkdir(parents=True, exist_ok=True)

        self._saved = {
            "cfg_base": cfg.BASE_DIR,
            "cfg_data": cfg.DATA_DIR,
            "cfg_users": cfg.USERS_DIR,
            "cfg_ufile": cfg.USERS_FILE,
            "cfg_sfile": cfg.SESSIONS_FILE,
            "sec_users": sec.USERS_DIR,
            "auth_ufile": core_auth.USERS_FILE,
            "auth_sfile": core_auth.SESSIONS_FILE,
        }
        cfg.BASE_DIR = Path(self._tmp.name)
        cfg.DATA_DIR = self.data_dir
        cfg.USERS_DIR = self.users_dir
        cfg.USERS_FILE = self.data_dir / "users.json"
        cfg.SESSIONS_FILE = self.data_dir / "sessions.json"
        sec.USERS_DIR = self.users_dir
        core_auth.USERS_FILE = self.data_dir / "users.json"
        core_auth.SESSIONS_FILE = self.data_dir / "sessions.json"
        core_auth.SESSIONS.clear()
        reset_db_cache()

        self.client_ctx = TestClient(create_app())
        self.client = self.client_ctx.__enter__()
        self.hdr = {"Origin": "http://testserver"}

    def tearDown(self) -> None:
        self.client_ctx.__exit__(None, None, None)
        core_auth.SESSIONS.clear()
        reset_db_cache()
        cfg.BASE_DIR = self._saved["cfg_base"]
        cfg.DATA_DIR = self._saved["cfg_data"]
        cfg.USERS_DIR = self._saved["cfg_users"]
        cfg.USERS_FILE = self._saved["cfg_ufile"]
        cfg.SESSIONS_FILE = self._saved["cfg_sfile"]
        sec.USERS_DIR = self._saved["sec_users"]
        core_auth.USERS_FILE = self._saved["auth_ufile"]
        core_auth.SESSIONS_FILE = self._saved["auth_sfile"]
        self._tmp.cleanup()

    def test_detect_lan_ips_filters_virtual_benchmark_block(self) -> None:
        fake_addrinfo = [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("198.18.0.1", 0)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("169.254.12.34", 0)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.0.105", 0)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.5", 0)),
        ]
        with patch("backend.core.network.socket.getaddrinfo", return_value=fake_addrinfo), \
             patch("backend.core.network.socket.gethostbyname_ex", return_value=("host", [], ["198.18.0.1", "192.168.0.105"])), \
             patch("backend.core.network.socket.socket") as mock_sock:
            mock_sock.return_value.connect.side_effect = OSError("no probe")
            res = net.detect_lan_ips()
        self.assertEqual(res["primary_ip"], "192.168.0.105")
        self.assertIn("10.0.0.5", res["lan_ips"])
        self.assertNotIn("198.18.0.1", res["lan_ips"])
        self.assertIn("198.18.0.1", res["filtered_virtual_ips"])

    def test_scope_enforcement_passcode_gate_and_csrf_allowlist(self) -> None:
        info = self.client.get("/api/network_info").json()
        self.assertEqual(info["access_mode"], "lan")
        self.assertIn("lan_url", info)

        # Remote LAN cannot modify server network config
        r_remote_cfg = self.client.post(
            "/api/network/config",
            json={"access_mode": "public"},
            headers={**self.hdr, "X-Forwarded-For": "192.168.0.50"},
        )
        self.assertEqual(r_remote_cfg.status_code, 403)

        # local mode blocks both LAN and public IPs
        self.assertEqual(
            self.client.post("/api/network/config", json={"access_mode": "local"}, headers=self.hdr).status_code,
            200,
        )
        self.assertEqual(
            self.client.get("/api/settings", headers={"X-Forwarded-For": "192.168.0.50"}).status_code,
            403,
        )
        self.assertEqual(
            self.client.get("/api/settings", headers={"X-Forwarded-For": "8.8.8.8"}).status_code,
            403,
        )

        # lan mode allows LAN, blocks public
        self.assertEqual(
            self.client.post("/api/network/config", json={"access_mode": "lan"}, headers=self.hdr).status_code,
            200,
        )
        self.assertEqual(
            self.client.get("/api/settings", headers={"X-Forwarded-For": "192.168.0.50"}).status_code,
            200,
        )
        self.assertEqual(
            self.client.get("/api/settings", headers={"X-Forwarded-For": "8.8.8.8"}).status_code,
            403,
        )

        # public mode with passcode + public_url CSRF allowlist
        r_pub = self.client.post(
            "/api/network/config",
            json={
                "access_mode": "public",
                "public_url": "https://trpg.example.com",
                "new_passcode": "pass2026",
                "require_remote_auth": True,
            },
            headers=self.hdr,
        )
        self.assertEqual(r_pub.status_code, 200)
        self.assertTrue(r_pub.json()["has_passcode"])

        # Loopback remains exempt from remote passcode gate
        self.assertEqual(self.client.get("/api/settings").status_code, 200)

        # Public client is blocked with 401 NETWORK_AUTH_REQUIRED until unlocked
        r_unauth = self.client.get("/api/settings", headers={"X-Forwarded-For": "8.8.8.8"})
        self.assertEqual(r_unauth.status_code, 401)
        self.assertEqual(r_unauth.json()["code"], "NETWORK_AUTH_REQUIRED")

        # Unlock with passcode via allowed public origin
        r_unlock = self.client.post(
            "/api/network/unlock",
            json={"passcode": "pass2026"},
            headers={"Origin": "https://trpg.example.com", "X-Forwarded-For": "8.8.8.8"},
        )
        self.assertEqual(r_unlock.status_code, 200)

        # Unlocked remote client can now read settings and mutate via allowlisted origin
        self.assertEqual(
            self.client.get("/api/settings", headers={"X-Forwarded-For": "8.8.8.8"}).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(
                "/api/settings",
                json={"temperature": 0.72},
                headers={"Origin": "https://trpg.example.com", "X-Forwarded-For": "8.8.8.8"},
            ).status_code,
            200,
        )
        # Evil origin stays blocked by CSRF guard
        self.assertEqual(
            self.client.post(
                "/api/settings",
                json={"temperature": 0.5},
                headers={"Origin": "https://evil.example", "X-Forwarded-For": "8.8.8.8"},
            ).status_code,
            403,
        )


if __name__ == "__main__":
    unittest.main()
