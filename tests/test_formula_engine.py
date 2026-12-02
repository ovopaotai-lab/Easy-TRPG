# -*- coding: utf-8 -*-
"""Tests for the universal AST math formula sandbox & customizable rule engine."""
from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from backend.api.trpg import list_rule_templates, test_rule_engine_route
from backend.config import normalize_project_schema
from backend.content.swat2_preset import build_swat2_campaign
from backend.core.card_codec import project_to_st_card_v3, st_card_to_project
from backend.trpg.formula_engine import (
    FormulaError,
    apply_rule_engine_stats_to_state,
    build_fantasy_hp_mp_template,
    build_swat2_rule_engine,
    eval_math_formula,
    evaluate_rule_engine_roll,
    normalize_rule_engine,
    resolve_project_rule_engine,
    validate_and_test_rule_engine,
)


class FormulaEngineTests(unittest.TestCase):
    def test_safe_ast_sandbox_blocks_unsafe_expressions(self) -> None:
        unsafe_exprs = [
            "__import__('os').system('echo hi')",
            "open('foo.txt')",
            "(1).__class__.__base__",
            "lambda x: x + 1",
            "2 ** 10000",
            "10 / 0",
            "[x for x in [1, 2]]",
            "_secret + 1",
        ]
        for expr in unsafe_exprs:
            with self.subTest(expr=expr):
                with self.assertRaises(FormulaError):
                    eval_math_formula(expr, {"x": 1})

        # Safe math & Chinese identifiers work cleanly
        val = eval_math_formula(
            "round(80 + 体质 * 5 + clamp(智力 - 10, 0, 20) * 1.5)",
            {"体质": 14, "智力": 16},
        )
        self.assertEqual(val, 159)
        self.assertAlmostEqual(eval_math_formula("sigmoid(0.0)", {}), 0.5, places=6)

    def test_custom_hp_mp_and_derived_formulas(self) -> None:
        re_cfg = build_fantasy_hp_mp_template()
        init_state, trace = apply_rule_engine_stats_to_state({}, re_cfg, is_init=True)
        res_map = {r["key"]: r for r in init_state["resources"]}
        # Default template: 体质=12 -> HP=80+60=140; 智力=14 -> MP=30+56=86
        self.assertEqual(res_map["hp"]["current"], 140)
        self.assertEqual(res_map["hp"]["max"], 140)
        self.assertEqual(res_map["mp"]["current"], 86)
        self.assertEqual(res_map["mp"]["max"], 86)
        self.assertEqual(init_state["attributes"]["物理攻击力"], round(12 * 1.5 + 12 * 0.5))
        self.assertEqual(init_state["attributes"]["法术强度"], round(14 * 1.8 + 12 * 0.4))
        self.assertTrue(len(trace) >= 4)

        # Mutate 智力 from 14 -> 20 and verify MP max recalculates & clamps overflow
        init_state["attributes"]["智力"] = 20
        res_map["mp"]["current"] = 999
        res_map["hp"]["current"] = -20
        init_state["resources"] = list(res_map.values())
        updated_state, _ = apply_rule_engine_stats_to_state(init_state, re_cfg, is_init=False)
        upd_map = {r["key"]: r for r in updated_state["resources"]}
        self.assertEqual(upd_map["mp"]["max"], 110)
        self.assertEqual(upd_map["mp"]["current"], 110)
        self.assertEqual(upd_map["hp"]["current"], 0)
        self.assertEqual(updated_state["attributes"]["法术强度"], round(20 * 1.8 + 12 * 0.4))

    def test_custom_project_judgment_and_modifier_override(self) -> None:
        re_cfg = build_fantasy_hp_mp_template()
        proj = normalize_project_schema(
            {
                "id": "proj_custom_mage",
                "name": "自定义魔导卡",
                "ruleset": "d20",
                "rule_engine": re_cfg,
            }
        )
        eff_re = resolve_project_rule_engine(proj)
        self.assertTrue(eff_re["enabled"])

        state_high_mp = {
            "resources": [
                {"key": "hp", "label": "生命值 HP", "current": 140, "max": 140},
                {"key": "mp", "label": "魔力值 MP", "current": 60, "max": 86},
            ],
            "attributes": {"智力": 16, "力量": 10, "敏捷": 12, "意志": 12, "体质": 12},
            "scene": {"condition": "地下城战斗"},
        }
        state_low_mp = {
            **state_high_mp,
            "resources": [
                {"key": "hp", "label": "生命值 HP", "current": 140, "max": 140},
                {"key": "mp", "label": "魔力值 MP", "current": 5, "max": 86},
            ],
        }
        msgs = [{"id": "u1", "role": "user", "content": "开始冒险"}, {"id": "a1", "role": "assistant", "content": "准备战斗"}]

        # Routine tavern banter/observation must NOT trigger a roll
        self.assertIsNone(evaluate_rule_engine_roll(eff_re, "在酒馆里喝杯麦酒和老板闲聊观察四周", msgs, state_high_mp))

        r_ok = evaluate_rule_engine_roll(eff_re, "施放火球轰击敌方石像鬼", msgs, state_high_mp, forced_roll=12, forced_u=0.4)
        r_low = evaluate_rule_engine_roll(eff_re, "施放火球轰击敌方石像鬼", msgs, state_low_mp, forced_roll=12, forced_u=0.4)
        assert r_ok is not None and r_low is not None
        self.assertEqual(r_ok["ruleset"], "formula_engine")
        self.assertGreater(r_ok["success_prob"], r_low["success_prob"])
        self.assertTrue(any("魔力枯竭" in f for f in r_low["factors"]))

        # Edit success_prob formula directly and confirm effect
        eff_re_boost = normalize_rule_engine({**eff_re, "formulas": {**eff_re["formulas"], "success_prob": "0.95"}})
        r_boost = evaluate_rule_engine_roll(eff_re_boost, "施放火球轰击敌方石像鬼", msgs, state_low_mp, forced_roll=1, forced_u=0.5)
        assert r_boost is not None
        self.assertEqual(r_boost["success_prob"], 95.0)
        self.assertTrue(r_boost["success"])

    def test_swat2_standardized_and_customizable(self) -> None:
        swat2 = build_swat2_campaign()
        re_cfg = swat2["rule_engine"]
        self.assertTrue(re_cfg["enabled"])
        self.assertEqual(re_cfg["template_id"], "swat2_standard")
        self.assertGreaterEqual(len(re_cfg["modifiers"]), 15)

        # User edits difficulty mod and formulas on SWAT2 copy
        edited = normalize_rule_engine(re_cfg)
        for d in edited["difficulties"]:
            if d["name"] == "普通":
                d["mod"] = 25.0
        msgs = [
            {"id": "u1", "role": "user", "content": "**【玩家视角：結月】**\n- **属性**：**[敏捷]** A\n开场白：进入【潜行阶段】"},
            {"id": "a1", "role": "assistant", "content": "<details open><summary>系统面板</summary>> **当前阶段：** 【潜行阶段】</details>"},
        ]
        r_orig = evaluate_rule_engine_roll(re_cfg, "潜行绕后暗杀哨兵", msgs, None, forced_roll=50, forced_u=0.5)
        r_edit = evaluate_rule_engine_roll(edited, "潜行绕后暗杀哨兵", msgs, None, forced_roll=50, forced_u=0.5)
        assert r_orig is not None and r_edit is not None
        self.assertGreater(r_edit["success_prob"], r_orig["success_prob"])

        # Disabling rule_engine turns off automatic rolls cleanly
        disabled = normalize_project_schema({**swat2, "rule_engine": {**re_cfg, "enabled": False}})
        self.assertFalse(disabled["rule_engine"]["enabled"])
        self.assertIsNone(evaluate_rule_engine_roll(disabled["rule_engine"], "潜行绕后暗杀哨兵", msgs, None))

        # V3 Card export -> import preserves custom rule_engine
        exported = project_to_st_card_v3({**swat2, "rule_engine": edited})
        imported = st_card_to_project(exported)
        imp_mod = next(d["mod"] for d in imported["rule_engine"]["difficulties"] if d["name"] == "普通")
        self.assertEqual(imp_mod, 25.0)

    def test_api_templates_and_dry_run_tester(self) -> None:
        tpl_res = list_rule_templates(username="player")
        self.assertEqual(tpl_res["status"], "ok")
        self.assertGreaterEqual(len(tpl_res["templates"]), 4)

        re_cfg = build_swat2_rule_engine()
        dry_ok = test_rule_engine_route(
            {
                "rule_engine": re_cfg,
                "test_input": {
                    "action_text": "狙击远程精准点射敌方哨兵",
                    "forced_roll": 75,
                    "difficulty": "普通",
                    "stage": "潜行阶段",
                    "attributes": {"敏捷": "S", "智力": "S"},
                },
            },
            username="player",
        )
        self.assertTrue(dry_ok["valid"])
        self.assertTrue(dry_ok["triggered"])
        self.assertGreater(dry_ok["roll_result"]["success_prob"], 70.0)

        # Broken formula reports clear validation errors instead of crashing
        bad_cfg = normalize_rule_engine(build_fantasy_hp_mp_template())
        bad_cfg["formulas"]["success_prob"] = "__import__('os').system('x')"
        dry_bad = validate_and_test_rule_engine(bad_cfg, {"action_text": "挥剑攻击", "forced_roll": 15})
        self.assertFalse(dry_bad["valid"])
        self.assertTrue(any("formula:success_prob" in e["scope"] for e in dry_bad["errors"]))


if __name__ == "__main__":
    unittest.main()
