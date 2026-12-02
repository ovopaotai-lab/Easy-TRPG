# -*- coding: utf-8 -*-
"""Verification for English editions of all 9 built-in games, SWAT2 EN auto-dice/setup deck, and zero persona leaks."""
from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from backend.content.catalog import get_default_projects_map, get_explore_preset_apps
from backend.content.swat2_preset_en import build_swat2_campaign_en
from backend.trpg.formula_engine import evaluate_rule_engine_roll, resolve_project_rule_engine
from backend.trpg.setup_deck import get_setup_deck_templates, render_setup_deck_prompt
from backend.trpg.state_engine import empty_game_state


class I18nGamesTests(unittest.TestCase):
    def test_all_nine_games_available_in_en_and_zh(self) -> None:
        zh_defaults = get_default_projects_map("zh-CN")
        en_defaults = get_default_projects_map("en-US")
        self.assertEqual(set(zh_defaults.keys()), {"proj_fast_trpg", "proj_default", "proj_free_chat"})
        self.assertEqual(set(en_defaults.keys()), {"proj_fast_trpg", "proj_default", "proj_free_chat"})

        zh_explore = get_explore_preset_apps("zh-CN")
        en_explore = get_explore_preset_apps("en-US")
        self.assertEqual(len(zh_explore), 6)
        self.assertEqual(len(en_explore), 6)
        self.assertEqual([p["id"] for p in zh_explore], [p["id"] for p in en_explore])

        en_titles = [p["name"] for p in en_explore]
        self.assertIn("SWAT Defeat Simulator 2", en_titles)
        self.assertIn("Ashbell Belfry: Saintess & Inquisitor", en_titles)

        # Ensure bundled character cards and zero "旅人" leaks across both catalogs
        for catalog in (list(zh_defaults.values()) + zh_explore, list(en_defaults.values()) + en_explore):
            for proj in catalog:
                raw_text = repr(proj)
                self.assertNotIn("旅人", raw_text)
        for p in en_explore:
            if p["id"] != "camp_swat_defeat_2":
                self.assertTrue(p.get("bundled_cards"), f"Missing EN bundled cards for {p['id']}")

    def test_swat2_en_setup_deck_and_auto_dice(self) -> None:
        swat2_en = build_swat2_campaign_en()
        self.assertEqual(swat2_en["id"], "camp_swat_defeat_2")
        self.assertEqual(swat2_en["name"], "SWAT Defeat Simulator 2")
        deck = swat2_en.get("setup_deck") or {}
        self.assertTrue(deck.get("enabled"))
        rendered = render_setup_deck_prompt(deck)
        self.assertIn("Yuzuki", rendered)

        en_templates = get_setup_deck_templates("en-US")
        self.assertGreaterEqual(len(en_templates), 1)

        engine = resolve_project_rule_engine(swat2_en)
        self.assertTrue(engine.get("enabled"))
        msgs = [
            {"role": "user", "content": rendered, "prompt_content": rendered},
            {
                "role": "assistant",
                "content": (
                    "<details open><summary>SYSTEM TERMINAL</summary>"
                    "> **Current Phase:** 【Stealth Phase】\n"
                    "</details>"
                ),
            },
        ]
        roll = evaluate_rule_engine_roll(
            engine,
            "stealth behind the guard and snipe",
            msgs,
            empty_game_state(swat2_en.get("initial_state")),
            {"difficulty": "Normal"},
        )
        self.assertIsNotNone(roll)
        assert roll is not None
        self.assertGreaterEqual(roll["total"], 1)
        self.assertLessEqual(roll["total"], 100)


if __name__ == "__main__":
    unittest.main()
