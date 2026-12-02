# -*- coding: utf-8 -*-
"""Tests for the universal data-driven interactive setup_deck module & SWAT2 standardization."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi.testclient import TestClient

import backend.config as cfg
import backend.core.auth as core_auth
import backend.core.security as sec
from backend.api.trpg import list_setup_deck_templates
from backend.app import create_app
from backend.config import normalize_project_schema
from backend.content.catalog import ensure_default_projects_in_db
from backend.content.swat2_preset import build_swat2_campaign
from backend.core.card_codec import project_to_st_card_v3, st_card_to_project
from backend.storage.db import UserDatabase, reset_db_cache
from backend.trpg.formula_engine import build_swat2_rule_engine, extract_rule_context
from backend.trpg.setup_deck import (
    build_fantasy_setup_deck,
    build_fast_trpg_setup_deck,
    build_fast_trpg_setup_deck_en,
    build_swat2_setup_deck,
    build_swat2_setup_deck_en,
    normalize_setup_deck,
    render_setup_deck_prompt,
)


class SetupDeckTests(unittest.TestCase):
    def test_swat2_setup_deck_renders_and_integrates_with_rule_engine(self) -> None:
        deck = build_swat2_setup_deck()
        self.assertTrue(deck["enabled"])
        self.assertEqual(len(deck["sections"]), 10)

        # Classic Mode must appear first and be the default in both ZH and EN decks
        pm_zh = next(s for s in deck["sections"] if s["id"] == "play_mode")
        self.assertEqual(pm_zh["default_option_id"], "classic")
        self.assertEqual([o["id"] for o in pm_zh["options"]], ["classic", "guard_infiltrate"])
        self.assertIn("经典双阵营对抗模式", render_setup_deck_prompt(deck))

        deck_en = build_swat2_setup_deck_en()
        pm_en = next(s for s in deck_en["sections"] if s["id"] == "play_mode")
        self.assertEqual(pm_en["default_option_id"], "classic")
        self.assertEqual([o["id"] for o in pm_en["options"]], ["classic", "guard_infiltrate"])
        self.assertIn("Classic Dual-Faction Confrontation", render_setup_deck_prompt(deck_en))

        # Default SWAT2 Guard + Yuzuki: Fog-of-War & Decisive Enemy rules present; SWAT cannot script enemy infil_style
        prompt_default = render_setup_deck_prompt(
            deck,
            {"faction": "swat", "play_mode": "guard_infiltrate", "player_role": "swat2", "difficulty": "困难"},
        )
        self.assertIn("守卫·潜入歼灭模式", prompt_default)
        self.assertIn("結月", prompt_default)
        self.assertIn("困难难度", prompt_default)
        self.assertIn("战争迷雾", prompt_default)
        self.assertIn("果断", prompt_default)
        self.assertNotIn("我方潜入流派", prompt_default)
        self.assertNotIn("敌方进攻方式", prompt_default)

        # Villain in guard_infiltrate CAN pick own infil_style & enemy_intent
        prompt_villain_guard = render_setup_deck_prompt(
            deck,
            {
                "faction": "villain",
                "play_mode": "guard_infiltrate",
                "infil_style": "solo_stealth",
                "enemy_intent": "capture",
                "player_role": "villain2",
            },
        )
        self.assertIn("单人潜行暗杀", prompt_villain_guard)
        self.assertIn("活捉凌辱流", prompt_villain_guard)

        # POV 3rd-person subtitle no longer says 全知
        pov_sec = next(s for s in deck["sections"] if s["id"] == "pov")
        third_opt = next(o for o in pov_sec["options"] if o["id"] == "第三人称")
        self.assertNotIn("全知", third_opt.get("subtitle", ""))

        ctx = extract_rule_context(
            build_swat2_rule_engine(),
            [{"id": "u1", "role": "user", "content": prompt_default, "prompt_content": prompt_default}],
            None,
        )
        self.assertEqual(ctx["attributes"]["敏捷"], "A")
        self.assertEqual(ctx["attributes"]["力量"], "C")
        self.assertEqual(ctx["game_difficulty"], "困难")
        self.assertEqual(ctx["play_mode"], "guard_infiltrate")
        self.assertEqual(ctx["faction"], "swat")

        # Classic Villain + Rook + Custom Mission
        prompt_villain = render_setup_deck_prompt(
            deck,
            {"faction": "villain", "play_mode": "classic", "player_role": "villain1", "mission": "custom_mission_classic"},
            custom_values={"mission": {"title": "黑牢突围", "env": "地下水牢"}},
            notes="敌人有夜视巡逻犬",
        )
        self.assertIn("经典双阵营对抗模式", prompt_villain)
        self.assertIn("「首领」鲁克", prompt_villain)
        self.assertIn("黑牢突围", prompt_villain)
        self.assertIn("敌人有夜视巡逻犬", prompt_villain)

        ctx_v = extract_rule_context(
            build_swat2_rule_engine(),
            [{"id": "u1", "role": "user", "content": prompt_villain, "prompt_content": prompt_villain}],
            None,
        )
        self.assertEqual(ctx_v["faction"], "villain")
        self.assertEqual(ctx_v["play_mode"], "classic")
        self.assertEqual(ctx_v["attributes"]["力量"], "S")

    def test_normalization_hydration_and_user_override(self) -> None:
        swat2 = build_swat2_campaign()
        self.assertTrue(swat2["setup_deck"]["enabled"])

        # Legacy card without setup_deck gets auto-hydrated
        legacy = normalize_project_schema({"id": "camp_swat_defeat_2", "name": "特警败北模拟器2"})
        self.assertTrue(legacy["setup_deck"]["enabled"])
        self.assertGreaterEqual(len(legacy["setup_deck"]["sections"]), 8)

        # Explicitly disabling setup_deck overrides auto-hydration
        disabled = normalize_project_schema({**swat2, "setup_deck": {**swat2["setup_deck"], "enabled": False}})
        self.assertFalse(disabled["setup_deck"]["enabled"])

        # Custom card with Fantasy Setup Deck + V3 Card roundtrip
        fantasy_deck = normalize_setup_deck(build_fantasy_setup_deck())
        fantasy_deck["header"]["title"] = "自定义奇幻开局标题"
        proj = normalize_project_schema({"id": "proj_custom_deck", "name": "奇幻自定义卡", "setup_deck": fantasy_deck})
        exported = project_to_st_card_v3(proj)
        imported = st_card_to_project(exported)
        self.assertTrue(imported["setup_deck"]["enabled"])
        self.assertEqual(imported["setup_deck"]["header"]["title"], "自定义奇幻开局标题")

    def test_setup_deck_templates_route(self) -> None:
        res = list_setup_deck_templates(username="player")
        self.assertEqual(res["status"], "ok")
        self.assertGreaterEqual(len(res["templates"]), 4)
        ids = [t["id"] for t in res["templates"]]
        self.assertIn("fast_trpg_setup", ids)
        self.assertIn("swat2_setup", ids)
        self.assertIn("fantasy_setup", ids)

    def test_fast_trpg_setup_deck_bilingual_and_clean(self) -> None:
        zh = build_fast_trpg_setup_deck()
        en = build_fast_trpg_setup_deck_en()
        self.assertTrue(zh["enabled"])
        self.assertTrue(en["enabled"])
        self.assertNotIn("旅人", repr(zh))
        self.assertNotIn("旅人", repr(en))

        zh_sec_ids = [s["id"] for s in zh["sections"]]
        en_sec_ids = [s["id"] for s in en["sections"]]
        self.assertEqual(zh_sec_ids, en_sec_ids)
        self.assertEqual(zh_sec_ids, ["world", "protagonist", "tone", "difficulty", "pov"])

        for s_zh, s_en in zip(zh["sections"], en["sections"]):
            self.assertEqual(
                [o["id"] for o in s_zh["options"]],
                [o["id"] for o in s_en["options"]],
            )

        p_default = render_setup_deck_prompt(zh)
        self.assertIn("圣女与暗巷", p_default)
        self.assertIn("贴合当前剧本", p_default)

        p_custom_zh = render_setup_deck_prompt(
            zh,
            selections={"world": "custom_world", "protagonist": "custom_hero", "pov": "first"},
            custom_values={
                "world": {"world_setting": "赛博玄幻都市", "opening_hook": "雨夜天台拦截灵能走私船"},
                "protagonist": {"hero_name": "沈夜", "hero_traits": "退役夜巡官，左臂装有符文义肢"},
            },
            notes="开局敌我双方信息不对称",
        )
        self.assertIn("赛博玄幻都市", p_custom_zh)
        self.assertIn("雨夜天台拦截灵能走私船", p_custom_zh)
        self.assertIn("沈夜", p_custom_zh)
        self.assertIn("开局敌我双方信息不对称", p_custom_zh)

        p_custom_en = render_setup_deck_prompt(
            en,
            selections={"world": "custom_world", "protagonist": "custom_hero", "pov": "first"},
            custom_values={
                "world": {"world_setting": "Clockwork Empire", "opening_hook": "Clocktower sabotage at midnight"},
                "protagonist": {"hero_name": "Rowan", "hero_traits": "Disgraced artificer with brass goggles"},
            },
        )
        self.assertIn("Clockwork Empire", p_custom_en)
        self.assertIn("Rowan", p_custom_en)

    def test_ensure_default_projects_upgrades_unmodified_fast_trpg_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db1 = UserDatabase(Path(tmpdir) / "u1")
            try:
                db1.save_project({
                    "id": "proj_fast_trpg",
                    "name": "极速跑团",
                    "category": "极速跑团",
                    "user_customized": False,
                })
                ensure_default_projects_in_db(db1)
                upgraded = db1.get_project("proj_fast_trpg")
                assert upgraded is not None
                self.assertTrue(upgraded["setup_deck"]["enabled"])
                self.assertEqual(len(upgraded["setup_deck"]["sections"]), 5)
                self.assertTrue(upgraded["guided_meta"]["skip_auto_opening"])
                self.assertFalse(upgraded["user_customized"])
            finally:
                db1.close()

            db2 = UserDatabase(Path(tmpdir) / "u2")
            try:
                db2.save_project({
                    "id": "proj_fast_trpg",
                    "name": "我的自改极速跑团",
                    "category": "极速跑团",
                    "user_customized": True,
                })
                ensure_default_projects_in_db(db2)
                untouched = db2.get_project("proj_fast_trpg")
                assert untouched is not None
                self.assertFalse(untouched["setup_deck"]["enabled"])
                self.assertEqual(untouched["name"], "我的自改极速跑团")
            finally:
                db2.close()

    def test_integrate_five_campaigns_migration(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db = UserDatabase(Path(tmpdir) / "u_mig")
            try:
                # 1. Unmodified camp_swordspy with untouched auto-opening chat (0 user msgs) -> removed
                db.save_project({"id": "camp_swordspy", "name": "太虚劫：魔宗暗桩", "user_customized": False})
                db.create_chat(
                    chat_id="c_empty",
                    project_id="camp_swordspy",
                    title="太虚劫",
                    init_messages=[{"id": "o1", "role": "assistant", "content": "开场白", "is_opening": True}],
                )
                # 2. Unmodified camp_ashbell with played chat (has user msg) -> migrated to proj_default
                db.save_project({"id": "camp_ashbell", "name": "灰雾钟楼：圣女与审讯官", "user_customized": False})
                db.create_chat(
                    chat_id="c_played",
                    project_id="camp_ashbell",
                    title="游玩中",
                    init_messages=[
                        {"id": "o2", "role": "assistant", "content": "开场", "is_opening": True},
                        {"id": "u2", "role": "user", "content": "拔剑警惕"},
                    ],
                )
                # 3. User-customized camp_fogport -> preserved untouched
                db.save_project({"id": "camp_fogport", "name": "魔改雾港", "user_customized": True})

                ensure_default_projects_in_db(db)

                pids = {p["id"] for p in db.list_projects()}
                self.assertNotIn("camp_swordspy", pids)
                self.assertNotIn("camp_ashbell", pids)
                self.assertIn("camp_fogport", pids)
                self.assertIsNone(db.get_chat_full("c_empty"))
                migrated = db.get_chat_full("c_played")
                assert migrated is not None
                self.assertEqual(migrated["project_id"], "proj_default")
                self.assertEqual(migrated["variables"]["_scenario_id"], "camp_ashbell")
                self.assertEqual(len(migrated["messages"]), 2)
            finally:
                db.close()

    def test_fast_trpg_create_chat_skips_auto_opening(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        data_dir = Path(tmp.name) / "data"
        users_dir = data_dir / "users"
        users_dir.mkdir(parents=True, exist_ok=True)
        saved = {
            "cfg_data": cfg.DATA_DIR,
            "cfg_users": cfg.USERS_DIR,
            "cfg_ufile": cfg.USERS_FILE,
            "cfg_sfile": cfg.SESSIONS_FILE,
            "sec_users": sec.USERS_DIR,
            "auth_ufile": core_auth.USERS_FILE,
            "auth_sfile": core_auth.SESSIONS_FILE,
        }
        cfg.DATA_DIR = data_dir
        cfg.USERS_DIR = users_dir
        cfg.USERS_FILE = data_dir / "users.json"
        cfg.SESSIONS_FILE = data_dir / "sessions.json"
        sec.USERS_DIR = users_dir
        core_auth.USERS_FILE = data_dir / "users.json"
        core_auth.SESSIONS_FILE = data_dir / "sessions.json"
        core_auth.SESSIONS.clear()
        reset_db_cache()
        try:
            app = create_app()
            with TestClient(app) as client:
                hdr = {"Origin": "http://testserver"}
                projs = {p["id"]: p for p in client.get("/api/projects").json()}
                self.assertTrue(projs["proj_fast_trpg"]["setup_deck"]["enabled"])
                resp = client.post(
                    "/api/chats",
                    json={"project_id": "proj_fast_trpg", "include_opening": True},
                    headers=hdr,
                )
                self.assertEqual(resp.status_code, 200)
                chat = resp.json()
                self.assertEqual(chat["messages"], [])
        finally:
            core_auth.SESSIONS.clear()
            reset_db_cache()
            cfg.DATA_DIR = saved["cfg_data"]
            cfg.USERS_DIR = saved["cfg_users"]
            cfg.USERS_FILE = saved["cfg_ufile"]
            cfg.SESSIONS_FILE = saved["cfg_sfile"]
            sec.USERS_DIR = saved["sec_users"]
            core_auth.USERS_FILE = saved["auth_ufile"]
            core_auth.SESSIONS_FILE = saved["auth_sfile"]
            tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
