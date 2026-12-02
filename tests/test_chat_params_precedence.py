# -*- coding: utf-8 -*-
"""Tests for Pro-mode temporary per-chat parameters and 3-tier precedence (chat > project > global)."""
from __future__ import annotations

import asyncio
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import backend.config as cfg
import backend.core.auth as core_auth
import backend.core.security as sec
import backend.storage.backup as bkp
from backend.api.chats import _resolve_generation_params, _sanitize_chat_params
from backend.app import create_app
from backend.core.context_guard import (
    compute_effective_context_window,
    is_auto_summarize_enabled,
    resolve_auto_summarize_ratio,
)
from backend.core.prompt_builder import assemble_kv_friendly_prompt
from backend.storage.db import get_user_db, reset_db_cache


class ChatParamsPrecedenceTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name) / "data"
        self.users_dir = self.data_dir / "users"
        self.backup_dir = Path(self._tmp.name) / "backups"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.users_dir.mkdir(parents=True, exist_ok=True)
        self.backup_dir.mkdir(parents=True, exist_ok=True)

        self._saved = {
            "cfg_data": cfg.DATA_DIR,
            "cfg_users": cfg.USERS_DIR,
            "cfg_ufile": cfg.USERS_FILE,
            "cfg_sfile": cfg.SESSIONS_FILE,
            "sec_users": sec.USERS_DIR,
            "auth_ufile": core_auth.USERS_FILE,
            "auth_sfile": core_auth.SESSIONS_FILE,
            "bkp_root": bkp.BACKUP_ROOT_DIR,
        }
        cfg.DATA_DIR = self.data_dir
        cfg.USERS_DIR = self.users_dir
        cfg.USERS_FILE = self.data_dir / "users.json"
        cfg.SESSIONS_FILE = self.data_dir / "sessions.json"
        sec.USERS_DIR = self.users_dir
        core_auth.USERS_FILE = cfg.USERS_FILE
        core_auth.SESSIONS_FILE = cfg.SESSIONS_FILE
        bkp.BACKUP_ROOT_DIR = self.backup_dir
        reset_db_cache()

    def tearDown(self) -> None:
        reset_db_cache()
        cfg.DATA_DIR = self._saved["cfg_data"]
        cfg.USERS_DIR = self._saved["cfg_users"]
        cfg.USERS_FILE = self._saved["cfg_ufile"]
        cfg.SESSIONS_FILE = self._saved["cfg_sfile"]
        sec.USERS_DIR = self._saved["sec_users"]
        core_auth.USERS_FILE = self._saved["auth_ufile"]
        core_auth.SESSIONS_FILE = self._saved["auth_sfile"]
        bkp.BACKUP_ROOT_DIR = self._saved["bkp_root"]
        self._tmp.cleanup()

    def test_three_tier_sampling_precedence_partial_and_global_fallback(self) -> None:
        settings = cfg.normalize_settings(
            {
                "temperature": 0.7,
                "top_p": 0.9,
                "max_tokens": 4096,
                "repetition_penalty": 1.05,
                "model_params": {
                    "m1": {"temperature": 0.65, "top_p": 0.88, "top_k": 32},
                },
            }
        )
        proj_indep = cfg.normalize_project_schema(
            {
                "id": "p_indep",
                "name": "独立参数剧本",
                "use_global_params": False,
                "completion_params": {
                    "temperature": 1.1,
                    "max_tokens": 2048,
                },
            }
        )
        chat_partial = {"id": "c1", "chat_params": {"temperature": 1.45, "min_p": 0.12}}

        resolved = _resolve_generation_params(settings, proj_indep, "m1", chat_data=chat_partial)
        # Tier 1: chat wins for overridden keys
        self.assertAlmostEqual(resolved["temperature"], 1.45)
        self.assertAlmostEqual(resolved["min_p"], 0.12)
        # Tier 2: independent project wins over model_params & global defaults
        self.assertEqual(resolved["max_tokens"], 2048)
        self.assertAlmostEqual(resolved["top_p"], 0.95)
        self.assertEqual(resolved["top_k"], 40)

        # When a sparse project omits top_p/top_k/repetition_penalty, Tier 3 fills remaining keys
        proj_sparse = {
            "id": "p_sparse",
            "use_global_params": False,
            "completion_params": {"temperature": 1.1, "max_tokens": 2048},
        }
        resolved_sparse = _resolve_generation_params(settings, proj_sparse, "m1", chat_data=chat_partial)
        self.assertAlmostEqual(resolved_sparse["temperature"], 1.45)
        self.assertEqual(resolved_sparse["max_tokens"], 2048)
        self.assertAlmostEqual(resolved_sparse["top_p"], 0.88)
        self.assertEqual(resolved_sparse["top_k"], 32)
        self.assertAlmostEqual(resolved_sparse["repetition_penalty"], 1.05)

        # Chat overrides even when project follows global (use_global_params=True)
        proj_global = cfg.normalize_project_schema(
            {
                "id": "p_global",
                "name": "跟随全局剧本",
                "use_global_params": True,
                "completion_params": {"temperature": 0.2, "max_tokens": 1024},
            }
        )
        res_global = _resolve_generation_params(settings, proj_global, "m1", chat_data={"chat_params": {"temperature": 1.3}})
        self.assertAlmostEqual(res_global["temperature"], 1.3)
        self.assertEqual(res_global["max_tokens"], 4096)

    def test_sanitizer_drops_invalid_and_clamps_bounds(self) -> None:
        cleaned = _sanitize_chat_params(
            {
                "temperature": 9.9,
                "top_p": 0.0,
                "top_k": -5,
                "max_tokens": 100000,
                "thinking_budget": 1024,
                "max_context_k": 2,
                "auto_summarize_ratio": 0.99,
                "context_mode": "TURNS",
                "auto_summarize": False,
                "empty_key": "",
                "null_key": None,
                "unknown_key": "ignored",
            }
        )
        self.assertAlmostEqual(cleaned["temperature"], 2.5)
        self.assertAlmostEqual(cleaned["top_p"], 0.01)
        self.assertEqual(cleaned["top_k"], 0)
        self.assertEqual(cleaned["max_tokens"], 65536)
        self.assertEqual(cleaned["thinking_budget"], 1024)
        self.assertEqual(cleaned["max_context_k"], 4)
        self.assertAlmostEqual(cleaned["auto_summarize_ratio"], 0.95)
        self.assertEqual(cleaned["context_mode"], "turns")
        self.assertIs(cleaned["auto_summarize"], False)
        self.assertNotIn("empty_key", cleaned)
        self.assertNotIn("null_key", cleaned)
        self.assertNotIn("unknown_key", cleaned)
        self.assertEqual(_sanitize_chat_params("not_a_dict"), {})

    def test_context_window_auto_summarize_and_prompt_builder_respect_chat_params_and_clamp(self) -> None:
        settings = cfg.normalize_settings(
            {
                "max_context_k": 64,
                "max_tokens": 4096,
                "auto_summarize": True,
                "auto_summarize_ratio": 0.70,
                "context_mode": "tokens",
                "keep_recent_messages": 6,
            }
        )
        proj = cfg.normalize_project_schema(
            {
                "id": "p_ctx",
                "name": "剧本",
                "use_global_params": False,
                "completion_params": {"max_context_k": 48, "max_tokens": 3072, "context": 30},
                "auto_summarize": True,
                "auto_summarize_ratio": 0.80,
                "system_prompt": "你是GM。",
            }
        )
        chat_params = {
            "max_context_k": 32,
            "max_tokens": 2048,
            "auto_summarize": False,
            "auto_summarize_ratio": 0.60,
            "context_mode": "turns",
            "context": 1,
            "keep_recent_messages": 2,
        }
        # Remote endpoint: chat max_context_k=32 wins over project=48 and global=64
        win_remote = compute_effective_context_window(
            settings,
            proj,
            model_id="remote/gpt-4o",
            endpoint={"is_local": False},
            chat_params=chat_params,
        )
        self.assertEqual(win_remote["configured_max_tokens"], 32 * 1024)
        self.assertEqual(win_remote["effective_max_tokens"], 32 * 1024)
        self.assertAlmostEqual(win_remote["auto_summarize_ratio"], 0.60)
        self.assertAlmostEqual(resolve_auto_summarize_ratio(settings, proj, chat_params=chat_params), 0.60)
        self.assertFalse(is_auto_summarize_enabled(settings, proj, chat_params=chat_params))

        # Local VRAM guard still clamps even if chat overrides max_context_k higher than engine_max_tokens
        win_local_clamped = compute_effective_context_window(
            settings,
            proj,
            model_id="local/test",
            endpoint={"is_local": True},
            engine_max_tokens_override=16384,
            chat_params={"max_context_k": 96},
        )
        self.assertEqual(win_local_clamped["configured_max_tokens"], 96 * 1024)
        self.assertEqual(win_local_clamped["effective_max_tokens"], 16384)
        self.assertTrue(win_local_clamped["clamped_by_engine"])

        # Prompt builder uses chat_params context_mode="turns" & keep_recent_messages=2
        db = get_user_db("player")
        db.save_project(proj)
        chat = db.create_chat(
            chat_id="c_pb",
            project_id=proj["id"],
            title="PB Test",
            chat_params=chat_params,
            init_messages=[
                {"role": "user", "content": f"U{i}"} if i % 2 == 0 else {"role": "assistant", "content": f"A{i}"}
                for i in range(8)
            ],
        )
        _, log_snap, _ = asyncio.run(
            assemble_kv_friendly_prompt(
                db=db,
                username="player",
                project_data=proj,
                chat_data=chat,
                settings=settings,
                user_display_text="当前输入",
                turn_images=[],
                turn_char_cards=[],
                model_id="remote/gpt-4o",
                endpoint={"is_local": False},
            )
        )
        self.assertLessEqual(log_snap["history_turns_included"], 2)

    def test_api_isolation_migration_and_reset(self) -> None:
        app = create_app()
        hdr = {"Origin": "http://testserver"}
        with TestClient(app) as client:
            # Legacy DB without chat_params_json should migrate cleanly on open
            db = get_user_db("player")
            proj = cfg.normalize_project_schema(
                {
                    "id": "proj_iso",
                    "name": "隔离测试剧本",
                    "use_global_params": False,
                    "completion_params": {"temperature": 0.72, "max_context_k": 48},
                }
            )
            db.save_project(proj)
            before_settings = db.get_settings()
            c_a = db.create_chat(chat_id="chat_a", project_id=proj["id"], title="A")
            db.create_chat(chat_id="chat_b", project_id=proj["id"], title="B")
            self.assertEqual(c_a["chat_params"], {})

            # Simulate legacy DB file missing chat_params_json and re-open
            legacy_path = self.users_dir / "legacy_user" / "trpg.db"
            legacy_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(str(legacy_path))
            conn.execute(
                "CREATE TABLE chats (id TEXT PRIMARY KEY, project_id TEXT NOT NULL, title TEXT NOT NULL, "
                "model TEXT NOT NULL DEFAULT '', active_node_id TEXT NOT NULL DEFAULT '', summary TEXT NOT NULL DEFAULT '', "
                "summarized_count INTEGER NOT NULL DEFAULT 0, author_note_json TEXT NOT NULL DEFAULT '{}', "
                "group_config_json TEXT NOT NULL DEFAULT '{}', persona_id TEXT NOT NULL DEFAULT '', preset_id TEXT NOT NULL DEFAULT '', "
                "variables_json TEXT NOT NULL DEFAULT '{}', visited_wb_json TEXT NOT NULL DEFAULT '[]', "
                "cg_unlocked_json TEXT NOT NULL DEFAULT '[]', parent_chat_id TEXT NOT NULL DEFAULT '', "
                "created_at REAL NOT NULL, updated_at REAL NOT NULL)"
            )
            conn.execute("INSERT INTO chats(id, project_id, title, created_at, updated_at) VALUES ('old_c', 'proj_iso', 'Old', 1.0, 1.0)")
            conn.commit()
            conn.close()
            legacy_db = get_user_db("legacy_user")
            old_chat = legacy_db.get_chat_full("old_c")
            self.assertIsNotNone(old_chat)
            self.assertEqual(old_chat["chat_params"], {})

            # Update chat A params via API -> does NOT touch chat B, project, or global settings
            resp = client.put(
                "/api/chats/chat_a/params",
                headers=hdr,
                json={"chat_params": {"temperature": 1.35, "max_context_k": 16, "max_tokens": 1536}},
            )
            self.assertEqual(resp.status_code, 200)
            body = resp.json()
            self.assertAlmostEqual(body["chat_params"]["temperature"], 1.35)
            self.assertAlmostEqual(body["chat"]["chat_params"]["temperature"], 1.35)

            get_a = client.get("/api/chats/chat_a")
            self.assertEqual(get_a.status_code, 200)
            self.assertAlmostEqual(get_a.json()["chat_params"]["temperature"], 1.35)
            self.assertEqual(get_a.json()["max_context_tokens"], 16 * 1024)

            get_b = client.get("/api/chats/chat_b")
            self.assertEqual(get_b.status_code, 200)
            self.assertEqual(get_b.json()["chat_params"], {})
            self.assertEqual(get_b.json()["max_context_tokens"], 48 * 1024)

            # Project and Global settings remain completely untouched
            proj_after = db.get_project(proj["id"])
            self.assertAlmostEqual(proj_after["completion_params"]["temperature"], 0.72)
            self.assertEqual(proj_after["completion_params"]["max_context_k"], 48)
            self.assertEqual(db.get_settings()["temperature"], before_settings["temperature"])

            # Branching clones chat_params
            br = client.post("/api/chats/chat_a/branch", headers=hdr, json={"title": "A Branch"})
            self.assertEqual(br.status_code, 200)
            self.assertAlmostEqual(br.json()["chat"]["chat_params"]["temperature"], 1.35)

            # Reset chat A restores inheritance
            rst = client.put("/api/chats/chat_a/params", headers=hdr, json={"chat_params": {}})
            self.assertEqual(rst.status_code, 200)
            get_a_after = client.get("/api/chats/chat_a")
            self.assertEqual(get_a_after.json()["chat_params"], {})
            self.assertEqual(get_a_after.json()["max_context_tokens"], 48 * 1024)


if __name__ == "__main__":
    unittest.main()
