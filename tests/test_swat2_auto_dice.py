# -*- coding: utf-8 -*-
"""Tests for system-driven hidden probabilistic auto-decision dice in 《特警败北模拟器2》."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from backend.core.prompt_builder import assemble_kv_friendly_prompt
from backend.storage.db import UserDatabase
from backend.trpg.state_engine import empty_game_state
from backend.trpg.swat2_dice import (
    evaluate_swat2_auto_roll,
    format_swat2_hidden_directive,
    is_swat2_auto_dice_project,
)


def _sample_messages(opening: str = "", stage: str = "潜行阶段", extra_panel: str = "", choices: str = "") -> list[dict]:
    if not opening:
        opening = (
            "**【玩家视角：結月 (特警)】**\n"
            "- **属性**：**[力量]** C | **[敏捷]** A | **[智力]** A | **[意志]** C\n"
            "- **装备**：AWM狙击步枪 / 战术护目镜\n"
            "**【⚙️ 核心运行规则】**\n- **游戏难度**：普通\n"
            "开场白：进入【潜行阶段】"
        )
    panel = (
        "<details open>\n<summary>SYSTEM TERMINAL</summary>\n"
        "<details open><summary>系统面板</summary>\n"
        f"> **当前阶段：** 【{stage}】\n"
        f"{extra_panel}"
        "</details>\n"
        "<details open><summary>行动推荐</summary>\n"
        + (choices or "1. 潜行绕后暗杀哨兵\n2. 正面开枪强攻\n3. 观察敌方巡逻路线\n")
        + "</details>\n</details>"
    )
    return [
        {"id": "u1", "role": "user", "content": opening, "prompt_content": opening},
        {"id": "a1", "role": "assistant", "content": panel, "prompt_content": panel},
    ]


class Swat2AutoDiceTests(unittest.TestCase):
    def test_project_matching(self) -> None:
        self.assertTrue(is_swat2_auto_dice_project({"id": "camp_swat_defeat_2", "name": "特警败北模拟器 2"}))
        self.assertTrue(is_swat2_auto_dice_project({"id": "custom_p", "name": "特警败北模拟器 2"}))
        self.assertTrue(is_swat2_auto_dice_project({"id": "custom_x", "name": "自建剧本", "guided_meta": {"setup_deck": "swat2"}}))
        self.assertTrue(is_swat2_auto_dice_project({"id": "proj_f157ff95", "name": "特警战败模拟器2"}))
        self.assertFalse(is_swat2_auto_dice_project({"id": "camp_swat_defeat_2", "name": "特警败北模拟器2", "guided_meta": {"auto_decision_dice": False}}))
        self.assertFalse(is_swat2_auto_dice_project({"id": "proj_free_chat", "name": "自由聊天"}))

    def test_guard_infiltration_and_real_combat_verbs(self) -> None:
        guard_open = (
            "**【玩家视角：結月 (特警)】**\n"
            "- **属性**：**[力量]** C | **[敏捷]** A | **[智力]** A | **[意志]** C\n"
            "- **游戏难度**：普通\n开场白：进入【潜行阶段】"
        )
        combat_msgs = _sample_messages(opening=guard_open, stage="交战阶段")
        for move, expected_attr in (
            ("一只手肘继续勒着，另一只手掏出格洛克反击", "力量"),
            ("一面裸绞，一面逼问他情报，先别绞死", "力量"),
            ("勒死他", "力量"),
        ):
            r = evaluate_swat2_auto_roll(move, combat_msgs, None, forced_roll=55, forced_u=0.4)
            self.assertIsNotNone(r, msg=f"Expected roll for: {move}")
            assert r is not None
            self.assertEqual(r["primary_attr"], expected_attr)

        settle_msgs = _sample_messages(opening=guard_open, stage="结算阶段")
        r_med = evaluate_swat2_auto_roll("3. 【先用医疗包】处理右胸侧淤痛", settle_msgs, None, forced_roll=55, forced_u=0.4)
        self.assertIsNone(r_med)
        self.assertIsNone(evaluate_swat2_auto_roll("回基地结算继续下一轮", settle_msgs, None, forced_roll=55, forced_u=0.4))

        guard_msgs = _sample_messages(opening=guard_open, stage="潜行阶段")
        r_guard = evaluate_swat2_auto_roll("拉响警报锁死闸门围捕潜入者", guard_msgs, None, forced_roll=55, forced_u=0.4)
        self.assertIsNotNone(r_guard)
        assert r_guard is not None
        self.assertTrue(any("守卫主场布防优势" in f for f in r_guard["factors"]))

        # Guard/Infiltrate opening with 【潜入方反派势力 should not overwrite protagonist attributes
        guard_with_enemy = (
            guard_open
            + "\n\n**【潜入方反派势力：「首领」鲁克 突袭集团】**\n"
            + "- **头目身份**：45岁 | **[STR]** S | **[AGI]** C | **[INT]** B | **[WIL]** S\n"
        )
        msgs_enemy = _sample_messages(opening=guard_with_enemy, stage="潜行阶段")
        r_protag = evaluate_swat2_auto_roll("破门压制入侵者", msgs_enemy, None, forced_roll=55, forced_u=0.4)
        assert r_protag is not None
        self.assertEqual(r_protag["primary_rank"], "C")

        # Classic mode flips home-turf tactical bonus cleanly
        classic_open = (
            "**【对局模式：经典双阵营对抗模式】**\n"
            + guard_open
        )
        classic_msgs = _sample_messages(opening=classic_open, stage="潜行阶段")
        r_classic_swat = evaluate_swat2_auto_roll("潜入渗透敌方据点偷袭哨兵", classic_msgs, None, forced_roll=55, forced_u=0.4)
        assert r_classic_swat is not None
        self.assertTrue(any("特警潜入突袭优势" in f for f in r_classic_swat["factors"]))

    def test_skips_setup_deck_and_prep_and_triggers_on_decisions(self) -> None:
        opening = (
            "**【玩家视角：結月 (特警)】**\n"
            "- **属性**：**[力量]** C | **[敏捷]** A | **[智力]** A | **[意志]** C\n"
            "开场白：开始"
        )
        # No history / setup deck prompt should never roll
        self.assertIsNone(evaluate_swat2_auto_roll(opening, [], None))

        prep_msgs = _sample_messages(opening=opening, stage="准备阶段")
        self.assertIsNone(evaluate_swat2_auto_roll("选择第一套免费装备set，接取码头巡逻任务", prep_msgs, None))

        # Meta instruction should not roll
        stealth_msgs = _sample_messages(opening=opening, stage="潜行阶段")
        self.assertIsNone(evaluate_swat2_auto_roll("文风不要太长，换第一人称", stealth_msgs, None))

        # Routine non-critical actions / untagged observational choices must NOT trigger a roll every turn
        self.assertIsNone(evaluate_swat2_auto_roll("3", stealth_msgs, None))
        self.assertIsNone(evaluate_swat2_auto_roll("先静静观察走廊情况，和队友低声商量路线", stealth_msgs, None))
        self.assertIsNone(evaluate_swat2_auto_roll("检查门口监控并保持警戒", stealth_msgs, None))

        free_msgs = _sample_messages(opening=opening, stage="自由阶段")
        self.assertIsNone(evaluate_swat2_auto_roll("去军械库买一把战术手电并和队友聊天", free_msgs, None))
        briefing_msgs = _sample_messages(opening=opening, stage="任务开始阶段")
        self.assertIsNone(evaluate_swat2_auto_roll("听取行动简报并核对地图", briefing_msgs, None))

        # Explicitly dice-tagged choice (🎲) DOES trigger a roll even for social/subtle tactics
        tagged_msgs = _sample_messages(
            opening=opening,
            stage="潜行阶段",
            choices="1. 继续隐蔽观察\n2. 正面突击\n3. 与线人虚与委蛇 【🎲话术检定】\n",
        )
        r_tagged = evaluate_swat2_auto_roll("3", tagged_msgs, None, forced_roll=65, forced_u=0.2)
        self.assertIsNotNone(r_tagged)

        # Numbered choice selection resolves to the recommended risky decision
        roll = evaluate_swat2_auto_roll("1", stealth_msgs, None, forced_roll=65, forced_u=0.2)
        self.assertIsNotNone(roll)
        assert roll is not None
        self.assertTrue(roll["hidden"])
        self.assertEqual(roll["expression"], "1d100")
        self.assertEqual(roll["primary_attr"], "敏捷")
        self.assertEqual(roll["raw_total"], 65)

    def test_monotonic_roll_and_example_cases(self) -> None:
        # Case A: Low roll (20), very high stats (S) + sniper/stealth fit -> still high probability & can succeed / crit succeed
        high_state = empty_game_state({
            "attributes": {"力量": "B", "敏捷": "S", "智力": "S", "意志": "A"},
            "resources": [{"key": "hp", "label": "健康值", "current": 100, "max": 100}],
            "equipment": {"主武器": {"name": "AWM狙击步枪"}},
        })
        msgs = _sample_messages(
            opening=(
                "**【玩家视角：結月 (特警)】**\n"
                "- **定位**：狙击 / 侦察\n"
                "- **属性**：**[力量]** B | **[敏捷]** S | **[智力]** S | **[意志]** A\n"
                "- **装备**：AWM狙击步枪 / 夜视仪\n"
                "**【⚙️ 核心运行规则】**\n- **游戏难度**：普通\n开场白：开始"
            ),
            stage="潜行阶段",
        )
        r_low_good = evaluate_swat2_auto_roll("狙击远程精准点射敌方哨兵", msgs, high_state, forced_roll=20, forced_u=0.01)
        r_mid_good = evaluate_swat2_auto_roll("狙击远程精准点射敌方哨兵", msgs, high_state, forced_roll=55, forced_u=0.25)
        r_high_good = evaluate_swat2_auto_roll("狙击远程精准点射敌方哨兵", msgs, high_state, forced_roll=90, forced_u=0.25)
        assert r_low_good and r_mid_good and r_high_good
        self.assertLess(r_low_good["success_prob"], r_mid_good["success_prob"])
        self.assertLess(r_mid_good["success_prob"], r_high_good["success_prob"])
        self.assertGreater(r_low_good["success_prob"], 65.0)
        self.assertTrue(r_low_good["success"])
        self.assertEqual(r_low_good["tier"], "crit_success")

        # Case B: High roll (80), very weak stats (E) + wounded/restrained -> still low probability & can fail
        weak_state = empty_game_state({
            "attributes": {"力量": "E", "敏捷": "E", "智力": "D", "意志": "E"},
            "resources": [
                {"key": "hp", "label": "健康值", "current": 20, "max": 100},
                {"key": "corruption", "label": "恶堕/屈服度", "current": 85, "max": 100},
            ],
            "scene": {"condition": "被捕阶段 · 双手手铐束缚"},
        })
        weak_msgs = _sample_messages(
            opening="**【玩家视角：干员】**\n- **属性**：**[力量]** E | **[敏捷]** E | **[智力]** D | **[意志]** E\n- **游戏难度**：普通\n开场白：开始",
            stage="被捕阶段",
            extra_panel="> **当前暴露/拘束状态：** 双手手铐束缚，重伤状态\n",
        )
        r_weak = evaluate_swat2_auto_roll("试图暴力挣脱手铐反杀守卫", weak_msgs, weak_state, forced_roll=80, forced_u=0.80)
        assert r_weak is not None
        self.assertLess(r_weak["success_prob"], 45.0)
        self.assertFalse(r_weak["success"])

    def test_difficulty_scales_probability(self) -> None:
        state = empty_game_state({"attributes": {"力量": "B", "敏捷": "A", "智力": "B", "意志": "B"}})
        probs = {}
        for diff in ("简单", "普通", "困难", "地狱"):
            msgs = _sample_messages(
                opening=f"**【玩家视角：洛云】**\n- **属性**：**[力量]** B | **[敏捷]** A | **[智力]** B | **[意志]** B\n- **游戏难度**：{diff}\n开场白：开始",
                stage="交战阶段",
            )
            res = evaluate_swat2_auto_roll("闪避掩体后开枪压制敌人", msgs, state, forced_roll=52, forced_u=0.5)
            assert res is not None
            probs[diff] = res["success_prob"]
            self.assertEqual(res["game_difficulty"], diff)
        self.assertGreater(probs["简单"], probs["普通"])
        self.assertGreater(probs["普通"], probs["困难"])
        self.assertGreater(probs["困难"], probs["地狱"])

    def test_hidden_directive_has_no_meta_or_raw_numbers_and_logs_cleanly(self) -> None:
        msgs = _sample_messages(stage="潜行阶段")
        roll = evaluate_swat2_auto_roll("潜行绕后偷袭哨兵", msgs, None, forced_roll=20, forced_u=0.10)
        assert roll is not None
        directive = format_swat2_hidden_directive(roll)
        self.assertIn("沉浸铁律", directive)
        self.assertNotIn("1d100", directive)
        self.assertNotIn("%", directive)
        self.assertNotIn("20", directive)
        self.assertNotIn(str(roll["success_prob"]), directive)

        with tempfile.TemporaryDirectory() as tmp:
            import backend.config as cfg
            import backend.core.security as sec
            from backend.storage.db import reset_db_cache
            old_cfg_users = cfg.USERS_DIR
            old_sec_users = sec.USERS_DIR
            cfg.USERS_DIR = cfg.Path(tmp)
            sec.USERS_DIR = cfg.Path(tmp)
            reset_db_cache()
            try:
                import asyncio
                db = UserDatabase("p_swat2_dice")
                try:
                    proj = {"id": "camp_swat_defeat_2", "name": "特警败北模拟器2", "system_prompt": "系统", "guided_meta": {"auto_decision_dice": True}}
                    chat = {"id": "c1", "variables": {}, "messages": msgs}
                    assembled, log_snap, _ = asyncio.run(
                        assemble_kv_friendly_prompt(
                            db=db,
                            username="p_swat2_dice",
                            project_data=proj,
                            chat_data=chat,
                            settings=db.get_settings(),
                            user_display_text="潜行绕后偷袭哨兵",
                            turn_images=[],
                            turn_char_cards=[],
                            hidden_system_directive=directive,
                            auto_dice_roll=roll,
                        )
                    )
                    self.assertEqual(assembled[-1]["role"], "user")
                    self.assertEqual(assembled[-1]["content"], "潜行绕后偷袭哨兵")
                    sys_contents = [m["content"] for m in assembled if m["role"] == "system"]
                    self.assertTrue(any("后台剧情裁定" in s for s in sys_contents))
                    self.assertEqual(log_snap["auto_dice_roll"]["total"], 20)
                    self.assertEqual(log_snap["auto_dice_roll"]["tier"], roll["tier"])
                finally:
                    db.close()
            finally:
                reset_db_cache()
                cfg.USERS_DIR = old_cfg_users
                sec.USERS_DIR = old_sec_users


if __name__ == "__main__":
    unittest.main()
