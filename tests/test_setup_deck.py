# -*- coding: utf-8 -*-
"""Tests for the universal data-driven interactive setup_deck module & SWAT2 standardization."""
from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from backend.api.trpg import list_setup_deck_templates
from backend.config import normalize_project_schema
from backend.content.swat2_preset import build_swat2_campaign
from backend.core.card_codec import project_to_st_card_v3, st_card_to_project
from backend.trpg.formula_engine import build_swat2_rule_engine, extract_rule_context
from backend.trpg.setup_deck import (
    build_fantasy_setup_deck,
    build_swat2_setup_deck,
    normalize_setup_deck,
    render_setup_deck_prompt,
)


class SetupDeckTests(unittest.TestCase):
    def test_swat2_setup_deck_renders_and_integrates_with_rule_engine(self) -> None:
        deck = build_swat2_setup_deck()
        self.assertTrue(deck["enabled"])
        self.assertEqual(len(deck["sections"]), 10)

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
        self.assertIn("swat2_setup", ids)
        self.assertIn("fantasy_setup", ids)


if __name__ == "__main__":
    unittest.main()
