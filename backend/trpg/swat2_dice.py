# -*- coding: utf-8 -*-
"""Backward-compatible wrapper delegating SWAT2 dice logic to the generic formula_engine.

All rules, rank tables, difficulties, modifiers, and formulas for 《特警败北模拟器2》
are defined transparently in `backend.trpg.formula_engine.build_swat2_rule_engine()`
and stored on the project's `rule_engine` field so users can inspect and customize everything.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from backend.trpg.formula_engine import (
    DEFAULT_RANK_SCORES as _RANK_SCORES,
    build_swat2_rule_engine,
    detect_rule_decision,
    evaluate_rule_engine_roll,
    extract_rule_context,
    format_rule_engine_directive,
    is_legacy_swat2_project,
)
from backend.trpg.state_engine import GameState

_SWAT2_DEFAULT_ENGINE = build_swat2_rule_engine()


def is_swat2_auto_dice_project(project_data: Optional[Dict[str, Any]]) -> bool:
    """Return True when the project is SWAT2 or enables SWAT2-style rule_engine."""
    if not isinstance(project_data, dict):
        return False
    raw_re = project_data.get("rule_engine")
    if isinstance(raw_re, dict) and "enabled" in raw_re:
        return bool(raw_re.get("enabled") and raw_re.get("judgment_enabled", True))
    return is_legacy_swat2_project(project_data)


def extract_swat2_context(
    chat_messages: List[Dict[str, Any]],
    active_state: Optional[GameState] = None,
    chat_variables: Optional[Dict[str, Any]] = None,
    *,
    rule_engine: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Build current SWAT2 tactical/attribute/difficulty context via formula_engine."""
    return extract_rule_context(
        rule_engine or _SWAT2_DEFAULT_ENGINE,
        chat_messages,
        active_state,
        chat_variables,
    )


def detect_swat2_decision(
    user_text: str,
    ctx: Dict[str, Any],
    has_history: bool,
    *,
    rule_engine: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    """Detect whether the player turn triggers an action check via formula_engine."""
    return detect_rule_decision(
        rule_engine or _SWAT2_DEFAULT_ENGINE,
        user_text,
        ctx,
        has_history=has_history,
    )


def evaluate_swat2_auto_roll(
    user_text: str,
    chat_messages: List[Dict[str, Any]],
    active_state: Optional[GameState] = None,
    chat_variables: Optional[Dict[str, Any]] = None,
    *,
    forced_roll: Optional[int] = None,
    forced_u: Optional[float] = None,
    rule_engine: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    """Evaluate a SWAT2 decision using the standardized rule_engine formulas."""
    return evaluate_rule_engine_roll(
        rule_engine or _SWAT2_DEFAULT_ENGINE,
        user_text,
        chat_messages,
        active_state,
        chat_variables,
        forced_roll=forced_roll,
        forced_u=forced_u,
    )


def format_swat2_hidden_directive(
    roll: Dict[str, Any],
    *,
    rule_engine: Optional[Dict[str, Any]] = None,
) -> str:
    """Format an anti-meta hidden director directive based on rule_engine config."""
    return format_rule_engine_directive(roll, rule_engine or _SWAT2_DEFAULT_ENGINE)
