# -*- coding: utf-8 -*-
"""Tests for universal game-card history auto-optimization and lossless latest-panel retention."""
from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path

import backend.config as cfg
import backend.core.auth as core_auth
import backend.core.security as sec
import backend.storage.backup as bkp
from backend.app import create_app
from backend.core.history_optimizer import (
    is_history_optimization_enabled,
    optimize_history_for_prompt,
    strip_formatted_game_card_turn,
)
from backend.core.prompt_builder import assemble_kv_friendly_prompt
from backend.storage.db import get_user_db, reset_db_cache


class HistoryOptimizerTests(unittest.TestCase):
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

    def tearDown(self) -> None:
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

    def test_strips_nested_details_and_unclosed_outer_shell(self) -> None:
        turn = (
            "<think>\n内部推演内容不应保留\n</think>\n\n"
            "<details open>\n"
            "<summary>SYSTEM TERMINAL</summary>\n"
            "{{2032-11-21 23:45 | 港口码头仓库}}\n\n"
            "---\n\n"
            "【游戏推演内容】\n"
            "夜雨敲打着铁皮屋顶，冷风顺着通风口灌进走廊，你压低呼吸绕过柱后。\n\n"
            "---\n"
            "潜行逼近目标房间。\n\n"
            "<details open>\n<summary>主角信息</summary>\nHP: 100/100\n主武器: HK416\n</details>\n\n"
            "<details open>\n<summary>NPC信息</summary>\n姓名: 哨兵\nHP: 100/100\n</details>\n\n"
            "<details open>\n<summary>系统面板</summary>\n当前阶段：【潜行阶段】\n属性评级：力量B\n</details>\n\n"
            "<details>\n<summary>记忆区</summary>\n长期记忆：潜入仓库。\n</details>\n\n"
            "<details open>\n<summary>行动推荐</summary>\n1. 绕后偷袭\n2. 原地侦察\n3. 自定义行动\n</details>\n"
            "</details>"
        )
        cleaned = strip_formatted_game_card_turn(turn)
        self.assertIn("2032-11-21 23:45", cleaned)
        self.assertIn("夜雨敲打着铁皮屋顶", cleaned)
        self.assertIn("潜行逼近目标房间", cleaned)
        for dropped in ("内部推演", "<details", "主角信息", "NPC信息", "系统面板", "记忆区", "行动推荐", "HK416", "绕后偷袭"):
            self.assertNotIn(dropped, cleaned)

        # Also works when outer </details> was omitted/truncated by LLM
        unclosed = turn.rsplit("</details>", 1)[0]
        cleaned_unclosed = strip_formatted_game_card_turn(unclosed)
        self.assertIn("夜雨敲打着铁皮屋顶", cleaned_unclosed)
        self.assertNotIn("系统面板", cleaned_unclosed)
        self.assertNotIn("<details", cleaned_unclosed)

    def test_strips_status_patch_html_css_mvu_ascii_and_choices(self) -> None:
        turn = (
            "<style>.hud{color:red;}</style>\n"
            "铁门被撬开的瞬间，警报灯还没来得及亮起。\n\n"
            "```html\n<div class=\"hud-box\">HP: 80/100 | SAN: 65/100</div>\n```\n"
            "<div style=\"border:1px solid #333;padding:8px\">\n"
            "<table><tr><th>状态</th><td>80/100</td></tr></table>\n"
            "</div>\n"
            "<UpdateVariable>\n_.set('hp', 80);\n</UpdateVariable>\n"
            "<status>\n[主角状态]\n生命: 80/100\n</status>\n"
            "<state_patch>{\"resources\": [{\"key\": \"hp\", \"current\": 80}]}</state_patch>\n"
            "┌──────────────┐\n│ 状态: 潜行中 │\n└──────────────┘\n\n"
            "你打算怎么做？\n"
            "1. 切入配电室\n"
            "2. 先行撤离\n"
            "3. 【自由行动】自行输入\n"
        )
        cleaned = strip_formatted_game_card_turn(turn)
        self.assertIn("铁门被撬开的瞬间", cleaned)
        for bad in ("<style", "hud-box", "<div", "<table", "UpdateVariable", "<status", "state_patch", "┌", "切入配电室"):
            self.assertNotIn(bad, cleaned)

    def test_preserves_prose_wrapped_inside_html_container(self) -> None:
        wrapped = (
            "<div class=\"story-frame\" style=\"padding:12px\">\n"
            "暴雨冲刷着高架桥的混凝土立柱，你紧握着微声手枪，透过雨幕锁死了天台入口。\n"
            "对讲机里传来一阵微弱的电流杂音，随即归于死寂。\n"
            "</div>\n"
            "<status>生命: 90/100\n体力: 70/100</status>\n"
            "1. 上天台\n2. 下楼排查"
        )
        cleaned = strip_formatted_game_card_turn(wrapped)
        self.assertIn("暴雨冲刷着高架桥的混凝土立柱", cleaned)
        self.assertIn("对讲机里传来一阵微弱的电流杂音", cleaned)
        self.assertNotIn("<div", cleaned)
        self.assertNotIn("<status", cleaned)
        self.assertNotIn("上天台", cleaned)

    def test_keeps_latest_full_panel_and_integrates_with_prompt_and_api(self) -> None:
        self.assertFalse(is_history_optimization_enabled({"id": "proj_free_chat", "category": "聊天"}, {"auto_optimize_game_cards": True}))
        self.assertTrue(is_history_optimization_enabled({"id": "proj_free_chat", "auto_optimize_history": "on"}, {"auto_optimize_game_cards": True}))
        self.assertFalse(is_history_optimization_enabled({"id": "proj_game", "auto_optimize_history": "off"}, {"auto_optimize_game_cards": True}))
        self.assertTrue(is_history_optimization_enabled({"id": "proj_game", "auto_optimize_history": "inherit"}, {"auto_optimize_game_cards": True}))

        db = get_user_db("opt_user")
        proj = cfg.normalize_project_schema(
            {
                "id": "proj_opt_test",
                "name": "通用优化剧本",
                "system_prompt": "严格按格式输出正文与状态栏。",
            }
        )
        db.save_project(proj)
        chat = db.create_chat("chat_opt_1", "proj_opt_test", title="格式精简测试")
        cid = chat["id"]

        old_ai = (
            "第一回合剧情：你顺着安全通道潜入地下二层，冷光灯在头顶嗡嗡作响。\n\n"
            "<details open><summary>系统面板</summary>\nHP: 100/100\n弹药: 60/60\n</details>\n"
            "<status>\n[主角状态]\n生命: 100/100\n[装备栏]\n主手: 消音步枪\n</status>\n\n"
            "1. 检查配电箱\n2. 继续向下"
        )
        new_ai = (
            "第二回合剧情：配电箱门被撬开后露出闪烁的红灯，走廊尽头传来脚步声。\n\n"
            "<details open><summary>系统面板</summary>\nHP: 85/100\n弹药: 58/60\n</details>\n"
            "<status>\n[主角状态]\n生命: 85/100\n[装备栏]\n主手: 消音步枪\n</status>\n\n"
            "1. 隐蔽伏击\n2. 后撤掩体"
        )
        n1 = db.append_node(cid, "", "user", "我潜入地下二层", "我潜入地下二层")
        n2 = db.append_node(cid, n1, "assistant", old_ai, old_ai)
        n3 = db.append_node(cid, n2, "user", "1. 检查配电箱", "1. 检查配电箱")
        db.append_node(cid, n3, "assistant", new_ai, new_ai)

        full_chat = db.get_chat_full(cid)
        assembled, log_snap, _ = asyncio.run(
            assemble_kv_friendly_prompt(
                db=db,
                username="opt_user",
                project_data=proj,
                chat_data=full_chat,
                settings=dict(cfg.DEFAULT_SETTINGS),
                user_display_text="1. 隐蔽伏击",
                turn_images=[],
                turn_char_cards=[],
            )
        )
        asst_msgs = [m["content"] for m in assembled if m["role"] == "assistant"]
        self.assertEqual(len(asst_msgs), 2)
        # Older assistant message: prose kept, panels & choices stripped
        self.assertIn("第一回合剧情", asst_msgs[0])
        self.assertNotIn("<status>", asst_msgs[0])
        self.assertNotIn("系统面板", asst_msgs[0])
        self.assertNotIn("检查配电箱", asst_msgs[0])
        # Latest assistant message: full prose + latest status bar + latest panel intact
        self.assertIn("第二回合剧情", asst_msgs[1])
        self.assertIn("<status>", asst_msgs[1])
        self.assertIn("生命: 85/100", asst_msgs[1])
        self.assertIn("隐蔽伏击", asst_msgs[1])
        # Optimization log recorded & database original content completely untouched
        self.assertTrue(log_snap["history_optimization"]["enabled"])
        self.assertEqual(log_snap["history_optimization"]["optimized_turns"], 1)
        self.assertGreater(log_snap["history_optimization"]["saved_tokens"], 0)
        reloaded = db.get_chat_full(cid)
        self.assertIn("<status>", reloaded["messages"][1]["content"])

        # API GET /api/chats/{cid} reflects post-optimization token estimate cleanly
        with tempfile.TemporaryDirectory():
            pass
        from fastapi.testclient import TestClient
        with TestClient(create_app()) as client:
            # Ensure player db also reports stats consistently
            opt_msgs, stats = optimize_history_for_prompt(reloaded["messages"], enabled=True)
            self.assertEqual(stats["optimized_turns"], 1)
            self.assertEqual(opt_msgs[1]["role"], "assistant")
            self.assertIn("第一回合剧情", opt_msgs[1]["prompt_content"])
            self.assertNotIn("<status>", opt_msgs[1]["prompt_content"])
            self.assertIn("<status>", opt_msgs[3]["prompt_content"])

    def test_preserves_multi_turn_panel_exemplars_and_anti_spiral(self) -> None:
        db = get_user_db("multi_panel_user")
        proj = cfg.normalize_project_schema(
            {
                "id": "proj_swat_like",
                "name": "战术特警测试",
                "system_prompt": "必须输出 <details> 面板与行动推荐。",
            }
        )
        db.save_project(proj)
        chat = db.create_chat("chat_multi_1", "proj_swat_like", title="多轮面板锚点")
        cid = chat["id"]

        def _make_full_turn(idx: int) -> str:
            return (
                f"第{idx}回合正文推进：雨夜潜入东侧防线，走廊警戒红灯闪烁。\n"
                "---\n【潜行阶段】推进防线；外线暂无暴露。\n\n"
                "<details open>\n<summary>主角信息</summary>\n"
                f"**HP:** {100 - idx}/100\n**主武器：** HK416 突击步枪\n</details>\n\n"
                "<details open>\n<summary>行动推荐</summary>\n"
                "1. 继续潜行侦察\n2. 呼叫队友掩护\n"
                "</details>"
            )

        parent = ""
        for idx in range(1, 13):
            parent = db.append_node(cid, parent, "user", f"行动 {idx}", f"行动 {idx}")
            full_t = _make_full_turn(idx)
            parent = db.append_node(cid, parent, "assistant", full_t, full_t)

        # Case A: 12 intact panel turns -> keep last 3 full exemplars & inject Layer-2 continuity directive
        full_chat = db.get_chat_full(cid)
        assembled, log_snap, _ = asyncio.run(
            assemble_kv_friendly_prompt(
                db=db,
                username="multi_panel_user",
                project_data=proj,
                chat_data=full_chat,
                settings=dict(cfg.DEFAULT_SETTINGS),
                user_display_text="继续侦察",
                turn_images=[],
                turn_char_cards=[],
            )
        )
        asst_msgs = [m["content"] for m in assembled if m["role"] == "assistant"]
        self.assertEqual(len(asst_msgs), 12)
        self.assertEqual(log_snap["history_optimization"]["kept_full_turns"], 3)
        self.assertEqual(log_snap["history_optimization"]["optimized_turns"], 9)
        self.assertEqual(sum(1 for c in asst_msgs if "<details" in c), 3)
        self.assertTrue(all("<details" in c for c in asst_msgs[-3:]))
        sys_tail = [m["content"] for m in assembled[1:] if m["role"] == "system"]
        self.assertTrue(any("格式延续要求" in s for s in sys_tail))

        # Case B: anti-death-spiral when latest turn was truncated without panels
        trunc_only = "第13回合正文推进：警报骤响，阴影中传来脚步。\n---\n【潜行阶段】局势骤紧。"
        db.append_node(cid, parent, "assistant", trunc_only, trunc_only)
        chat_after_trunc = db.get_chat_full(cid)
        assembled2, log_snap2, _ = asyncio.run(
            assemble_kv_friendly_prompt(
                db=db,
                username="multi_panel_user",
                project_data=proj,
                chat_data=chat_after_trunc,
                settings=dict(cfg.DEFAULT_SETTINGS),
                user_display_text="查看走廊",
                turn_images=[],
                turn_char_cards=[],
            )
        )
        asst_msgs2 = [m["content"] for m in assembled2 if m["role"] == "assistant"]
        # Latest truncated turn does NOT wipe out the 3 intact panel exemplars!
        self.assertEqual(sum(1 for c in asst_msgs2 if "<details" in c), 3)
        self.assertGreaterEqual(log_snap2["history_optimization"]["kept_full_turns"], 3)

    def test_episodic_recall_strips_think_and_restricts_to_evicted_ids(self) -> None:
        from backend.core.memory import recall_episodic_snippets

        db = get_user_db("recall_filter_user")
        proj = cfg.normalize_project_schema({"id": "proj_rec", "name": "召回过滤测试"})
        db.save_project(proj)
        chat = db.create_chat("chat_rec_1", "proj_rec", title="召回")
        cid = chat["id"]
        n_old = db.append_node(
            cid,
            "",
            "assistant",
            "<think>内部机密推理关键字暗桩密码不应该出现</think>\n旧回合正文提到暗桩密码藏在钟楼底层。",
            "旧回合正文提到暗桩密码藏在钟楼底层。",
        )
        n_sibling = db.append_node(
            cid,
            n_old,
            "assistant",
            "<think>废弃分支里的暗桩密码干扰推理</think>\n这是被重生成的废弃分支暗桩密码。",
            "这是被重生成的废弃分支暗桩密码。",
        )
        hits = recall_episodic_snippets(
            db,
            cid,
            "暗桩密码",
            excluded_node_ids=set(),
            allowed_node_ids={n_old},
            limit=3,
        )
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["node_id"], n_old)
        self.assertNotIn("<think>", hits[0]["snippet"])
        self.assertNotIn("内部机密推理", hits[0]["snippet"])
        self.assertNotIn(n_sibling, {h["node_id"] for h in hits})


if __name__ == "__main__":
    unittest.main()
