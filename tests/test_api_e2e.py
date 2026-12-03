# -*- coding: utf-8 -*-
"""End-to-end FastAPI TestClient verification in an isolated temp workspace."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = str(Path(__file__).resolve().parent.parent)
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from fastapi.testclient import TestClient

import backend.config as cfg
import backend.core.auth as core_auth
import backend.core.security as sec
import backend.storage.backup as bkp
from backend.app import create_app
from backend.content.catalog import get_advanced_trpg_scenario, resolve_effective_project_for_chat
from backend.content.swat2_preset import SWAT2_SYSTEM_PROMPT
from backend.storage.db import get_user_db, reset_db_cache


class ApiE2ETests(unittest.TestCase):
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

    def test_full_api_smoke_flow(self) -> None:
        r_root = self.client.get("/")
        self.assertEqual(r_root.status_code, 200)
        self.assertIn("/static/assets/", r_root.text)

        r_ver = self.client.get("/api/system/version")
        self.assertEqual(r_ver.status_code, 200)
        self.assertEqual(cfg.APP_VERSION, "2.1.1")
        self.assertEqual(r_ver.json()["version"], cfg.APP_VERSION)
        from backend.core.updater import compare_versions
        self.assertGreater(compare_versions("2.1.1", "2.1"), 0)
        self.assertGreater(compare_versions("2.1.1", "2.1b"), 0)
        self.assertGreater(compare_versions("2.1b", "2.1"), 0)
        self.assertGreater(compare_versions("2.1c", "2.1b"), 0)
        self.assertGreater(compare_versions("2.2", "2.1.1"), 0)
        self.assertGreater(compare_versions("2.1", "alpha 2.0"), 0)

        r_pre = self.client.get("/api/system/preflight")
        self.assertEqual(r_pre.status_code, 200)
        self.assertIn("hardware", r_pre.json())

        # Explore returns ONLY SWAT2 as standalone flagship card (5 TRPG campaigns integrated in proj_default)
        r_exp = self.client.get("/api/explore")
        self.assertEqual(r_exp.status_code, 200)
        apps = r_exp.json()["apps"]
        self.assertEqual(len(apps), 1)
        self.assertEqual(apps[0]["id"], "camp_swat_defeat_2")

        # Install & verify 特警败北模拟器2 preset + static assets
        r_swat = self.client.post("/api/explore/install", json={"app_id": "camp_swat_defeat_2"}, headers=self.hdr)
        self.assertEqual(r_swat.status_code, 200)
        swat_proj = r_swat.json()["project"]
        self.assertEqual(swat_proj["system_prompt"], SWAT2_SYSTEM_PROMPT)
        for bad_kw in ("警视厅", "SAT-B", "少年武装", "今野秀则", "无护裆", "蓝色修身"):
            self.assertNotIn(bad_kw, swat_proj["system_prompt"])
            self.assertNotIn(bad_kw, swat_proj["description"])
            self.assertNotIn(bad_kw, swat_proj.get("detailed_description", ""))
        self.assertGreaterEqual(len(swat_proj["suffix"]), 80)
        self.assertIn("战争迷雾", swat_proj["suffix"])
        self.assertIn("果断", swat_proj["suffix"])
        self.assertIn("战争迷雾", swat_proj["system_prompt"])
        self.assertFalse(swat_proj["status_panel_enabled"])
        self.assertEqual(swat_proj["guided_meta"]["setup_deck"], "swat2")
        for req_tag in ("BG", "BL", "MOB"):
            self.assertIn(req_tag, swat_proj["tags"])
        swat_chat = self.client.get(f"/api/chats/{r_swat.json()['chat_id']}").json()
        self.assertEqual(len(swat_chat["messages"]), 0)
        self.assertEqual(self.client.get("/static/presets/swat2/cover.jpg").status_code, 200)

        # User edits to an already-installed preset must survive re-clicking "开始游玩" (/api/explore/install)
        edited_payload = dict(swat_proj)
        edited_payload["description"] = "玩家自定义简介测试"
        edited_payload["system_prompt"] = swat_proj["system_prompt"] + "\n# 自定义补充"
        r_save_edit = self.client.post("/api/projects", json=edited_payload, headers=self.hdr)
        self.assertEqual(r_save_edit.status_code, 200)
        self.assertEqual(r_save_edit.json()["project"]["description"], "玩家自定义简介测试")

        r_reinstall = self.client.post("/api/explore/install", json={"app_id": "camp_swat_defeat_2"}, headers=self.hdr)
        self.assertEqual(r_reinstall.status_code, 200)
        self.assertEqual(r_reinstall.json()["project"]["description"], "玩家自定义简介测试")
        self.assertTrue(r_reinstall.json()["project"]["system_prompt"].endswith("# 自定义补充"))

        # Explore preset list has ONLY SWAT2 (the 5 campaigns are integrated into proj_default)
        explore_apps = self.client.get("/api/explore").json()["apps"]
        self.assertEqual([a["id"] for a in explore_apps], ["camp_swat_defeat_2"])

        # /api/trpg/scenarios exposes all 5 complete campaigns in ZH
        sc_res = self.client.get("/api/trpg/scenarios")
        self.assertEqual(sc_res.status_code, 200)
        scenarios_zh = sc_res.json()["scenarios"]
        self.assertEqual(
            [s["id"] for s in scenarios_zh],
            ["camp_ashbell", "camp_fogport", "camp_swordspy", "camp_neon2089", "camp_frontier_party"],
        )

        # Launching camp_ashbell via explore/install or /api/chats attaches it to proj_default cleanly
        r_inst = self.client.post("/api/explore/install", json={"app_id": "camp_ashbell"}, headers=self.hdr)
        self.assertEqual(r_inst.status_code, 200)
        inst_data = r_inst.json()
        self.assertEqual(inst_data["project"]["id"], "proj_default")
        self.assertEqual(inst_data["scenario_id"], "camp_ashbell")
        chat_id = inst_data["chat_id"]
        # Confirm standalone camp_ashbell card was NOT created
        proj_ids = {p["id"] for p in self.client.get("/api/projects").json()}
        self.assertNotIn("camp_ashbell", proj_ids)

        # Roll dice respects bound scenario rulesets (d20 for ashbell, d100 for fogport, 2d6 for neon2089)
        r_roll = self.client.post(
            f"/api/chats/{chat_id}/roll",
            json={"difficulty": 12, "skill": "潜行"},
            headers=self.hdr,
        )
        self.assertEqual(r_roll.status_code, 200)
        self.assertEqual(r_roll.json()["roll"]["ruleset"], "d20")

        c_fog = self.client.post("/api/chats", json={"project_id": "proj_default", "scenario_id": "camp_fogport"}, headers=self.hdr).json()
        r_fog = self.client.post(f"/api/chats/{c_fog['id']}/roll", json={"skill": "侦查"}, headers=self.hdr)
        self.assertEqual(r_fog.status_code, 200)
        self.assertEqual(r_fog.json()["roll"]["ruleset"], "d100")

        c_neon = self.client.post("/api/chats", json={"project_id": "proj_default", "scenario_id": "camp_neon2089"}, headers=self.hdr).json()
        r_neon = self.client.post(f"/api/chats/{c_neon['id']}/roll", json={"skill": "骇入"}, headers=self.hdr)
        self.assertEqual(r_neon.status_code, 200)
        self.assertEqual(r_neon.json()["roll"]["ruleset"], "2d6")

        # Empty proj_default chat + /apply_scenario for camp_frontier_party installs 3 cards, group_config, opening & exact prompt/lore
        empty_def = self.client.post("/api/chats", json={"project_id": "proj_default"}, headers=self.hdr).json()
        self.assertEqual(empty_def["messages"], [])
        applied_res = self.client.post(
            f"/api/chats/{empty_def['id']}/apply_scenario",
            json={"scenario_id": "camp_frontier_party"},
            headers=self.hdr,
        )
        self.assertEqual(applied_res.status_code, 200)
        applied_chat = applied_res.json()["chat"]
        self.assertEqual(applied_chat["variables"]["_scenario_id"], "camp_frontier_party")
        self.assertTrue(applied_chat["group_config"]["enabled"])
        self.assertEqual(len(applied_chat["group_config"]["members"]), 3)
        self.assertEqual(len(applied_chat["messages"]), 1)
        self.assertIn("古天文台", applied_chat["messages"][0]["content"])

        # Runtime resolver injects exact scenario system_prompt & world_book verbatim
        db = get_user_db("player")
        eff = resolve_effective_project_for_chat(db.get_project("proj_default") or {}, applied_chat, lang="zh-CN")
        sc_frontier = get_advanced_trpg_scenario("camp_frontier_party", "zh-CN")
        assert sc_frontier is not None
        self.assertEqual(eff["system_prompt"], sc_frontier["system_prompt"])
        self.assertEqual(eff["world_book"], sc_frontier["world_book"])

        # Clearing history unbinds the scenario cleanly
        cleared = self.client.put(f"/api/chats/{empty_def['id']}", json={"clear_history": True}, headers=self.hdr).json()
        self.assertNotIn("_scenario_id", cleared["variables"])
        self.assertFalse(cleared["group_config"]["enabled"])

        # Models, settings, presets (personas endpoint removed in 2.1)
        self.assertEqual(self.client.get("/api/models").status_code, 200)
        r_set = self.client.get("/api/settings")
        self.assertEqual(r_set.status_code, 200)
        self.assertEqual(r_set.json()["experience_mode"], "simple")
        r_put_s = self.client.post("/api/settings", json={"experience_mode": "pro"}, headers=self.hdr)
        self.assertEqual(r_put_s.status_code, 200)
        self.assertEqual(self.client.get("/api/settings").json()["experience_mode"], "pro")

        self.assertEqual(self.client.get("/api/personas").status_code, 404)
        self.assertEqual(self.client.get("/api/presets").status_code, 200)

        # Switch language to en-US -> built-in projects, scenarios & explore apps switch cleanly, custom cards stay untouched
        r_lang_en = self.client.post("/api/settings", json={"language": "en-US"}, headers=self.hdr)
        self.assertEqual(r_lang_en.status_code, 200)
        en_projs = {p["id"]: p for p in self.client.get("/api/projects").json()}
        self.assertEqual(en_projs["proj_fast_trpg"]["name"], "Quick TRPG")
        self.assertEqual(en_projs["proj_default"]["name"], "Advanced TRPG")
        # Customized camp_swat_defeat_2 from earlier step must preserve user edits across language toggle
        self.assertEqual(en_projs["camp_swat_defeat_2"]["description"], "玩家自定义简介测试")
        en_exp = {p["id"]: p for p in self.client.get("/api/explore").json()["apps"]}
        self.assertEqual(set(en_exp.keys()), {"camp_swat_defeat_2"})
        self.assertEqual(en_exp["camp_swat_defeat_2"]["name"], "SWAT Defeat Simulator 2")
        en_scenarios = {s["id"]: s for s in self.client.get("/api/trpg/scenarios").json()["scenarios"]}
        self.assertEqual(en_scenarios["camp_ashbell"]["name"], "Ashbell Belfry: Saintess & Inquisitor")
        # Customize a project then toggle back to zh-CN -> customized project is preserved
        custom_fast = dict(en_projs["proj_fast_trpg"])
        custom_fast["name"] = "My Custom Fast Card"
        self.client.post("/api/projects", json=custom_fast, headers=self.hdr)
        self.client.post("/api/settings", json={"language": "zh-CN"}, headers=self.hdr)
        zh_projs = {p["id"]: p for p in self.client.get("/api/projects").json()}
        self.assertEqual(zh_projs["proj_fast_trpg"]["name"], "My Custom Fast Card")
        zh_scenarios = {s["id"]: s for s in self.client.get("/api/trpg/scenarios").json()["scenarios"]}
        self.assertEqual(zh_scenarios["camp_ashbell"]["name"], "灰雾钟楼：圣女与审讯官")

        # Create project & chat directly
        r_proj = self.client.post(
            "/api/projects",
            json={"name": "测试自定义剧本", "system_prompt": "测试主持"},
            headers=self.hdr,
        )
        self.assertEqual(r_proj.status_code, 200)
        new_pid = r_proj.json()["project"]["id"]
        r_chat = self.client.post("/api/chats", json={"project_id": new_pid, "title": "测试开局"}, headers=self.hdr)
        self.assertEqual(r_chat.status_code, 200)

        # Cross-origin POST must be blocked by CSRF guard (403)
        r_csrf = self.client.post("/api/settings", json={"theme": "lamplight-light"}, headers={"Origin": "https://evil.example"})
        self.assertEqual(r_csrf.status_code, 403)

        # Register + HttpOnly cookie login
        r_reg = self.client.post("/api/auth/register", json={"username": "admin1", "password": "secretpassword"}, headers=self.hdr)
        self.assertEqual(r_reg.status_code, 200)
        r_login = self.client.post("/api/auth/login", json={"username": "admin1", "password": "secretpassword"}, headers=self.hdr)
        self.assertEqual(r_login.status_code, 200)
        set_cookie = r_login.headers.get("set-cookie", "").lower()
        self.assertIn("session_token=", set_cookie)
        self.assertIn("httponly", set_cookie)

        # Video upload, Range/stream fetch, gallery listing, and cleanup
        sample_mp4 = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + b"VIDEO_DATA" * 8
        r_vid = self.client.post(
            "/api/gallery/upload_video",
            files={"file": ("clip.mp4", sample_mp4, "video/mp4")},
            data={"folder": "视频素材"},
            headers=self.hdr,
        )
        self.assertEqual(r_vid.status_code, 200)
        vid_info = r_vid.json()
        self.assertTrue(vid_info["id"].startswith("vid_"))
        self.assertEqual(vid_info["media_type"], "video")

        r_vid_get = self.client.get(vid_info["url"])
        self.assertEqual(r_vid_get.status_code, 200)
        self.assertEqual(r_vid_get.content, sample_mp4)

        gal = self.client.get("/api/gallery").json()
        self.assertTrue(any(g["id"] == vid_info["id"] and g.get("media_type") == "video" for g in gal))

        r_vid_del = self.client.delete(f"/api/gallery/{vid_info['id']}", headers=self.hdr)
        self.assertEqual(r_vid_del.status_code, 200)
        self.assertEqual(self.client.get(vid_info["url"]).status_code, 404)


if __name__ == "__main__":
    unittest.main()
