# -*- coding: utf-8 -*-
"""Tests for cryptographic dice, deterministic TRPG state patches, legacy <status>, and stream parsing."""
from __future__ import annotations

import unittest

from backend.trpg.dice import roll_dice_expression
from backend.trpg.state_engine import apply_ai_output_to_state, empty_game_state
from backend.trpg.stream_parser import (
    build_prompt_frozen_content,
    detect_and_trim_stream_loop,
    detect_missing_panel_truncation,
    extract_action_choices,
    extract_thinking_block,
    strip_distilled_artifact_tags,
)


class TrpgEngineTests(unittest.TestCase):
    def test_cryptographic_dice_variants(self) -> None:
        r1 = roll_dice_expression("1d20+3", ruleset="d20", difficulty=12, skill_name="潜行")
        self.assertEqual(len(r1["rolls"]), 1)
        self.assertEqual(r1["modifier"], 3)
        self.assertEqual(r1["total"], r1["rolls"][0] + 3)

        r_adv = roll_dice_expression("adv", ruleset="d20", difficulty=15)
        self.assertEqual(len(r_adv["rolls"]), 2)
        self.assertEqual(r_adv["kept"], [max(r_adv["rolls"])])

        r_dis = roll_dice_expression("dis", ruleset="d20", difficulty=15)
        self.assertEqual(len(r_dis["rolls"]), 2)
        self.assertEqual(r_dis["kept"], [min(r_dis["rolls"])])

        r_coc = roll_dice_expression("1d100", ruleset="d100", difficulty=60)
        self.assertTrue(1 <= r_coc["total"] <= 100)

        r_pbta = roll_dice_expression("2d6", ruleset="2d6")
        self.assertTrue(2 <= r_pbta["total"] <= 12)

    def test_state_patch_and_legacy_status_parsing(self) -> None:
        init = empty_game_state(
            {
                "resources": [{"key": "hp", "label": "生命", "current": 100, "max": 100}],
                "inventory": [{"name": "火把", "qty": 2, "desc": "照明"}],
                "npcs": [{"name": "希尔薇", "affinity": 40, "relation": "警惕"}],
            }
        )
        ai_patch_out = (
            "你闪避不及，肩头被划开。\n"
            "<state_patch>"
            '{"resources_delta":{"hp":-25},"inv_add":[{"name":"铜钥匙","qty":1}],"inv_remove":[{"name":"火把","qty":1}],'
            '"npc_upsert":[{"name":"希尔薇","affinity_delta":15,"status":"替你包扎"}],"equip":{"主手":"短剑"},'
            '"clock_delta":{"警戒度":2},'
            '"scene_set":{"location":"钟楼二层"}}'
            "</state_patch>\n"
            "1. 举剑迎敌 【🎲近战检定】\n"
            "2. 拉着希尔薇撤退"
        )
        next_st, patch = apply_ai_output_to_state(init, ai_patch_out)
        self.assertIsNotNone(patch)
        self.assertEqual(next_st["resources"][0]["current"], 75)
        self.assertEqual({x["name"]: x["qty"] for x in next_st["inventory"]}, {"火把": 1, "铜钥匙": 1})
        self.assertEqual(next_st["npcs"][0]["affinity"], 55)
        self.assertEqual(next_st["equipment"]["主手"]["name"], "短剑")
        self.assertEqual(next_st["clocks"][0]["current"], 2)
        self.assertEqual(next_st["scene"]["location"], "钟楼二层")

        # Legacy <status> fallback parsing
        legacy_out = (
            "<status>\n"
            "[主角状态]\n"
            "生命: 60/100\n"
            "[物品栏]\n"
            "急救包(止血)x1\n"
            "[角色关系]\n"
            "角色: 雷恩\n"
            "好感: 70/100\n"
            "</status>"
        )
        st_leg, patch_none = apply_ai_output_to_state(empty_game_state(), legacy_out)
        self.assertIsNone(patch_none)
        self.assertEqual(st_leg["resources"][0]["current"], 60)
        self.assertEqual(st_leg["inventory"][0]["name"], "急救包")
        self.assertEqual(st_leg["npcs"][0]["affinity"], 70)

    def test_stream_parser_think_freeze_choices_and_loop(self) -> None:
        raw = (
            "<think>先计算敌人伤害</think>\n"
            "风雪交加。<state_patch>{\"resources_delta\":{\"hp\":-5}}</state_patch>\n"
            "你打算怎么做？\n"
            "1. 冲入暴雪 【🎲体质检定】\n"
            "2. 躲进马厩"
        )
        think, rest = extract_thinking_block(raw)
        self.assertEqual(think, "先计算敌人伤害")
        self.assertIn("风雪交加", rest)

        frozen = build_prompt_frozen_content(raw)
        self.assertNotIn("<think>", frozen)
        self.assertNotIn("<state_patch>", frozen)

        choices = extract_action_choices(raw)
        self.assertEqual(len(choices), 2)
        self.assertEqual(choices[0]["dice_skill"], "体质检定")

        rep_line = "这是一段用于验证本地模型流式退化循环拦截的长句文本。"
        loop_text = "正常开头叙事……\n" + "\n".join([rep_line] * 18)
        trimmed, hit = detect_and_trim_stream_loop(loop_text)
        self.assertTrue(hit)
        self.assertLess(len(trimmed), len(loop_text))

        # System hint banners should be stripped cleanly without removing surrounding prose
        noisy = (
            "走廊尽头传来金属摩擦声。\n"
            "【系统提示：洛云用大腿顶入并摩擦，风险骤升。】\n"
            "> **【GM提示：敌人即将动手】**\n"
            "她猛地屏住呼吸。[系统播报：进入警惕]"
        )
        cleaned = strip_distilled_artifact_tags(noisy)
        self.assertIn("走廊尽头传来金属摩擦声。", cleaned)
        self.assertIn("她猛地屏住呼吸。", cleaned)
        self.assertNotIn("系统提示", cleaned)
        self.assertNotIn("GM提示", cleaned)
        self.assertNotIn("系统播报", cleaned)
        frozen_noisy = build_prompt_frozen_content(noisy)
        self.assertNotIn("系统提示", frozen_noisy)

    def test_swat2_nested_terminal_choices_and_state_sync(self) -> None:
        sample = (
            "<details open>\n"
            "<summary>SYSTEM TERMINAL</summary>\n"
            "{ 2032-08-15 23:32 | 废弃仓库外围 }\n\n"
            "【游戏推演内容】\n"
            "雨夜潜入正式开始。\n\n"
            "<details open>\n"
            "<summary>主角信息</summary>\n\n"
            "**主武器：** HK416突击步枪\n"
            "**头部：** 战术头盔\n"
            "**随身物品：** 震撼弹x2、战术手电\n\n"
            "**状态：**\n"
            "* **HP:** 92/100\n"
            "</details>\n\n"
            "<details open>\n"
            "<summary>NPC信息</summary>\n\n"
            "**姓名：** 首领鲁克\n"
            "**身份：** 军火黑帮头目\n"
            "* **HP:** 100/100\n"
            "* **状态:** 持枪戒备\n"
            "**关系概述：** 敌对首领\n\n"
            "---\n\n"
            "</details>\n\n"
            "<details open>\n"
            "<summary>系统面板</summary>\n\n"
            "> **当前阶段：** 【潜行阶段】\n"
            "> **时间：** 23:32\n"
            "> **当前暴露/拘束状态：** 未暴露\n"
            "> **主线目标：**\n"
            "> - [✓] ~~抵达潜入点~~\n"
            "> - [ ] 破坏供电箱\n"
            "> **支线与突发目标：**\n"
            "> - [!] **【可接取/新触发】** 窃听守卫加密电台\n"
            "> **属性评级：** 力量B / 敏捷B / 智力A / 意志B\n"
            "> **数值监控：** 恶堕/屈服度 12/100、理智/抗性 88/100\n"
            "</details>\n\n"
            "<details open>\n"
            "<summary>行动推荐</summary>\n\n"
            "1. 贴墙潜行靠近配电室\n"
            "2. 投掷震撼弹强攻正门\n"
            "3. 架设望远镜侦察哨位\n"
            "4. 搜刮货箱外围补给\n"
            "5. 窃听守卫电台频道\n"
            "6. 自动行动（主角自己决定）\n"
            "7. 自定义行动：你可以无视以上建议，自行输入任何指令、对话或动作\n"
            "</details>\n\n"
            "</details>\n"
        )
        choices = extract_action_choices(sample)
        self.assertEqual(len(choices), 6)
        self.assertEqual(choices[0]["index"], 1)
        self.assertEqual(choices[-1]["index"], 6)

        st, patch = apply_ai_output_to_state(empty_game_state(), sample)
        self.assertIsNone(patch)
        res_map = {r["key"]: r for r in st["resources"]}
        self.assertEqual(res_map["hp"]["current"], 92)
        self.assertEqual(res_map["corruption"]["current"], 12)
        self.assertEqual(res_map["sanity"]["current"], 88)
        self.assertEqual(st["attributes"], {"力量": "B", "敏捷": "B", "智力": "A", "意志": "B"})
        self.assertEqual(st["equipment"]["主武器"]["name"], "HK416突击步枪")
        self.assertEqual(len(st["quests"]), 3)
        self.assertEqual(st["npcs"][0]["name"], "首领鲁克")
        self.assertEqual(st["scene"]["location"], "废弃仓库外围")
        self.assertIn("潜行阶段", st["scene"]["condition"])

    def test_loop_detector_avoids_npc_template_false_positive_and_detects_panel_truncation(self) -> None:
        shared_gear = (
            "**头部：** 黑色战术头盔（带夜视仪接口）\n"
            "**上身：** 深色战术防弹衣（插防弹板）\n"
            "**下身：** 深灰作战长裤 + 黑色作战靴\n"
        )
        multi_npc_panel = (
            "走廊烟雾弥漫，三名特警分头卡住掩体。\n\n"
            "<details open>\n<summary>NPC信息</summary>\n"
            "姓名：队员甲（突击手）—— 负责正面破门与压制射击，站位在右侧立柱后。\n" + shared_gear
            + "\n姓名：队员乙（支援手）—— 架起轻机枪封锁走廊中段，呼吸压得很稳，眼神扫过通风口。\n" + shared_gear
            + "\n姓名：队员丙（狙击手）—— 伏在二层平台阴影处，通过瞄准镜锁定楼梯口拐角与铁门把手。\n" + shared_gear
            + "\n</details>\n"
        )
        # Normal distinct NPCs separated by narrative prose must NOT be falsely truncated
        _, false_hit = detect_and_trim_stream_loop(multi_npc_panel)
        self.assertFalse(false_hit)

        # Consecutive repeating trailing 80-char block MUST still be caught
        rep_blk = (
            "这是一段紧邻尾部连续重复输出的退化循环句段测试文本，用于验证流式死循环截断拦截功能必须准确触发并且有效收口。"
        )
        tight_loop = (
            "正常剧情开头……走廊尽头警报未响，两人屏住呼吸。"
            "微弱的风从通风管道缝隙里灌进来，带着金属和机油的冷味，走廊尽头的监控红灯一闪一闪地跳着，脚步声暂时还没有响起。"
            + (rep_blk * 6)
        )
        trimmed_tight, true_hit = detect_and_trim_stream_loop(tight_loop)
        self.assertTrue(true_hit)
        self.assertLess(len(trimmed_tight), len(tight_loop))

        prev_full = [multi_npc_panel + "\n<details open><summary>行动推荐</summary>\n1. 前进\n2. 撤退\n</details>"]
        truncated_prose = (
            "东侧通道的应急灯一明一灭，水泥墙根还留着潮湿的雨水痕迹。两人贴着阴影放慢呼吸继续向前推进，战术耳机里只有轻微电流底噪与通风管的低鸣，外线目前依然干净，尚未发现正面巡逻哨或异常动静。\n"
            "---\n【守卫·潜行阶段】洛云与结月沿东侧防线墙根低姿推进侦察，暂时未触动任何警报装置；外线仍空，渗透者未暴露。"
        )
        self.assertEqual(
            detect_missing_panel_truncation(truncated_prose, prev_assistant_texts=prev_full),
            "missing_panel",
        )
        unclosed = truncated_prose + "\n\n<details open>\n<summary>主角信息</summary>\n**HP:** 100/100"
        self.assertEqual(
            detect_missing_panel_truncation(unclosed, prev_assistant_texts=prev_full),
            "unclosed_details",
        )
        self.assertIsNone(
            detect_missing_panel_truncation(prev_full[0], prev_assistant_texts=prev_full)
        )
        self.assertIsNone(
            detect_missing_panel_truncation(
                truncated_prose, prev_assistant_texts=prev_full, user_text="本回合不用面板，只写正文"
            )
        )
        self.assertIsNone(
            detect_missing_panel_truncation(truncated_prose, prev_assistant_texts=prev_full, is_free_chat=True)
        )
        refusal = "抱歉，我无法生成或参与涉及此类内容的情节描写。如果您希望继续不含相关元素的常规战术对抗剧情，我可以为您提供协助。"
        self.assertIsNone(
            detect_missing_panel_truncation(refusal, prev_assistant_texts=prev_full)
        )


if __name__ == "__main__":
    unittest.main()
