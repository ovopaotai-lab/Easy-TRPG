# -*- coding: utf-8 -*-
"""Tests for mid-thinking stall/loop recovery, tag sanitization, cancellation safety, and Gemini 2.5 Pro budget."""
from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import backend.api.chats as chats_api
import backend.config as cfg
import backend.core.auth as core_auth
import backend.core.security as sec
from backend.app import create_app
from backend.core.prompt_builder import assemble_kv_friendly_prompt
from backend.providers.base import StreamDelta
from backend.providers.gemini_adapter import build_gemini_payload
from backend.storage.db import UserDatabase, reset_db_cache
from backend.trpg.stream_parser import build_prompt_frozen_content, strip_thinking_blocks


class ThinkingRecoveryUnitTests(unittest.TestCase):
    def test_strip_thinking_handles_closed_unclosed_and_orphan(self) -> None:
        self.assertEqual(strip_thinking_blocks("<think>a</think>Body"), "Body")
        self.assertEqual(strip_thinking_blocks("<think>truncated mid thought"), "")
        self.assertEqual(strip_thinking_blocks("Prefix</think>\nClean body"), "Clean body")
        self.assertEqual(build_prompt_frozen_content("<think>only thought"), "")

    def test_gemini_25_pro_non_zero_budget_when_thinking_disabled(self) -> None:
        body_pro = build_gemini_payload(
            model="gemini-2.5-pro",
            messages=[{"role": "user", "content": "Hello"}],
            params={},
            think_enabled=False,
            thinking_budget=1024,
        )
        self.assertEqual(body_pro["generationConfig"]["thinkingConfig"]["thinkingBudget"], 128)
        self.assertFalse(body_pro["generationConfig"]["thinkingConfig"]["includeThoughts"])

        body_flash = build_gemini_payload(
            model="gemini-2.5-flash",
            messages=[{"role": "user", "content": "Hello"}],
            params={},
            think_enabled=False,
            thinking_budget=1024,
        )
        self.assertEqual(body_flash["generationConfig"]["thinkingConfig"]["thinkingBudget"], 0)

    def test_prompt_builder_skips_empty_think_only_assistant_history(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            old_cfg_u, old_sec_u = cfg.USERS_DIR, sec.USERS_DIR
            cfg.USERS_DIR = Path(tmp)
            sec.USERS_DIR = Path(tmp)
            reset_db_cache()
            try:
                db = UserDatabase("p_think_hist")
                try:
                    proj = {"id": "proj_fast_trpg", "name": "Fast TRPG", "system_prompt": "Sys"}
                    chat = {
                        "id": "c_hist",
                        "variables": {},
                        "messages": [
                            {"id": "u1", "role": "user", "content": "Turn 1", "prompt_content": "Turn 1"},
                            {"id": "a_bad", "role": "assistant", "content": "<think>broken", "prompt_content": ""},
                            {"id": "a_good", "role": "assistant", "content": "Valid reply", "prompt_content": "Valid reply"},
                        ],
                    }
                    assembled, _, _ = asyncio.run(
                        assemble_kv_friendly_prompt(
                            db=db,
                            username="p_think_hist",
                            project_data=proj,
                            chat_data=chat,
                            settings=db.get_settings(),
                            user_display_text="Turn 2",
                            turn_images=[],
                            turn_char_cards=[],
                        )
                    )
                    asst_msgs = [m["content"] for m in assembled if m["role"] == "assistant"]
                    self.assertEqual(asst_msgs, ["Valid reply"])
                finally:
                    db.close()
            finally:
                reset_db_cache()
                cfg.USERS_DIR = old_cfg_u
                sec.USERS_DIR = old_sec_u


class ThinkingRecoveryStreamTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name) / "data"
        self.users_dir = self.data_dir / "users"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.users_dir.mkdir(parents=True, exist_ok=True)

        self._saved = {
            "cfg_data": cfg.DATA_DIR,
            "cfg_users": cfg.USERS_DIR,
            "cfg_ufile": cfg.USERS_FILE,
            "cfg_sfile": cfg.SESSIONS_FILE,
            "sec_users": sec.USERS_DIR,
            "auth_ufile": core_auth.USERS_FILE,
            "auth_sfile": core_auth.SESSIONS_FILE,
            "stream_fn": chats_api.stream_via_endpoint,
            "discover_fn": chats_api.discover_local_models,
            "first_to": chats_api.STREAM_FIRST_TOKEN_TIMEOUT,
            "idle_to": chats_api.STREAM_CHUNK_IDLE_TIMEOUT,
            "local_idle_to": chats_api.STREAM_LOCAL_CHUNK_IDLE_TIMEOUT,
        }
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

        async def _noop_discover(*_a, **_kw):
            return []

        chats_api.discover_local_models = _noop_discover
        self.client.post(
            "/api/settings",
            json={
                "base_url": "https://api.example.invalid/v1",
                "api_key": "test-key",
                "model": "mock-model",
                "auto_summarize": False,
            },
            headers=self.hdr,
        )

    def tearDown(self) -> None:
        chats_api.stream_via_endpoint = self._saved["stream_fn"]
        chats_api.discover_local_models = self._saved["discover_fn"]
        chats_api.STREAM_FIRST_TOKEN_TIMEOUT = self._saved["first_to"]
        chats_api.STREAM_CHUNK_IDLE_TIMEOUT = self._saved["idle_to"]
        chats_api.STREAM_LOCAL_CHUNK_IDLE_TIMEOUT = self._saved["local_idle_to"]
        chats_api.ACTIVE_BG_TASKS.clear()
        chats_api.ACTIVE_PARTIAL_TEXT.clear()
        chats_api.ACTIVE_STATUS_TEXT.clear()
        chats_api.ACTIVE_LAST_ERROR.clear()
        chats_api.CANCEL_REASON.clear()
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
        self._tmp.cleanup()

    def _parse_sse(self, text: str) -> list[dict]:
        evs = []
        for ln in text.splitlines():
            if ln.startswith("data:"):
                try:
                    evs.append(json.loads(ln[5:].strip()))
                except Exception:
                    pass
        return evs

    def test_long_thinking_over_3000_chars_completes(self) -> None:
        long_think = "".join(
            f"Step {i}: checking door hinges, ambient sound, and guard patrol timing #{i}.\n"
            for i in range(60)
        )  # > 4000 unique chars (> old 2252 freeze cap)

        async def _mock_stream(**_kw):
            yield StreamDelta(thinking=long_think[:2000])
            yield StreamDelta(thinking=long_think[2000:])
            yield StreamDelta(text="The heavy iron door swings open cleanly.")

        chats_api.stream_via_endpoint = _mock_stream
        cid = self.client.post("/api/chats", json={"project_id": "proj_default"}, headers=self.hdr).json()["id"]
        resp = self.client.post(
            "/api/chat/stream",
            json={"chat_id": cid, "content": "Open the door", "cot_enabled": True},
            headers=self.hdr,
        )
        self.assertEqual(resp.status_code, 200)
        evs = self._parse_sse(resp.text)
        self.assertTrue(any(e.get("done") for e in evs))
        chat = self.client.get(f"/api/chats/{cid}").json()
        self.assertIn("The heavy iron door swings open cleanly.", chat["messages"][-1]["content"])

    def test_think_only_output_auto_retries_direct_mode_and_succeeds(self) -> None:
        calls: list[bool] = []

        async def _mock_stream(**kw):
            te = bool(kw.get("think_enabled"))
            calls.append(te)
            if te:
                yield StreamDelta(thinking="Stuck only in reasoning...")
            else:
                yield StreamDelta(text="Direct mode narrative reply.")

        chats_api.stream_via_endpoint = _mock_stream
        cid = self.client.post("/api/chats", json={"project_id": "proj_default"}, headers=self.hdr).json()["id"]
        resp = self.client.post(
            "/api/chat/stream",
            json={"chat_id": cid, "content": "Look around", "cot_enabled": True},
            headers=self.hdr,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(calls, [True, False])
        evs = self._parse_sse(resp.text)
        self.assertTrue(any(e.get("done") for e in evs))
        chat = self.client.get(f"/api/chats/{cid}").json()
        self.assertEqual(chat["messages"][-1]["content"], "Direct mode narrative reply.")

    def test_stalled_thinking_stream_times_out_and_recovers(self) -> None:
        chats_api.STREAM_FIRST_TOKEN_TIMEOUT = 1.0
        chats_api.STREAM_CHUNK_IDLE_TIMEOUT = 0.25
        chats_api.STREAM_LOCAL_CHUNK_IDLE_TIMEOUT = 0.25
        calls: list[bool] = []

        async def _mock_stream(**kw):
            te = bool(kw.get("think_enabled"))
            calls.append(te)
            if te:
                yield StreamDelta(thinking="Partial thought before stall...")
                await asyncio.sleep(5.0)
            else:
                yield StreamDelta(text="Recovered after stall.")

        chats_api.stream_via_endpoint = _mock_stream
        cid = self.client.post("/api/chats", json={"project_id": "proj_default"}, headers=self.hdr).json()["id"]
        resp = self.client.post(
            "/api/chat/stream",
            json={"chat_id": cid, "content": "Investigate", "cot_enabled": True},
            headers=self.hdr,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(calls, [True, False])
        evs = self._parse_sse(resp.text)
        self.assertTrue(any(e.get("done") for e in evs))
        chat = self.client.get(f"/api/chats/{cid}").json()
        self.assertEqual(chat["messages"][-1]["content"], "Recovered after stall.")
        self.assertFalse(chat["is_generating"])

    def test_superseded_cancellation_preserves_history_and_new_task(self) -> None:
        async def _run_scenario():
            started_first = asyncio.Event()
            release_second = asyncio.Event()

            async def _mock_stream(**kw):
                msgs = kw.get("messages") or []
                last_txt = str(msgs[-1].get("content") or "")
                if "FIRST" in last_txt:
                    yield StreamDelta(thinking="Halfway thinking that must not pollute DB...")
                    started_first.set()
                    await asyncio.sleep(5.0)
                else:
                    await release_second.wait()
                    yield StreamDelta(text="Second turn clean reply.")

            chats_api.stream_via_endpoint = _mock_stream
            db = UserDatabase("player")
            try:
                chat = db.create_chat("c_race", "proj_fast_trpg", "Race Test")

                async def _consume(resp):
                    chunks = []
                    async for part in resp.body_iterator:
                        chunks.append(part.decode("utf-8", errors="ignore") if isinstance(part, bytes) else str(part))
                    return "".join(chunks)

                resp1 = await chats_api.stream_trpg_generation(
                    username="player",
                    chat_id=chat["id"],
                    user_text="FIRST",
                    model_id="mock-model",
                    raw_images=[],
                    turn_cards=[],
                    cot_override=True,
                )
                t1 = asyncio.create_task(_consume(resp1))
                await started_first.wait()

                resp2 = await chats_api.stream_trpg_generation(
                    username="player",
                    chat_id=chat["id"],
                    user_text="SECOND",
                    model_id="mock-model",
                    raw_images=[],
                    turn_cards=[],
                    mode="regenerate",
                    cot_override=False,
                )
                # While task 2 is running, task 1's finally MUST NOT remove task 2 from ACTIVE_BG_TASKS
                self.assertIn(chat["id"], chats_api.ACTIVE_BG_TASKS)
                release_second.set()
                await asyncio.gather(t1, _consume(resp2))
                full = db.get_chat_full(chat["id"])
                assert full is not None
                self.assertEqual(len(full["messages"]), 2)
                self.assertEqual(full["messages"][-1]["content"], "Second turn clean reply.")
                self.assertNotIn("Halfway thinking", repr(full))
            finally:
                db.close()

        asyncio.run(_run_scenario())


if __name__ == "__main__":
    unittest.main()
