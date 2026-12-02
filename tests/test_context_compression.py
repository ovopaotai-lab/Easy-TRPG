# -*- coding: utf-8 -*-
"""Tests for incremental context compression, summarized_count pruning, and prompt log history."""
from __future__ import annotations

import asyncio
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

import backend.config as cfg
import backend.core.auth as core_auth
import backend.core.security as sec
import backend.storage.backup as bkp
from backend.app import create_app
from backend.core.context_guard import compute_effective_context_window, should_auto_summarize
from backend.core.prompt_builder import assemble_kv_friendly_prompt
from backend.storage.db import get_user_db, reset_db_cache


class ContextCompressionAndLogsTests(unittest.TestCase):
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
        core_auth.USERS_FILE = self.data_dir / "users.json"
        core_auth.SESSIONS_FILE = self.data_dir / "sessions.json"
        bkp.BACKUP_ROOT_DIR = self.backup_dir
        core_auth.SESSIONS.clear()
        reset_db_cache()

        self.client_ctx = TestClient(create_app())
        self.client = self.client_ctx.__enter__()
        self.hdr = {"Origin": "http://testserver"}

    def tearDown(self) -> None:
        self.client_ctx.__exit__(None, None, None)
        core_auth.SESSIONS.clear()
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

    def test_prompt_builder_respects_summarized_count_only_with_summary(self) -> None:
        db = get_user_db("sum_user")
        proj = cfg.normalize_project_schema({"id": "proj_sum", "name": "摘要测试", "system_prompt": "系统设定"})
        db.save_project(proj)
        chat = db.create_chat("chat_sum_1", "proj_sum", title="压缩测试")
        cid = chat["id"]

        pid = ""
        for idx in range(6):
            role = "user" if idx % 2 == 0 else "assistant"
            txt = f"MSG_UNIQUE_TOKEN_{idx}_" + ("内容较长" * 20)
            pid = db.append_node(cid, pid, role, txt, txt)

        # Without summary, summarized_count=4 must NOT hide history messages
        db.update_chat_meta(cid, {"summary": "", "summarized_count": 4})
        msgs_no_sum, log_no_sum, _ = asyncio.run(
            assemble_kv_friendly_prompt(
                db=db,
                username="sum_user",
                project_data=proj,
                chat_data=db.get_chat_full(cid),
                settings=dict(cfg.DEFAULT_SETTINGS),
                user_display_text="最新行动",
                turn_images=[],
                turn_char_cards=[],
                completion_params={"temperature": 0.55},
            )
        )
        self.assertEqual(log_no_sum["summarized_count"], 0)
        self.assertEqual(log_no_sum["history_turns_included"], 6)
        self.assertEqual(log_no_sum["completion_params"], {"temperature": 0.55})

        # With non-empty summary, summarized_count=4 drops first 4 messages while keeping last 2
        db.update_chat_meta(cid, {"summary": "前两轮已归档摘要", "summarized_count": 4})
        msgs_with_sum, log_with_sum, _ = asyncio.run(
            assemble_kv_friendly_prompt(
                db=db,
                username="sum_user",
                project_data=proj,
                chat_data=db.get_chat_full(cid),
                settings=dict(cfg.DEFAULT_SETTINGS),
                user_display_text="最新行动",
                turn_images=[],
                turn_char_cards=[],
            )
        )
        self.assertEqual(log_with_sum["summarized_count"], 4)
        self.assertEqual(log_with_sum["history_turns_included"], 2)
        joined = "\n".join(str(m.get("content") or "") for m in msgs_with_sum)
        self.assertIn("前两轮已归档摘要", joined)
        self.assertNotIn("MSG_UNIQUE_TOKEN_0", joined)
        self.assertIn("MSG_UNIQUE_TOKEN_4", joined)
        self.assertIn("MSG_UNIQUE_TOKEN_5", joined)

    def test_summarize_endpoint_and_prompt_log_history_and_delete_clamp(self) -> None:
        # Configure remote endpoint settings so summarize proceeds
        self.client.post(
            "/api/settings",
            json={
                "base_url": "https://api.example.com/v1",
                "api_key": "sk-test-1234",
                "model": "gpt-4o-mini",
            },
            headers=self.hdr,
        )
        db = get_user_db("player")
        chat = db.create_chat("chat_api_sum", "proj_fast_trpg", title="API压缩测试")
        cid = chat["id"]

        msg_ids = []
        pid = ""
        for idx in range(8):
            role = "user" if idx % 2 == 0 else "assistant"
            txt = f"第{idx}条剧情：" + ("大量环境细节描写与角色对话记录。" * 18)
            pid = db.append_node(cid, pid, role, txt, txt)
            msg_ids.append(pid)

        before_tok = self.client.get(f"/api/chats/{cid}").json()["context_tokens_est"]

        async def _fake_stream(**kwargs):
            yield SimpleNamespace(text="紧凑前情纪要：角色已在港口汇合。", thinking="", cache_read_tokens=0)

        with patch("backend.api.chats.stream_via_endpoint", side_effect=_fake_stream):
            res = self.client.post(
                f"/api/chats/{cid}/summarize",
                json={"model": "gpt-4o-mini"},
                headers=self.hdr,
            )
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["status"], "ok")
        self.assertGreater(body["summarized_count"], 0)
        self.assertLessEqual(body["summarized_count"], 6)
        self.assertIn("紧凑前情纪要", body["summary"])

        after_chat = self.client.get(f"/api/chats/{cid}").json()
        self.assertEqual(after_chat["summarized_count"], body["summarized_count"])
        self.assertLess(after_chat["context_tokens_est"], before_tok)

        # Prompt logs history returns multiple ordered entries
        db.save_prompt_log(cid, msg_ids[-2], {"model": "m1", "estimated_context_tokens": 100, "assembled_messages": []})
        db.save_prompt_log(cid, msg_ids[-1], {"model": "m2", "estimated_context_tokens": 200, "assembled_messages": []})
        log_res = self.client.get(f"/api/chats/{cid}/prompt_log").json()
        self.assertEqual(log_res["prompt_log"]["model"], "m2")
        self.assertEqual(len(log_res["logs"]), 2)

        # Deleting messages clamps summarized_count to remaining - 2
        del_res = self.client.delete(f"/api/chats/{cid}/messages/{msg_ids[3]}", headers=self.hdr)
        self.assertEqual(del_res.status_code, 200)
        clamped_chat = del_res.json()["chat"]
        self.assertLessEqual(clamped_chat["summarized_count"], max(0, len(clamped_chat["messages"]) - 2))

    def test_local_engine_window_hard_clamp_prevents_overflow(self) -> None:
        hw_8gb = {
            "has_nvidia": True,
            "gpu_name": "RTX 4060 8GB",
            "vram_total_mib": 8192,
            "vram_free_mib": 7500,
            "ram_total_gib": 16,
            "has_vulkan": False,
        }
        settings = {**cfg.DEFAULT_SETTINGS, "max_context_k": 96, "model": "local/Qwen3-8B-Q4_K_M", "context_mode": "tokens"}
        db = get_user_db("clamp_user")
        proj = cfg.normalize_project_schema({"id": "proj_clamp", "name": "防爆测试", "system_prompt": "系统提示"})
        db.save_project(proj)
        chat = db.create_chat("chat_clamp", "proj_clamp", title="防爆测试")
        cid = chat["id"]
        pid = ""
        for idx in range(16):
            role = "user" if idx % 2 == 0 else "assistant"
            txt = f"第{idx}轮：" + ("长篇战术战斗与环境描写段落。" * 45)
            pid = db.append_node(cid, pid, role, txt, txt)

        with (
            patch("backend.core.context_guard.get_hardware_snapshot_sync", return_value=hw_8gb),
            patch("backend.engines.llama_manager.ACTIVE_LLAMA_CTX", 0),
            patch("backend.engines.supervisor.get_discovered_models_snapshot", return_value={}),
        ):
            win = compute_effective_context_window(settings, proj, model_id="local/Qwen3-8B-Q4_K_M")
            self.assertEqual(win["effective_max_tokens"], 8192)
            self.assertTrue(win["clamped_by_engine"])

            # Verify BOTH tokens mode AND turns mode strictly stay inside prompt_budget_tokens
            for c_mode in ("tokens", "turns"):
                s_mode = {**settings, "context_mode": c_mode, "context": 16, "max_context_turns": 16}
                _, log_snap, _ = asyncio.run(
                    assemble_kv_friendly_prompt(
                        db=db,
                        username="clamp_user",
                        project_data=proj,
                        chat_data=db.get_chat_full(cid),
                        settings=s_mode,
                        user_display_text="继续推进剧情",
                        turn_images=[],
                        turn_char_cards=[],
                        model_id="local/Qwen3-8B-Q4_K_M",
                    )
                )
                self.assertTrue(log_snap["context_window"]["clamped_by_engine"])
                self.assertLessEqual(log_snap["estimated_context_tokens"], win["prompt_budget_tokens"])

    def test_remote_api_not_clamped_by_local_vram(self) -> None:
        hw_8gb = {
            "has_nvidia": True,
            "gpu_name": "RTX 4060 8GB",
            "vram_total_mib": 8192,
            "vram_free_mib": 7500,
            "ram_total_gib": 16,
            "has_vulkan": False,
        }
        settings = {**cfg.DEFAULT_SETTINGS, "max_context_k": 128, "model": "gpt-4o"}
        with patch("backend.core.context_guard.get_hardware_snapshot_sync", return_value=hw_8gb):
            win = compute_effective_context_window(
                settings,
                {},
                model_id="gpt-4o",
                endpoint={"is_local": False, "engine": "openai"},
            )
            self.assertEqual(win["effective_max_tokens"], 128 * 1024)
            self.assertFalse(win["clamped_by_engine"])

    def test_background_auto_summarize_triggers_at_75_percent_and_respects_toggle(self) -> None:
        self.client.post(
            "/api/settings",
            json={
                "base_url": "https://api.example.com/v1",
                "api_key": "sk-test-auto",
                "model": "gpt-4o-mini",
                "context_mode": "tokens",
                "max_context_k": 8,
                "max_tokens": 2048,
                "auto_summarize": True,
            },
            headers=self.hdr,
        )
        db = get_user_db("player")
        chat = db.create_chat("chat_auto_sum", "proj_fast_trpg", title="自动压缩测试")
        cid = chat["id"]
        pid = ""
        for idx in range(10):
            role = "user" if idx % 2 == 0 else "assistant"
            txt = f"第{idx}幕：" + ("角色潜入废墟仓库并排查防线细节与装备变化记录。" * 24)
            pid = db.append_node(cid, pid, role, txt, txt)

        before_tok = self.client.get(f"/api/chats/{cid}").json()["context_tokens_est"]
        self.assertGreater(before_tok, 4608)

        # Pure threshold checks: disabled toggle and below-75% must NOT trigger
        win_8k = {"auto_summarize_threshold_tokens": 4608}
        self.assertFalse(
            should_auto_summarize(total_messages=12, summarized_count=0, estimated_tokens=5000, context_window=win_8k, enabled=False)
        )
        self.assertFalse(
            should_auto_summarize(total_messages=12, summarized_count=0, estimated_tokens=3000, context_window=win_8k, enabled=True)
        )

        call_count = {"n": 0}

        async def _fake_stream(**kwargs):
            call_count["n"] += 1
            if call_count["n"] == 1:
                yield SimpleNamespace(text="主控继续推进：潜入者已穿过北侧走廊。", thinking="", cache_read_tokens=0)
            else:
                yield SimpleNamespace(text="自动前情摘要：小队潜入仓库外围并完成侦察。", thinking="", cache_read_tokens=0)

        with patch("backend.api.chats.stream_via_endpoint", side_effect=_fake_stream):
            with self.client.stream(
                "POST",
                "/api/chat/stream",
                json={"chat_id": cid, "content": "继续向前推进侦察", "model": "gpt-4o-mini", "auto_summarize": True},
                headers=self.hdr,
            ) as resp:
                self.assertEqual(resp.status_code, 200)
                sse_body = "".join(chunk.decode("utf-8", errors="ignore") if isinstance(chunk, bytes) else chunk for chunk in resp.iter_text())
            self.assertIn('"auto_summarize_scheduled": true', sse_body)

            for _ in range(30):
                after = self.client.get(f"/api/chats/{cid}").json()
                if after.get("summary"):
                    break
                time.sleep(0.05)

        after_chat = self.client.get(f"/api/chats/{cid}").json()
        self.assertIn("自动前情摘要", after_chat["summary"])
        self.assertGreater(after_chat["summarized_count"], 0)
        self.assertLess(after_chat["context_tokens_est"], before_tok)
