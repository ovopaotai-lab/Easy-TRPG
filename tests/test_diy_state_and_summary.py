# -*- coding: utf-8 -*-
"""Tests for per-card independent params, customizable summarize prompt/ratio, quick_replies, and state/memory DIY."""
from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from backend.api.chats import _resolve_generation_params
from backend.config import normalize_project_schema, normalize_settings
from backend.core.card_codec import project_to_st_card_v3, st_card_to_project
from backend.core.context_guard import (
    build_summarize_prompt,
    compute_effective_context_window,
    resolve_auto_summarize_ratio,
)


class DiyStateAndSummaryTests(unittest.TestCase):
    def test_per_project_params_override_global_and_model_params(self) -> None:
        settings = normalize_settings(
            {
                "temperature": 0.7,
                "max_tokens": 8192,
                "model_params": {"my-model": {"temperature": 0.6, "top_p": 0.9}},
            }
        )
        proj_global = normalize_project_schema(
            {
                "id": "p_global",
                "name": "跟随全局",
                "use_global_params": True,
                "completion_params": {"temperature": 1.15},
            }
        )
        res_global = _resolve_generation_params(settings, proj_global, "my-model")
        self.assertAlmostEqual(res_global["temperature"], 0.6)

        proj_indep = normalize_project_schema(
            {
                "id": "p_indep",
                "name": "独立参数卡",
                "use_global_params": False,
                "completion_params": {"temperature": 1.15, "max_context_k": 24, "max_tokens": 2048},
            }
        )
        res_indep = _resolve_generation_params(settings, proj_indep, "my-model")
        self.assertAlmostEqual(res_indep["temperature"], 1.15)
        self.assertEqual(res_indep["max_tokens"], 2048)

    def test_custom_summarize_ratio_and_prompt_precedence(self) -> None:
        settings = normalize_settings({"max_context_k": 64, "auto_summarize_ratio": 0.60, "summarize_prompt": "全局压缩指令：重点保留装备。"})
        proj_default = normalize_project_schema({"id": "p1", "name": "默认", "auto_summarize_ratio": 0.0, "summarize_prompt": ""})

        # Inherits global 0.60 and clamped within [0.45, 0.95]
        self.assertAlmostEqual(resolve_auto_summarize_ratio(settings, proj_default), 0.60)
        win_global = compute_effective_context_window(settings, proj_default, model_id="remote/gpt-4o")
        self.assertAlmostEqual(win_global["auto_summarize_ratio"], 0.60)
        self.assertEqual(win_global["auto_summarize_threshold_tokens"], int(win_global["prompt_budget_tokens"] * 0.60))

        # Per-project ratio overrides global and clamps safely
        proj_override = normalize_project_schema(
            {
                "id": "p2",
                "name": "自定义压缩",
                "auto_summarize_ratio": 0.99,  # clamps to 0.95
                "summarize_prompt": "专卡指令\n前情：{{existing_summary}}\n原文：{{transcript}}",
            }
        )
        self.assertAlmostEqual(resolve_auto_summarize_ratio(settings, proj_override), 0.95)
        p_txt = build_summarize_prompt("旧摘要A", "第3回合剧情", settings=settings, project_data=proj_override)
        self.assertIn("专卡指令", p_txt)
        self.assertIn("前情：旧摘要A", p_txt)
        self.assertIn("原文：第3回合剧情", p_txt)

        # Global prefix-mode prompt applies when project prompt is empty
        g_txt = build_summarize_prompt("旧摘要B", "新剧情", settings=settings, project_data=proj_default)
        self.assertTrue(g_txt.startswith("全局压缩指令：重点保留装备。"))
        self.assertIn("旧摘要B", g_txt)
        self.assertIn("新剧情", g_txt)

    def test_quick_replies_memory_palace_initial_state_roundtrip(self) -> None:
        proj = normalize_project_schema(
            {
                "id": "p_diy_full",
                "name": "全DIY卡",
                "use_global_params": False,
                "completion_params": {"temperature": 0.85, "max_context_k": 32, "context": 28},
                "auto_summarize_ratio": 0.85,
                "summarize_prompt": "只保留伤势和关键道具",
                "quick_replies": [
                    {"label": "推进剧情", "content": "继续推进下一幕", "auto_send": True},
                    "观察四周",
                ],
                "memory_palace": [{"title": "铁律", "content": "主角绝不能瞬移"}],
                "prompt_variables": [{"key": "hero", "label": "主角", "default": "艾林"}],
                "initial_state": {
                    "resources": [{"key": "hp", "label": "生命", "current": 120, "max": 120}],
                    "attributes": {"力量": 14},
                    "inventory": [{"name": "手电筒", "qty": 1, "desc": "照明"}],
                },
            }
        )
        self.assertEqual(len(proj["quick_replies"]), 2)
        self.assertEqual(proj["quick_replies"][1]["label"], "观察四周")
        self.assertTrue(proj["quick_replies"][1]["auto_send"])
        self.assertEqual(proj["completion_params"]["context"], 28)
        self.assertEqual(proj["max_context_turns"], 28)

        card = project_to_st_card_v3(proj)
        restored = st_card_to_project(card)
        self.assertFalse(restored["use_global_params"])
        self.assertAlmostEqual(restored["auto_summarize_ratio"], 0.85)
        self.assertEqual(restored["summarize_prompt"], "只保留伤势和关键道具")
        self.assertEqual(restored["memory_palace"][0]["title"], "铁律")
        self.assertEqual(restored["initial_state"]["inventory"][0]["name"], "手电筒")


if __name__ == "__main__":
    unittest.main()
