# -*- coding: utf-8 -*-
"""Universal customizable interactive setup-deck schema, presets, and prompt renderer.

Replaces hardcoded frontend setup pages (such as Swat2SetupDeck.tsx) with a
standardized, JSON-serializable, user-editable `project["setup_deck"]` module.
Zero dependency on `backend.config` to avoid circular imports.
"""
from __future__ import annotations

import copy
import re
from typing import Any, Dict, List, Optional

_VALID_LAYOUTS = ("cards_2", "cards_3", "cards_4", "pills", "compact_grid", "faction_toggle")
_VALID_FIELD_KINDS = ("text", "textarea", "select")


def _norm_when(raw: Any) -> Dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    out: Dict[str, Any] = {}
    for k, v in raw.items():
        sk = str(k or "").strip()
        if not sk:
            continue
        if isinstance(v, list):
            vals = [str(x).strip() for x in v if str(x).strip()]
            if vals:
                out[sk] = vals
        elif str(v or "").strip():
            out[sk] = str(v).strip()
    return out


def empty_setup_deck() -> Dict[str, Any]:
    """Return a clean disabled default setup_deck config."""
    return {
        "version": 1,
        "enabled": False,
        "template_id": "custom",
        "header": {
            "title": "",
            "subtitle": "",
            "cover_url": "",
            "badge": "",
            "tags": [],
            "accent_danger_when": {},
        },
        "sections": [],
        "notes_enabled": True,
        "notes_label": "补充设定 (可选)",
        "notes_placeholder": "补充开局背景、特殊机制或自定义规则...",
        "notes_prompt_prefix": "**【⚠️ 补充核心设定】**\n",
        "prompt_template": "",
        "start_button_label": "开始游戏",
    }


def normalize_setup_deck(raw: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Normalize a setup_deck config dictionary cleanly while preserving user edits."""
    base = empty_setup_deck()
    if not isinstance(raw, dict):
        return base

    base["version"] = int(raw.get("version") or 1)
    base["enabled"] = bool(raw.get("enabled", False))
    base["template_id"] = str(raw.get("template_id") or "custom").strip() or "custom"

    rh = raw.get("header") if isinstance(raw.get("header"), dict) else {}
    raw_tags = rh.get("tags")
    if isinstance(raw_tags, str):
        tags = [t.strip() for t in re.split(r"[,，]+", raw_tags) if t.strip()]
    elif isinstance(raw_tags, list):
        tags = [str(t).strip() for t in raw_tags if str(t).strip()]
    else:
        tags = []

    base["header"] = {
        "title": str(rh.get("title") or "").strip(),
        "subtitle": str(rh.get("subtitle") or "").strip(),
        "cover_url": str(rh.get("cover_url") or "").strip(),
        "badge": str(rh.get("badge") or "").strip(),
        "tags": tags,
        "accent_danger_when": _norm_when(rh.get("accent_danger_when")),
    }

    sections_out: List[Dict[str, Any]] = []
    for s_idx, sec in enumerate(raw.get("sections") or []):
        if not isinstance(sec, dict):
            continue
        sec_id = str(sec.get("id") or f"sec_{s_idx+1}").strip()
        if not sec_id:
            continue
        layout = str(sec.get("layout") or "cards_3").strip()
        if layout not in _VALID_LAYOUTS:
            layout = "cards_3"

        opts_out: List[Dict[str, Any]] = []
        for o_idx, opt in enumerate(sec.get("options") or []):
            if not isinstance(opt, dict):
                continue
            oid = str(opt.get("id") or f"opt_{o_idx+1}").strip()
            if not oid:
                continue
            attrs_out = []
            for at in opt.get("attrs") or []:
                if isinstance(at, dict) and str(at.get("label") or "").strip():
                    attrs_out.append({"label": str(at["label"]).strip(), "value": str(at.get("value") or "").strip()})

            fields_out = []
            for f_idx, cf in enumerate(opt.get("custom_fields") or []):
                if not isinstance(cf, dict):
                    continue
                fkey = str(cf.get("key") or f"field_{f_idx+1}").strip()
                if not fkey:
                    continue
                fkind = str(cf.get("kind") or "text").strip().lower()
                if fkind not in _VALID_FIELD_KINDS:
                    fkind = "text"
                raw_opts = cf.get("options")
                if isinstance(raw_opts, str):
                    f_opts = [x.strip() for x in re.split(r"[,，]+", raw_opts) if x.strip()]
                elif isinstance(raw_opts, list):
                    f_opts = [str(x).strip() for x in raw_opts if str(x).strip()]
                else:
                    f_opts = []
                fields_out.append(
                    {
                        "key": fkey,
                        "label": str(cf.get("label") or fkey).strip(),
                        "kind": fkind,
                        "default_value": str(cf.get("default_value") or ""),
                        "placeholder": str(cf.get("placeholder") or ""),
                        "options": f_opts,
                    }
                )

            opts_out.append(
                {
                    "id": oid,
                    "title": str(opt.get("title") or oid).strip(),
                    "subtitle": str(opt.get("subtitle") or "").strip(),
                    "badge": str(opt.get("badge") or "").strip(),
                    "description": str(opt.get("description") or "").strip(),
                    "avatar": str(opt.get("avatar") or "").strip(),
                    "avatar_fallback": str(opt.get("avatar_fallback") or "").strip(),
                    "attrs": attrs_out,
                    "danger_accent": bool(opt.get("danger_accent", False)),
                    "when": _norm_when(opt.get("when")),
                    "prompt_text": str(opt.get("prompt_text") or ""),
                    "custom_fields": fields_out,
                }
            )

        sections_out.append(
            {
                "id": sec_id,
                "title": str(sec.get("title") or sec_id).strip(),
                "subtitle": str(sec.get("subtitle") or "").strip(),
                "layout": layout,
                "default_option_id": str(sec.get("default_option_id") or (opts_out[0]["id"] if opts_out else "")).strip(),
                "when": _norm_when(sec.get("when")),
                "options": opts_out,
            }
        )

    base["sections"] = sections_out
    base["notes_enabled"] = bool(raw.get("notes_enabled", True))
    base["notes_label"] = str(raw.get("notes_label") or base["notes_label"])
    base["notes_placeholder"] = str(raw.get("notes_placeholder") or base["notes_placeholder"])
    base["notes_prompt_prefix"] = str(raw.get("notes_prompt_prefix") if raw.get("notes_prompt_prefix") is not None else base["notes_prompt_prefix"])
    base["prompt_template"] = str(raw.get("prompt_template") or "")
    base["start_button_label"] = str(raw.get("start_button_label") or "开始游戏").strip() or "开始游戏"
    return base


# ==================== SWAT2 Standardized Interactive Setup Deck ====================

_SWAT2_ROLE_RANKS = ["S+", "S", "A", "B", "C"]


def _swat2_role_custom_fields(*, is_enemy: bool = False, is_villain: bool = False) -> List[Dict[str, Any]]:
    return [
        {"key": "name", "label": "代号 / 姓名", "kind": "text", "default_value": "", "placeholder": "例：影狐 / 艾伦" if not is_enemy else "例：「黑曼巴」巴雷特"},
        {"key": "gender_age", "label": "性别 / 年龄", "kind": "text", "default_value": "" if (is_enemy or is_villain) else "女 / 16岁", "placeholder": "例：女 / 16岁"},
        {"key": "position", "label": "身份 / 定位", "kind": "text", "default_value": "", "placeholder": "例：特勤干员 / 黑帮头目"},
        {"key": "str", "label": "力量 (STR)", "kind": "select", "default_value": "S" if is_villain or is_enemy else "A", "options": list(_SWAT2_ROLE_RANKS)},
        {"key": "agi", "label": "敏捷 (AGI)", "kind": "select", "default_value": "A" if is_enemy else "S", "options": list(_SWAT2_ROLE_RANKS)},
        {"key": "int", "label": "智力 (INT)", "kind": "select", "default_value": "B", "options": list(_SWAT2_ROLE_RANKS)},
        {"key": "wil", "label": "意志 (WIL)", "kind": "select", "default_value": "S" if is_enemy else "A", "options": list(_SWAT2_ROLE_RANKS)},
        {"key": "appearance", "label": "外貌体征 / 随行规模", "kind": "text", "default_value": "", "placeholder": "例：银发红瞳、娇小纤细"},
        {"key": "personality", "label": "性格弱点 / 战法", "kind": "text", "default_value": "", "placeholder": "例：自尊心极强、易被言语挑衅"},
        {"key": "primary_wep", "label": "武器配给", "kind": "text", "default_value": "", "placeholder": "例：MP7冲锋枪 + 消音手枪"},
        {"key": "gear", "label": "防具与服饰", "kind": "text", "default_value": "", "placeholder": "例：轻量化战术作训服"},
        {"key": "notes", "label": "补充档案 / 特殊机制 (可选)", "kind": "textarea", "default_value": "", "placeholder": "填写隐秘背景、特殊陷阱等..."},
    ]


def _swat2_mission_custom_fields() -> List[Dict[str, Any]]:
    return [
        {"key": "title", "label": "场景名称代号", "kind": "text", "default_value": "黑牢围困行动", "placeholder": "例：黑牢围困行动"},
        {"key": "env", "label": "场地与环境", "kind": "text", "default_value": "暴雨夜废弃码头集装箱区", "placeholder": "例：公海废弃货轮底舱、暴雨夜"},
        {"key": "goal_swat", "label": "特警目标", "kind": "text", "default_value": "守住目标并活捉歼灭潜入之敌", "placeholder": "特警阵营胜利条件"},
        {"key": "goal_boss", "label": "反派目标", "kind": "text", "default_value": "潜入窃取核心情报或活捉守卫后突围", "placeholder": "反派阵营胜利条件"},
        {"key": "notes", "label": "任务类型与特殊规则", "kind": "textarea", "default_value": "", "placeholder": "填写如：人质救援、撤离时限、毒气倒计时等..."},
    ]


def build_swat2_setup_deck() -> Dict[str, Any]:
    """Return standardized, fully editable interactive setup deck for 《特警败北模拟器2》."""
    return normalize_setup_deck(
        {
            "version": 1,
            "enabled": True,
            "template_id": "swat2_setup",
            "header": {
                "title": "特警战败模拟器 2",
                "subtitle": "2032 现代战术对抗（经典双阵营 / 守卫·潜入歼灭）· 建议上下文 15K~24K",
                "cover_url": "/static/presets/swat2/cover.jpg",
                "badge": "R-18G",
                "tags": ["BG", "BL", "MOB", "R18G", "恶堕", "战败", "双阵营·守卫潜入", "自定义开局"],
                "accent_danger_when": {"faction": "villain"},
            },
            "sections": [
                {
                    "id": "faction",
                    "title": "阵营立场",
                    "subtitle": "选择你本局扮演的正方特警或敌对反派",
                    "layout": "faction_toggle",
                    "default_option_id": "swat",
                    "options": [
                        {"id": "swat", "title": "扮演特警（正方）", "badge": "正方", "prompt_text": "特警阵营"},
                        {"id": "villain", "title": "扮演反派（敌方）", "badge": "反派", "danger_accent": True, "prompt_text": "反派阵营"},
                    ],
                },
                {
                    "id": "play_mode",
                    "title": "选择对局模式",
                    "subtitle": "点击卡片切换玩法模式，将同步更新下方阵营、任务与开场指令",
                    "layout": "cards_2",
                    "default_option_id": "classic",
                    "options": [
                        {
                            "id": "classic",
                            "badge": "经典",
                            "title": "经典双阵营对抗模式",
                            "description": "原版攻防视角：特警作为突袭/潜入方深入敌巢调查或强攻；反派坐镇老巢布防、识破卧底并开启火力网反制来犯特警。",
                            "prompt_text": "**【对局模式：经典双阵营对抗模式】**\n- **攻防定位**：本局切换为经典攻防结构（覆盖系统提示词中的默认守卫单模式）：特警为潜入/突袭进攻方，反派为据点坐镇守卫方。",
                        },
                        {
                            "id": "guard_infiltrate",
                            "badge": "新模式",
                            "title": "守卫·潜入歼灭模式",
                            "description": "特警为基地守卫方（据点布防、巡逻反侦察、识破伪装与围捕歼灭）；反派为潜入歼灭方（单人暗杀、剥衣伪装渗透或 2~4 人小组强攻），战败无剧情保护。",
                            "prompt_text": "**【对局模式：守卫·潜入歼灭模式】**\n- **攻防定位**：特警为基地守卫方（据点布防、反侦察、识破伪装与围捕歼灭）；反派为潜入歼灭方（渗透突袭）。\n- **敌我情报与自主权**：双方严格遵守战争迷雾与主角有限视角；非玩家阵营的渗透流派、人数编制、路线与处置方式完全由 GM 暗中自主果断裁决，未获情报前严禁剧透，玩家也不得指导或操控敌方行动。",
                        },
                    ],
                },
                {
                    "id": "infil_style",
                    "title": "我方潜入流派",
                    "layout": "pills",
                    "when": {"faction": "villain", "play_mode": "guard_infiltrate"},
                    "default_option_id": "random",
                    "options": [
                        {"id": "random", "title": "随机组合", "prompt_text": "- **我方潜入流派**：随机组合"},
                        {"id": "solo_stealth", "title": "单人潜行暗杀", "prompt_text": "- **我方潜入流派**：单人潜行暗杀"},
                        {"id": "disguise", "title": "剥衣伪装渗透", "prompt_text": "- **我方潜入流派**：剥衣伪装渗透"},
                        {"id": "squad_assault", "title": "2~4人小组强攻", "prompt_text": "- **我方潜入流派**：2~4人小组强攻"},
                    ],
                },
                {
                    "id": "enemy_intent",
                    "title": "我方战败处置倾向",
                    "layout": "pills",
                    "when": {"faction": "villain", "play_mode": "guard_infiltrate"},
                    "default_option_id": "auto",
                    "options": [
                        {"id": "auto", "title": "AI 临机切换", "prompt_text": "- **我方处置倾向**：AI 临机切换"},
                        {"id": "capture", "title": "活捉凌辱流", "prompt_text": "- **我方处置倾向**：活捉凌辱流"},
                        {"id": "lethal", "title": "致命击杀流", "prompt_text": "- **我方处置倾向**：致命击杀流"},
                    ],
                },
                {
                    "id": "player_role",
                    "title": "玩家扮演角色",
                    "layout": "cards_3",
                    "default_option_id": "swat2",
                    "options": [
                        {
                            "id": "swat2",
                            "when": {"faction": "swat"},
                            "title": "結月",
                            "subtitle": "女 / 16岁 · 狙击 / 侦察",
                            "description": "AWM狙击步枪 · 水手服+部分战术装备",
                            "avatar": "/static/presets/swat2/yuzuki.jpg",
                            "avatar_fallback": "結月",
                            "attrs": [{"label": "力量", "value": "C"}, {"label": "敏捷", "value": "A"}, {"label": "智力", "value": "A"}, {"label": "意志", "value": "C"}],
                            "prompt_text": "**【玩家视角：結月 (特警)】**\n- **年龄/性别**：16岁 / 女 | **定位**：狙击 / 侦察\n- **属性**：**[力量]** C | **[敏捷]** A | **[智力]** A | **[意志]** C\n- **装备**：AWM狙击步枪 / 水手服+部分战术装备",
                        },
                        {
                            "id": "swat1",
                            "when": {"faction": "swat"},
                            "title": "洛云",
                            "subtitle": "男 / 16岁 · 突破 / 调查",
                            "description": "HK416突击步枪 · 全套战术装备",
                            "avatar": "/static/presets/swat2/luoyun.jpg",
                            "avatar_fallback": "洛云",
                            "attrs": [{"label": "力量", "value": "B"}, {"label": "敏捷", "value": "B"}, {"label": "智力", "value": "A"}, {"label": "意志", "value": "B"}],
                            "prompt_text": "**【玩家视角：洛云 (特警)】**\n- **年龄/性别**：16岁 / 男 | **定位**：突破 / 调查\n- **属性**：**[力量]** B | **[敏捷]** B | **[智力]** A | **[意志]** B\n- **装备**：HK416突击步枪 / 全套战术装备",
                        },
                        {
                            "id": "swat_custom",
                            "when": {"faction": "swat"},
                            "title": "自定义玩家干员",
                            "description": "构建属于你的全新特勤干员，各项属性、外貌与武器装备由你亲自指定。",
                            "custom_fields": _swat2_role_custom_fields(is_enemy=False, is_villain=False),
                            "prompt_text": "**【玩家视角：{{name}} (自定义特警干员)】**\n- **代号/姓名**：{{name}} | **性别/年龄**：{{gender_age}}\n- **职位/定位**：{{position}}\n- **属性**：**[STR]** {{str}} | **[AGI]** {{agi}} | **[INT]** {{int}} | **[WIL]** {{wil}}\n- **外貌体征**：{{appearance}}\n- **性格弱点**：{{personality}}\n- **武器配给**：{{primary_wep}}\n- **战术防具**：{{gear}}\n- **补充设定**：{{notes}}",
                        },
                        {
                            "id": "villain1",
                            "when": {"faction": "villain"},
                            "danger_accent": True,
                            "title": "「首领」鲁克",
                            "subtitle": "男 / 45岁 · 跨国黑帮教父",
                            "description": "支配、征服、重金雇佣武装分子猫捉老鼠",
                            "avatar": "/static/presets/swat2/rook.jpg",
                            "avatar_fallback": "鲁克",
                            "attrs": [{"label": "STR", "value": "S"}, {"label": "AGI", "value": "C"}, {"label": "INT", "value": "B"}, {"label": "WIL", "value": "S"}],
                            "prompt_text": "**【玩家扮演反派：「首领」鲁克】**\n- **身份**：跨国军火/毒品集团黑帮教父 | **年龄/性别**：45岁 / 男\n- **属性**：**[STR]** S | **[AGI]** C | **[INT]** B | **[WIL]** S\n- **战术倾向**：支配，征服，蹂躏。动用重金雇佣的武装分子消耗特警，如同猫捉老鼠般玩弄对手。",
                        },
                        {
                            "id": "villain2",
                            "when": {"faction": "villain"},
                            "danger_accent": True,
                            "title": "「血蛇」克洛伊",
                            "subtitle": "女 / 32岁 · 顶尖 PMC 指挥官",
                            "description": "特种反制、火力网、诡雷陷阱亲自下场碾压",
                            "avatar": "/static/presets/swat2/chloe.jpg",
                            "avatar_fallback": "克洛伊",
                            "attrs": [{"label": "STR", "value": "B"}, {"label": "AGI", "value": "S"}, {"label": "INT", "value": "S"}, {"label": "WIL", "value": "C"}],
                            "prompt_text": "**【玩家扮演反派：「血蛇」克洛伊】**\n- **身份**：叛逃的顶尖 PMC (佣兵) 指挥官 | **年龄/性别**：32岁 / 女\n- **属性**：**[STR]** B | **[AGI]** S | **[INT]** S | **[WIL]** C\n- **战术倾向**：特种战术反制、火力网布置、诡雷陷阱。在关键时刻亲自下场用极致的武力碾压特警。",
                        },
                        {
                            "id": "villain_custom",
                            "when": {"faction": "villain"},
                            "danger_accent": True,
                            "title": "自定义玩家 BOSS",
                            "description": "定制你的潜入首脑或冷酷头目，策划渗透突袭并碾压守卫基地的特警。",
                            "custom_fields": _swat2_role_custom_fields(is_enemy=False, is_villain=True),
                            "prompt_text": "**【玩家扮演反派：{{name}} (自定义 BOSS)】**\n- **代号/姓名**：{{name}} | **性别/年龄**：{{gender_age}}\n- **职位/身份**：{{position}}\n- **属性**：**[STR]** {{str}} | **[AGI]** {{agi}} | **[INT]** {{int}} | **[WIL]** {{wil}}\n- **外貌体征**：{{appearance}}\n- **性格与战法**：{{personality}}\n- **常用武器**：{{primary_wep}}\n- **防具服饰**：{{gear}}\n- **追加设定**：{{notes}}",
                        },
                    ],
                },
                {
                    "id": "enemy",
                    "title": "交锋对手设定",
                    "layout": "cards_4",
                    "default_option_id": "e_villain_random_guard",
                    "options": [
                        {
                            "id": "e_villain_random_guard",
                            "when": {"faction": "swat", "play_mode": "guard_infiltrate"},
                            "title": "随机潜入反派 (默认)",
                            "description": "由 GM 结合任务环境与难度在暗处独立生成未知刺客、军阀或佣兵团；未查明情报前处于战争迷雾中，全程自主果断行动。",
                            "prompt_text": "**【潜入方反派势力：随机生成 (GM 暗箱独立裁决)】**\n- **机制设定**：由 GM 结合当前选择的场景、难度与战局环境，**在暗处独立**确定前来渗透或突袭的未知反派首脑/刺客小组（人数、流派、装备与处置倾向严禁开局剧透）；敌人全程独立果断出手，绝不磨蹭或由玩家指导。",
                        },
                        {
                            "id": "e_villain1_guard",
                            "when": {"faction": "swat", "play_mode": "guard_infiltrate"},
                            "title": "「首领」鲁克 势力",
                            "subtitle": "S / C / B / S · 人海重火力",
                            "description": "45岁男性黑帮教父，率重装佣兵渗透强攻，擅长包围压制。",
                            "avatar": "/static/presets/swat2/rook.jpg",
                            "avatar_fallback": "鲁克",
                            "prompt_text": "**【潜入方反派势力：「首领」鲁克 突袭集团】**\n- **头目身份**：45岁男性黑帮教父 | **[STR]** S | **[AGI]** C | **[INT]** B | **[WIL]** S\n- **阵营特征**：手下拥有数十名重装亡命徒与佣兵，惯用强攻渗透、包围压制与重火力抢夺据点。",
                        },
                        {
                            "id": "e_villain2_guard",
                            "when": {"faction": "swat", "play_mode": "guard_infiltrate"},
                            "title": "「血蛇」克洛伊 战团",
                            "subtitle": "B / S / S / C · 诡雷暗杀",
                            "description": "32岁女性PMC指挥官，精锐小队潜行渗透、伪装突袭与特种反制。",
                            "avatar": "/static/presets/swat2/chloe.jpg",
                            "avatar_fallback": "克洛伊",
                            "prompt_text": "**【潜入方反派势力：「血蛇」克洛伊 渗透战团】**\n- **头目身份**：32岁女性顶尖雇佣兵指挥官 | **[STR]** B | **[AGI]** S | **[INT]** S | **[WIL]** C\n- **阵营特征**：精锐佣兵小队，擅长无声潜入、伪装暗杀、诡雷陷阱与极度致命的特种反制。",
                        },
                        {
                            "id": "e_villain_custom_guard",
                            "when": {"faction": "swat", "play_mode": "guard_infiltrate"},
                            "title": "自定义潜入 BOSS",
                            "description": "亲自设计潜入首脑、渗透编制、特殊武器与审讯手段。",
                            "custom_fields": _swat2_role_custom_fields(is_enemy=True, is_villain=True),
                            "prompt_text": "**【潜入方反派势力：自定义渗透势力 / BOSS】**\n- **头目代号/姓名**：{{name}} | **性别/年龄**：{{gender_age}}\n- **势力/身份**：{{position}}\n- **头目属性**：**[STR]** {{str}} | **[AGI]** {{agi}} | **[INT]** {{int}} | **[WIL]** {{wil}}\n- **体征/兵力规模**：{{appearance}}\n- **性格/折磨手段**：{{personality}}\n- **敌方配备武器**：{{primary_wep}}\n- **敌方工事防具**：{{gear}}\n- **特殊机制与陷阱**：{{notes}}",
                        },
                        {
                            "id": "e_villain_random_classic",
                            "when": {"faction": "swat", "play_mode": "classic"},
                            "title": "随机反派 (默认)",
                            "description": "由 GM 结合任务环境与难度在暗处独立生成镇守据点的未知反派首脑或佣兵团；未侦察前保持战争迷雾，敌方自主果断布防拦截。",
                            "prompt_text": "**【敌对反派势力：随机生成 (GM 暗箱独立裁决)】**\n- **机制设定**：由 GM 结合当前选择的场景、难度与战局环境，**在暗处独立**设定镇守据点的未知反派头目、兵力与陷阱（严禁未侦察即在开局剧透）；敌方全程独立果断应对，绝不配合玩家演出或拖延。",
                        },
                        {
                            "id": "e_villain1_classic",
                            "when": {"faction": "swat", "play_mode": "classic"},
                            "title": "「首领」鲁克 势力",
                            "subtitle": "S / C / B / S · 人海重火力",
                            "description": "45岁男性黑帮教父，手下数十名重装佣兵，擅长重火力围剿据点反制。",
                            "avatar": "/static/presets/swat2/rook.jpg",
                            "avatar_fallback": "鲁克",
                            "prompt_text": "**【敌对反派势力：「首领」鲁克 集团】**\n- **头目身份**：45岁男性黑帮教父 | **[STR]** S | **[AGI]** C | **[INT]** B | **[WIL]** S\n- **阵营特征**：手下拥有数十名重装亡命徒与佣兵，惯用包围网与重火力压制据点。",
                        },
                        {
                            "id": "e_villain2_classic",
                            "when": {"faction": "swat", "play_mode": "classic"},
                            "title": "「血蛇」克洛伊 战团",
                            "subtitle": "B / S / S / C · 诡雷暗杀",
                            "description": "32岁女性PMC指挥官，精锐佣兵守卫防线，擅长诡雷伏击与特种反制。",
                            "avatar": "/static/presets/swat2/chloe.jpg",
                            "avatar_fallback": "克洛伊",
                            "prompt_text": "**【敌对反派势力：「血蛇」克洛伊 战团】**\n- **头目身份**：32岁女性顶尖雇佣兵指挥官 | **[STR]** B | **[AGI]** S | **[INT]** S | **[WIL]** C\n- **阵营特征**：精锐佣兵小队，擅长设伏、诡雷暗杀与极度致命的特种反制。",
                        },
                        {
                            "id": "e_villain_custom_classic",
                            "when": {"faction": "swat", "play_mode": "classic"},
                            "title": "自定义敌对 BOSS",
                            "description": "亲自设计敌对头目、据点兵力、特殊陷阱与审讯手段。",
                            "custom_fields": _swat2_role_custom_fields(is_enemy=True, is_villain=True),
                            "prompt_text": "**【敌对反派势力：自定义犯罪势力 / BOSS】**\n- **头目代号/姓名**：{{name}} | **性别/年龄**：{{gender_age}}\n- **势力/身份**：{{position}}\n- **头目属性**：**[STR]** {{str}} | **[AGI]** {{agi}} | **[INT]** {{int}} | **[WIL]** {{wil}}\n- **体征/兵力规模**：{{appearance}}\n- **性格/折磨手段**：{{personality}}\n- **敌方配备武器**：{{primary_wep}}\n- **敌方工事防具**：{{gear}}\n- **特殊机制与陷阱**：{{notes}}",
                        },
                        {
                            "id": "e_swat_random_guard",
                            "when": {"faction": "villain", "play_mode": "guard_infiltrate"},
                            "title": "随机守卫特警 (默认)",
                            "description": "由 AI 结合任务环境动态指派值守基地的特勤干员、布防倾向与搜捕警力配置。",
                            "prompt_text": "**【守卫方特警势力：随机生成 (AI 动态裁决)】**\n- **机制设定**：由 AI 结合当前选择的场景、难度与战局环境，自动随机生成具备完整设定、布防倾向与搜捕手段的守卫小队长/值守负责人（包含性别外貌、值守兵力、防卫设施与审讯手段）。",
                        },
                        {
                            "id": "e_swat2_guard",
                            "when": {"faction": "villain", "play_mode": "guard_infiltrate"},
                            "title": "特勤干员：結月",
                            "subtitle": "16岁女 · C / A / A / C",
                            "description": "AWM制高点狙击警戒，近战肉搏薄弱，被潜入近身极易失控崩溃。",
                            "avatar": "/static/presets/swat2/yuzuki.jpg",
                            "avatar_fallback": "結月",
                            "prompt_text": "**【守卫方特警：結月 (狙击/警戒干员)】**\n- **特征**：16岁女性特警 | **[力量]** C | **[敏捷]** A | **[智力]** A | **[意志]** C\n- **装备武装**：AWM高精度狙击步枪 | **对抗倾向**：外围制高点狙击警戒，近战薄弱易被潜入制住瓦解",
                        },
                        {
                            "id": "e_swat1_guard",
                            "when": {"faction": "villain", "play_mode": "guard_infiltrate"},
                            "title": "特勤干员：洛云",
                            "subtitle": "16岁男 · B / B / A / B",
                            "description": "负责巡逻布防，年轻冒进，容易为掩护队友落入佯攻圈套。",
                            "avatar": "/static/presets/swat2/luoyun.jpg",
                            "avatar_fallback": "洛云",
                            "prompt_text": "**【守卫方特警：洛云 (巡逻/反制干员)】**\n- **特征**：16岁男性特警 | **[力量]** B | **[敏捷]** B | **[智力]** A | **[意志]** B\n- **装备武装**：HK416突击步枪 / 战术防具 | **对抗倾向**：据点巡逻反侦察，年轻急躁易落入佯攻圈套",
                        },
                        {
                            "id": "e_swat_custom_guard",
                            "when": {"faction": "villain", "play_mode": "guard_infiltrate"},
                            "title": "自定义守卫特警",
                            "description": "设定驻守基地的特警干员或值守小队形象、布防短板与警力配置。",
                            "custom_fields": _swat2_role_custom_fields(is_enemy=True, is_villain=False),
                            "prompt_text": "**【守卫方特警势力：自定义守卫小队 / 值守负责人】**\n- **代号/姓名**：{{name}} | **性别/年龄**：{{gender_age}}\n- **职位/警种**：{{position}}\n- **对手属性**：**[STR]** {{str}} | **[AGI]** {{agi}} | **[INT]** {{int}} | **[WIL]** {{wil}}\n- **外貌体态/随行警力**：{{appearance}}\n- **性格弱点/作战习惯**：{{personality}}\n- **警用武器配给**：{{primary_wep}}\n- **特战防具装备**：{{gear}}\n- **特警支援机制**：{{notes}}",
                        },
                        {
                            "id": "e_swat_random_classic",
                            "when": {"faction": "villain", "play_mode": "classic"},
                            "title": "随机特警小队 (默认)",
                            "description": "由 AI 结合任务环境动态指派突入据点的特警小队长与随行突击队员。",
                            "prompt_text": "**【来犯特警势力：随机生成 (AI 动态裁决)】**\n- **机制设定**：由 AI 结合当前选择的场景与难度，自动指派经验程度不同的特警小队长率领警员突入据点。",
                        },
                        {
                            "id": "e_swat2_classic",
                            "when": {"faction": "villain", "play_mode": "classic"},
                            "title": "特勤干员：結月",
                            "subtitle": "16岁女 · C / A / A / C",
                            "description": "外围高点渗透狙击，近战肉搏薄弱，一旦被截住极易失控崩溃。",
                            "avatar": "/static/presets/swat2/yuzuki.jpg",
                            "avatar_fallback": "結月",
                            "prompt_text": "**【来犯特警：結月 (外围狙击干员)】**\n- **特征**：16岁女性特警 | **[力量]** C | **[敏捷]** A | **[智力]** A | **[意志]** C\n- **装备武装**：AWM高精度狙击步枪 | **对抗倾向**：外围高点渗透侦察，近战薄弱易被围捕瓦解",
                        },
                        {
                            "id": "e_swat1_classic",
                            "when": {"faction": "villain", "play_mode": "classic"},
                            "title": "特勤干员：洛云",
                            "subtitle": "16岁男 · B / B / A / B",
                            "description": "正面突击干员，年轻冒进，容易孤军深入落入反派围捕圈套。",
                            "avatar": "/static/presets/swat2/luoyun.jpg",
                            "avatar_fallback": "洛云",
                            "prompt_text": "**【来犯特警：洛云 (前线突击干员)】**\n- **特征**：16岁男性特警 | **[力量]** B | **[敏捷]** B | **[智力]** A | **[意志]** B\n- **装备武装**：HK416突击步枪 / 战术防具 | **对抗倾向**：正面突入破门强攻，年轻急躁易落入圈套",
                        },
                        {
                            "id": "e_swat_custom_classic",
                            "when": {"faction": "villain", "play_mode": "classic"},
                            "title": "自定义敌对特警",
                            "description": "设定前来突击的特警干员形象、能力弱点与随行警力配置。",
                            "custom_fields": _swat2_role_custom_fields(is_enemy=True, is_villain=False),
                            "prompt_text": "**【来犯特警势力：自定义敌对干员 / 突击队】**\n- **代号/姓名**：{{name}} | **性别/年龄**：{{gender_age}}\n- **职位/警种**：{{position}}\n- **对手属性**：**[STR]** {{str}} | **[AGI]** {{agi}} | **[INT]** {{int}} | **[WIL]** {{wil}}\n- **外貌体态/随行警力**：{{appearance}}\n- **性格弱点/作战习惯**：{{personality}}\n- **警用武器配给**：{{primary_wep}}\n- **特战防具装备**：{{gear}}\n- **特警支援机制**：{{notes}}",
                        },
                    ],
                },
                {
                    "id": "mission",
                    "title": "选择任务场景",
                    "layout": "cards_4",
                    "default_option_id": "m1_guard",
                    "options": [
                        {
                            "id": "m1_guard",
                            "when": {"play_mode": "guard_infiltrate"},
                            "title": "任务一：秘密潜入（守卫防潜）",
                            "description": "反派单人秘密潜入基地；守卫不触发警报即布防搜捕、活捉歼灭之。",
                            "prompt_text": "**【任务模式：秘密潜入】**\n- **交锋点**：反派潜入守卫基地刺探/歼灭目标；守卫方封锁监控与巡逻网，在潜入者得手或突围前将其搜索拦截并捕获。",
                        },
                        {
                            "id": "m2_guard",
                            "when": {"play_mode": "guard_infiltrate"},
                            "title": "任务二：换装卧底（识破伪装）",
                            "description": "反派伪装渗透基地腹地窃取情报；守卫识破身份当场围捕。",
                            "prompt_text": "**【任务模式：换装卧底】**\n- **交锋点**：反派换上伪装混入守卫基地腹地；守卫在众多人员中识破伪装并秘密围捕渗透者。",
                        },
                        {
                            "id": "m3_guard",
                            "when": {"play_mode": "guard_infiltrate"},
                            "title": "任务三：全面歼灭（据点突袭）",
                            "description": "反派小队强攻突袭基地；守卫拉响警报锁死闸门开启火力网反杀。",
                            "prompt_text": "**【任务模式：全面歼灭】**\n- **交锋点**：反派小队正面突袭守卫基地；守卫方开启全基地防卫系统与火力网实施反杀全歼。",
                        },
                        {
                            "id": "custom_mission_guard",
                            "when": {"play_mode": "guard_infiltrate"},
                            "title": "自定义场景模拟",
                            "description": "自由设定战场环境、胜负目标与特殊机制。",
                            "custom_fields": _swat2_mission_custom_fields(),
                            "prompt_text": "**【任务模式：{{title}}】**\n- **环境**：{{env}}\n- **胜利条件**：守卫方特警目标（{{goal_swat}}） VS 潜入方反派目标（{{goal_boss}}）\n- **特殊机制**：{{notes}}",
                        },
                        {
                            "id": "m1_classic",
                            "when": {"play_mode": "classic"},
                            "title": "任务一：秘密潜入（特警潜入）",
                            "description": "特警调查清除目标；反派搜索拦截抓获潜入者。",
                            "prompt_text": "**【任务模式：秘密潜入】**\n- **交锋点**：特警前往隐秘据点调查/清除目标；反派全图搜索拦截潜入者并在其得手前将其捕获。",
                        },
                        {
                            "id": "m2_classic",
                            "when": {"play_mode": "classic"},
                            "title": "任务二：换装卧底（特警卧底）",
                            "description": "特警伪装渗透虎穴；反派识破身份当场围捕。",
                            "prompt_text": "**【任务模式：换装卧底】**\n- **交锋点**：特警换上伪装潜入敌方会场/腹地；反派在众多人群中识破并秘密围捕卧底。",
                        },
                        {
                            "id": "m3_classic",
                            "when": {"play_mode": "classic"},
                            "title": "任务三：全面歼灭（特警强攻）",
                            "description": "特警正面强攻老巢；反派拉响警报开启火力网。",
                            "prompt_text": "**【任务模式：全面歼灭】**\n- **交锋点**：特警正面突袭强攻基地；反派开启全基地防卫系统与火力网实施全歼。",
                        },
                        {
                            "id": "custom_mission_classic",
                            "when": {"play_mode": "classic"},
                            "title": "自定义场景模拟",
                            "description": "自由设定战场环境、胜负目标与特殊机制。",
                            "custom_fields": _swat2_mission_custom_fields(),
                            "prompt_text": "**【任务模式：{{title}}】**\n- **环境**：{{env}}\n- **胜利条件**：特警目标（{{goal_swat}}） VS 反派目标（{{goal_boss}}）\n- **特殊机制**：{{notes}}",
                        },
                    ],
                },
                {
                    "id": "difficulty",
                    "title": "游戏难度",
                    "layout": "compact_grid",
                    "default_option_id": "普通",
                    "options": [
                        {"id": "简单", "title": "简单", "subtitle": "高容错", "prompt_text": "简单"},
                        {"id": "普通", "title": "普通", "subtitle": "均势攻防", "prompt_text": "普通"},
                        {"id": "困难", "title": "困难", "subtitle": "极易陷落", "prompt_text": "困难"},
                        {"id": "地狱", "title": "地狱", "subtitle": "绝望死境", "prompt_text": "地狱"},
                    ],
                },
                {
                    "id": "pov",
                    "title": "叙事视角",
                    "layout": "compact_grid",
                    "default_option_id": "第三人称",
                    "options": [
                        {"id": "第一人称", "title": "第一人称", "subtitle": "以「我」为主体", "prompt_text": "第一人称"},
                        {"id": "第二人称", "title": "第二人称", "subtitle": "以「你」沉浸代入", "prompt_text": "第二人称"},
                        {"id": "第三人称", "title": "第三人称", "subtitle": "紧贴主角有限视角 (默认)", "prompt_text": "第三人称"},
                    ],
                },
                {
                    "id": "rating",
                    "title": "内容尺度",
                    "layout": "compact_grid",
                    "default_option_id": "R18&R18G",
                    "options": [
                        {"id": "全年龄", "title": "全年龄", "subtitle": "纯战术对抗", "prompt_text": "全年龄"},
                        {"id": "R18", "title": "R18", "subtitle": "战败受辱拘束", "prompt_text": "R18"},
                        {"id": "R18&R18G", "title": "R18&R18G", "subtitle": "凌辱残虐极致 (默认)", "prompt_text": "R18&R18G"},
                    ],
                },
            ],
            "notes_enabled": True,
            "notes_label": "设定补充 (可选)",
            "notes_placeholder": "补充背景、特定交火场景或特殊机制...",
            "notes_prompt_prefix": "**【⚠️ 补充核心设定】**\n",
            "prompt_template": (
                "{{play_mode}}\n\n"
                "{{infil_style}}\n"
                "{{enemy_intent}}\n\n"
                "{{player_role}}\n\n"
                "{{enemy}}\n\n"
                "{{mission}}\n\n"
                "**【⚙️ 核心运行规则】**\n"
                "- **游戏难度**：{{difficulty_title}}\n"
                "- **叙述视角**：{{pov_title}}（严格战争迷雾：未获足够情报前严禁描写未暴露敌人的位置、对话、内心或准备动作）\n"
                "- **敌方AI铁律**：敌方完全独立且极度果断——抓到玩家垂枪、分神或盲区破绽当回合立刻动手，严禁多轮悬停磨蹭，也不得让玩家指导敌方行动\n"
                "- **尺度限制**：{{rating_title}}{{notes_block}}\n\n"
                "开场白：请严格遵循上述【{{difficulty_title}}难度】、【{{pov_title}}视角】与【{{rating_title}}尺度】要求，"
                "进入【准备阶段】并给玩家至少三个具有策略深度的剧情抉择。"
            ),
            "start_button_label": "开始游戏",
        }
    )


def _swat2_role_custom_fields_en(*, is_enemy: bool = False, is_villain: bool = False) -> List[Dict[str, Any]]:
    return [
        {"key": "name", "label": "Codename / Name", "kind": "text", "default_value": "", "placeholder": "e.g. Shadow Fox / Allen" if not is_enemy else "e.g. 'Black Mamba' Barrett"},
        {"key": "gender_age", "label": "Gender / Age", "kind": "text", "default_value": "" if (is_enemy or is_villain) else "Female / 16", "placeholder": "e.g. Female / 16"},
        {"key": "position", "label": "Role / Affiliation", "kind": "text", "default_value": "", "placeholder": "e.g. SWAT Operator / Syndicate Boss"},
        {"key": "str", "label": "STR", "kind": "select", "default_value": "S" if is_villain or is_enemy else "A", "options": list(_SWAT2_ROLE_RANKS)},
        {"key": "agi", "label": "AGI", "kind": "select", "default_value": "A" if is_enemy else "S", "options": list(_SWAT2_ROLE_RANKS)},
        {"key": "int", "label": "INT", "kind": "select", "default_value": "B", "options": list(_SWAT2_ROLE_RANKS)},
        {"key": "wil", "label": "WIL", "kind": "select", "default_value": "S" if is_enemy else "A", "options": list(_SWAT2_ROLE_RANKS)},
        {"key": "appearance", "label": "Appearance / Escort Size", "kind": "text", "default_value": "", "placeholder": "e.g. Silver hair, red eyes, slender"},
        {"key": "personality", "label": "Traits / Tactics", "kind": "text", "default_value": "", "placeholder": "e.g. Proud, easily baited by taunts"},
        {"key": "primary_wep", "label": "Weapon Loadout", "kind": "text", "default_value": "", "placeholder": "e.g. MP7 SMG + Suppressed Pistol"},
        {"key": "gear", "label": "Armor & Attire", "kind": "text", "default_value": "", "placeholder": "e.g. Lightweight tactical fatigues"},
        {"key": "notes", "label": "Extra Notes / Mechanics (Optional)", "kind": "textarea", "default_value": "", "placeholder": "Secret backstory, special traps, or custom rules..."},
    ]


def _swat2_mission_custom_fields_en() -> List[Dict[str, Any]]:
    return [
        {"key": "title", "label": "Operation Codename", "kind": "text", "default_value": "Operation Blackhold", "placeholder": "e.g. Operation Blackhold"},
        {"key": "env", "label": "Environment & Terrain", "kind": "text", "default_value": "Stormy abandoned harbor container yard", "placeholder": "e.g. Derelict cargo ship hold at night"},
        {"key": "goal_swat", "label": "SWAT Objective", "kind": "text", "default_value": "Secure the sector and capture or eliminate infiltrators", "placeholder": "SWAT victory condition"},
        {"key": "goal_boss", "label": "Villain Objective", "kind": "text", "default_value": "Infiltrate for intel or capture defenders and exfiltrate", "placeholder": "Villain victory condition"},
        {"key": "notes", "label": "Mission Rules & Special Hazards", "kind": "textarea", "default_value": "", "placeholder": "e.g. Hostage rescue, extraction timer, gas countdown..."},
    ]


def build_swat2_setup_deck_en() -> Dict[str, Any]:
    """Return full English interactive setup deck for SWAT Defeat Simulator 2."""
    return normalize_setup_deck(
        {
            "version": 1,
            "enabled": True,
            "template_id": "swat2_setup",
            "header": {
                "title": "SWAT Defeat Simulator 2",
                "subtitle": "2032 Tactical Warfare (Classic Dual-Faction / Guard·Infiltrate) · 15K-24K Context Recommended",
                "cover_url": "/static/presets/swat2/cover.jpg",
                "badge": "R-18G",
                "tags": ["BG", "BL", "MOB", "R18G", "Corruption", "Defeat", "Dual-Faction", "Custom Start"],
                "accent_danger_when": {"faction": "villain"},
            },
            "sections": [
                {
                    "id": "faction",
                    "title": "Faction Alignment",
                    "subtitle": "Choose whether to play as SWAT (Defender/Operative) or Hostile Villain",
                    "layout": "faction_toggle",
                    "default_option_id": "swat",
                    "options": [
                        {"id": "swat", "title": "Play as SWAT", "badge": "SWAT", "prompt_text": "SWAT Faction"},
                        {"id": "villain", "title": "Play as Villain", "badge": "Villain", "danger_accent": True, "prompt_text": "Villain Faction"},
                    ],
                },
                {
                    "id": "play_mode",
                    "title": "Select Game Mode",
                    "subtitle": "Switch asymmetry mode—factions, enemies, and opening directive adapt automatically",
                    "layout": "cards_2",
                    "default_option_id": "classic",
                    "options": [
                        {
                            "id": "classic",
                            "badge": "Classic",
                            "title": "Classic Dual-Faction Mode",
                            "description": "Original assault structure: SWAT infiltrates or storms a hostile stronghold; Villains hold the lair, spot moles, and trap incoming operatives.",
                            "prompt_text": "**[Game Mode: Classic Dual-Faction Confrontation]**\n- **Roles**: Classic structure—SWAT is the infiltrating/raiding attacker while the Villain faction holds the fortified lair.",
                        },
                        {
                            "id": "guard_infiltrate",
                            "badge": "New Mode",
                            "title": "Guard & Infiltrate Mode",
                            "description": "SWAT defends a secure base (patrols, counter-recon, spotting disguises, encirclement). Villains infiltrate (solo stealth assassination, stripped uniform disguise, or 2-4 squad assault). Zero plot armor.",
                            "prompt_text": "**[Game Mode: Guard & Infiltrate Mode]**\n- **Roles**: SWAT acts as the base defender (fortifying, counter-recon, spotting disguises, capturing/eliminating intruders); Villains act as the infiltrating strike force.\n- **Fog of War & Enemy Agency**: Strictly obey limited protagonist senses and Fog of War. Unrevealed enemy tactics, squad size, routes, and capture/kill decisions are controlled solely and decisively by the GM—never spoiled beforehand and never scripted by the player.",
                        },
                    ],
                },
                {
                    "id": "infil_style",
                    "title": "Our Infiltration Style",
                    "layout": "pills",
                    "when": {"faction": "villain", "play_mode": "guard_infiltrate"},
                    "default_option_id": "random",
                    "options": [
                        {"id": "random", "title": "Mixed Tactics", "prompt_text": "- **Our Infiltration Style**: Mixed Tactics"},
                        {"id": "solo_stealth", "title": "Solo Stealth Kill", "prompt_text": "- **Our Infiltration Style**: Solo Stealth Assassination"},
                        {"id": "disguise", "title": "Uniform Disguise", "prompt_text": "- **Our Infiltration Style**: Stripped-Uniform Disguise"},
                        {"id": "squad_assault", "title": "2-4 Squad Raid", "prompt_text": "- **Our Infiltration Style**: 2-4 Member Squad Assault"},
                    ],
                },
                {
                    "id": "enemy_intent",
                    "title": "Our Capture / Kill Tendency",
                    "layout": "pills",
                    "when": {"faction": "villain", "play_mode": "guard_infiltrate"},
                    "default_option_id": "auto",
                    "options": [
                        {"id": "auto", "title": "AI Dynamic", "prompt_text": "- **Our Disposition**: AI Dynamic Switching"},
                        {"id": "capture", "title": "Capture & Abuse", "prompt_text": "- **Our Disposition**: Live Capture & Abuse"},
                        {"id": "lethal", "title": "Lethal Execution", "prompt_text": "- **Our Disposition**: Lethal Elimination"},
                    ],
                },
                {
                    "id": "player_role",
                    "title": "Protagonist Selection",
                    "layout": "cards_3",
                    "default_option_id": "swat2",
                    "options": [
                        {
                            "id": "swat2",
                            "when": {"faction": "swat"},
                            "title": "Yuzuki",
                            "subtitle": "Female / 16 · Sniper / Recon",
                            "description": "AWM Sniper Rifle · Sailor uniform + light tactical gear",
                            "avatar": "/static/presets/swat2/yuzuki.jpg",
                            "avatar_fallback": "Yuzuki",
                            "attrs": [{"label": "STR", "value": "C"}, {"label": "AGI", "value": "A"}, {"label": "INT", "value": "A"}, {"label": "WIL", "value": "C"}],
                            "prompt_text": "**[Player POV: Yuzuki (SWAT)]**\n- **Age/Gender**: 16 / Female | **Role**: Sniper / Recon\n- **Stats**: **[STR]** C | **[AGI]** A | **[INT]** A | **[WIL]** C\n- **Loadout**: AWM Sniper Rifle / Sailor uniform + light tactical gear",
                        },
                        {
                            "id": "swat1",
                            "when": {"faction": "swat"},
                            "title": "Luoyun",
                            "subtitle": "Male / 16 · Breacher / Investigator",
                            "description": "HK416 Assault Rifle · Full tactical armor kit",
                            "avatar": "/static/presets/swat2/luoyun.jpg",
                            "avatar_fallback": "Luoyun",
                            "attrs": [{"label": "STR", "value": "B"}, {"label": "AGI", "value": "B"}, {"label": "INT", "value": "A"}, {"label": "WIL", "value": "B"}],
                            "prompt_text": "**[Player POV: Luoyun (SWAT)]**\n- **Age/Gender**: 16 / Male | **Role**: Breacher / Investigator\n- **Stats**: **[STR]** B | **[AGI]** B | **[INT]** A | **[WIL]** B\n- **Loadout**: HK416 Assault Rifle / Full tactical armor kit",
                        },
                        {
                            "id": "swat_custom",
                            "when": {"faction": "swat"},
                            "title": "Custom SWAT Operative",
                            "description": "Build your own SWAT operative with custom stats, appearance, and gear.",
                            "custom_fields": _swat2_role_custom_fields_en(is_enemy=False, is_villain=False),
                            "prompt_text": "**[Player POV: {{name}} (Custom SWAT Operative)]**\n- **Codename/Name**: {{name}} | **Gender/Age**: {{gender_age}}\n- **Role**: {{position}}\n- **Stats**: **[STR]** {{str}} | **[AGI]** {{agi}} | **[INT]** {{int}} | **[WIL]** {{wil}}\n- **Appearance**: {{appearance}}\n- **Traits & Flaws**: {{personality}}\n- **Weapons**: {{primary_wep}}\n- **Tactical Gear**: {{gear}}\n- **Extra Notes**: {{notes}}",
                        },
                        {
                            "id": "villain1",
                            "when": {"faction": "villain"},
                            "danger_accent": True,
                            "title": "'Boss' Rook",
                            "subtitle": "Male / 45 · Cartel Godfather",
                            "description": "Domination, conquest, merc swarms wearing down SWAT like prey",
                            "avatar": "/static/presets/swat2/rook.jpg",
                            "avatar_fallback": "Rook",
                            "attrs": [{"label": "STR", "value": "S"}, {"label": "AGI", "value": "C"}, {"label": "INT", "value": "B"}, {"label": "WIL", "value": "S"}],
                            "prompt_text": "**[Player Villain: 'Boss' Rook]**\n- **Identity**: Transnational Arms/Drug Syndicate Godfather | **Age/Gender**: 45 / Male\n- **Stats**: **[STR]** S | **[AGI]** C | **[INT]** B | **[WIL]** S\n- **Tactics**: Domination, conquest, brutal attrition using heavily armed mercenaries.",
                        },
                        {
                            "id": "villain2",
                            "when": {"faction": "villain"},
                            "danger_accent": True,
                            "title": "'Blood Viper' Chloe",
                            "subtitle": "Female / 32 · Elite PMC Commander",
                            "description": "Special-ops counterplay, crossfire grids, and lethal personal intervention",
                            "avatar": "/static/presets/swat2/chloe.jpg",
                            "avatar_fallback": "Chloe",
                            "attrs": [{"label": "STR", "value": "B"}, {"label": "AGI", "value": "S"}, {"label": "INT", "value": "S"}, {"label": "WIL", "value": "C"}],
                            "prompt_text": "**[Player Villain: 'Blood Viper' Chloe]**\n- **Identity**: Rogue Elite PMC Commander | **Age/Gender**: 32 / Female\n- **Stats**: **[STR]** B | **[AGI]** S | **[INT]** S | **[WIL]** C\n- **Tactics**: Special-ops counter-tactics, killzones, booby traps, and overwhelming close combat.",
                        },
                        {
                            "id": "villain_custom",
                            "when": {"faction": "villain"},
                            "danger_accent": True,
                            "title": "Custom Villain BOSS",
                            "description": "Design your own syndicate mastermind or ruthless infiltrator.",
                            "custom_fields": _swat2_role_custom_fields_en(is_enemy=False, is_villain=True),
                            "prompt_text": "**[Player Villain: {{name}} (Custom BOSS)]**\n- **Codename/Name**: {{name}} | **Gender/Age**: {{gender_age}}\n- **Title/Faction**: {{position}}\n- **Stats**: **[STR]** {{str}} | **[AGI]** {{agi}} | **[INT]** {{int}} | **[WIL]** {{wil}}\n- **Appearance**: {{appearance}}\n- **Traits & Tactics**: {{personality}}\n- **Weapons**: {{primary_wep}}\n- **Gear**: {{gear}}\n- **Extra Notes**: {{notes}}",
                        },
                    ],
                },
                {
                    "id": "enemy",
                    "title": "Opposing Force Setup",
                    "layout": "cards_4",
                    "default_option_id": "e_villain_random_guard",
                    "options": [
                        {
                            "id": "e_villain_random_guard",
                            "when": {"faction": "swat", "play_mode": "guard_infiltrate"},
                            "title": "Random Infiltrators (Default)",
                            "description": "GM secretly generates unknown assassins or mercs under strict Fog of War; they act decisively without spoilers.",
                            "prompt_text": "**[Infiltrating Villain Force: Random (Hidden GM Determination)]**\n- **Rules**: GM secretly assigns the infiltrating boss/assassin squad, numbers, loadout, and capture/kill intent. Keep unspotted details strictly hidden under Fog of War; enemies strike decisively without stalling.",
                        },
                        {
                            "id": "e_villain1_guard",
                            "when": {"faction": "swat", "play_mode": "guard_infiltrate"},
                            "title": "'Boss' Rook's Syndicate",
                            "subtitle": "S / C / B / S · Heavy Attrition",
                            "description": "45yo male syndicate godfather leading armored mercs in overwhelming raids.",
                            "avatar": "/static/presets/swat2/rook.jpg",
                            "avatar_fallback": "Rook",
                            "prompt_text": "**[Infiltrating Villain Force: 'Boss' Rook's Strike Group]**\n- **Leader**: 45yo Male Cartel Godfather | **[STR]** S | **[AGI]** C | **[INT]** B | **[WIL]** S\n- **Profile**: Commands dozens of armored desperadoes favoring encirclement and heavy suppressive fire.",
                        },
                        {
                            "id": "e_villain2_guard",
                            "when": {"faction": "swat", "play_mode": "guard_infiltrate"},
                            "title": "'Blood Viper' Chloe's Unit",
                            "subtitle": "B / S / S / C · Stealth & Traps",
                            "description": "32yo female PMC commander specializing in silent kills, disguises, and traps.",
                            "avatar": "/static/presets/swat2/chloe.jpg",
                            "avatar_fallback": "Chloe",
                            "prompt_text": "**[Infiltrating Villain Force: 'Blood Viper' Chloe's PMC Unit]**\n- **Leader**: 32yo Female Elite PMC Commander | **[STR]** B | **[AGI]** S | **[INT]** S | **[WIL]** C\n- **Profile**: Veteran covert squad excelling at silent infiltration, disguised assassinations, and booby traps.",
                        },
                        {
                            "id": "e_villain_custom_guard",
                            "when": {"faction": "swat", "play_mode": "guard_infiltrate"},
                            "title": "Custom Infiltrator BOSS",
                            "description": "Define custom enemy commander, squad composition, weapons, and interrogation methods.",
                            "custom_fields": _swat2_role_custom_fields_en(is_enemy=True, is_villain=True),
                            "prompt_text": "**[Infiltrating Villain Force: Custom BOSS]**\n- **Codename/Name**: {{name}} | **Gender/Age**: {{gender_age}}\n- **Faction/Title**: {{position}}\n- **Stats**: **[STR]** {{str}} | **[AGI]** {{agi}} | **[INT]** {{int}} | **[WIL]** {{wil}}\n- **Appearance/Forces**: {{appearance}}\n- **Traits/Methods**: {{personality}}\n- **Enemy Weapons**: {{primary_wep}}\n- **Fortifications/Gear**: {{gear}}\n- **Special Mechanics**: {{notes}}",
                        },
                        {
                            "id": "e_villain_random_classic",
                            "when": {"faction": "swat", "play_mode": "classic"},
                            "title": "Random Hostile Faction (Default)",
                            "description": "GM secretly prepares base defenders and traps under strict Fog of War.",
                            "prompt_text": "**[Hostile Villain Force: Random (Hidden GM Determination)]**\n- **Rules**: GM secretly configures the stronghold commander, garrison, and traps under strict Fog of War. Enemies react decisively without waiting for player cues.",
                        },
                        {
                            "id": "e_villain1_classic",
                            "when": {"faction": "swat", "play_mode": "classic"},
                            "title": "'Boss' Rook's Syndicate",
                            "subtitle": "S / C / B / S · Heavy Attrition",
                            "description": "45yo male godfather fortifying the lair with heavy merc squads.",
                            "avatar": "/static/presets/swat2/rook.jpg",
                            "avatar_fallback": "Rook",
                            "prompt_text": "**[Hostile Villain Force: 'Boss' Rook's Syndicate]**\n- **Leader**: 45yo Male Cartel Godfather | **[STR]** S | **[AGI]** C | **[INT]** B | **[WIL]** S\n- **Profile**: Heavy merc garrison relying on crossfire nets and relentless suppression.",
                        },
                        {
                            "id": "e_villain2_classic",
                            "when": {"faction": "swat", "play_mode": "classic"},
                            "title": "'Blood Viper' Chloe's Unit",
                            "subtitle": "B / S / S / C · Traps & Counter-Ops",
                            "description": "32yo female PMC commander defending with lethal ambushes and counter-ops.",
                            "avatar": "/static/presets/swat2/chloe.jpg",
                            "avatar_fallback": "Chloe",
                            "prompt_text": "**[Hostile Villain Force: 'Blood Viper' Chloe's PMC Unit]**\n- **Leader**: 32yo Female PMC Commander | **[STR]** B | **[AGI]** S | **[INT]** S | **[WIL]** C\n- **Profile**: Elite PMC defenders using ambush points, tripwires, and ruthless special tactics.",
                        },
                        {
                            "id": "e_villain_custom_classic",
                            "when": {"faction": "swat", "play_mode": "classic"},
                            "title": "Custom Hostile BOSS",
                            "description": "Define custom enemy boss, garrison forces, and traps.",
                            "custom_fields": _swat2_role_custom_fields_en(is_enemy=True, is_villain=True),
                            "prompt_text": "**[Hostile Villain Force: Custom BOSS]**\n- **Codename/Name**: {{name}} | **Gender/Age**: {{gender_age}}\n- **Faction/Title**: {{position}}\n- **Stats**: **[STR]** {{str}} | **[AGI]** {{agi}} | **[INT]** {{int}} | **[WIL]** {{wil}}\n- **Appearance/Forces**: {{appearance}}\n- **Traits/Methods**: {{personality}}\n- **Enemy Weapons**: {{primary_wep}}\n- **Defenses/Gear**: {{gear}}\n- **Special Mechanics**: {{notes}}",
                        },
                        {
                            "id": "e_swat_random_guard",
                            "when": {"faction": "villain", "play_mode": "guard_infiltrate"},
                            "title": "Random SWAT Defenders (Default)",
                            "description": "AI dynamically deploys SWAT garrison officers and patrol networks.",
                            "prompt_text": "**[Defending SWAT Force: Random (AI Dynamic Deployment)]**\n- **Rules**: AI deploys the defending SWAT squad lead, patrol strength, security systems, and interrogation vulnerabilities.",
                        },
                        {
                            "id": "e_swat2_guard",
                            "when": {"faction": "villain", "play_mode": "guard_infiltrate"},
                            "title": "Operative: Yuzuki",
                            "subtitle": "16F · C / A / A / C",
                            "description": "AWM overwatch sniper; weak in melee if approached silently.",
                            "avatar": "/static/presets/swat2/yuzuki.jpg",
                            "avatar_fallback": "Yuzuki",
                            "prompt_text": "**[Defending SWAT: Yuzuki (Overwatch Sniper)]**\n- **Profile**: 16yo Female SWAT | **[STR]** C | **[AGI]** A | **[INT]** A | **[WIL]** C\n- **Loadout**: AWM Sniper Rifle | **Vulnerability**: Covers perimeter from high ground; fragile in melee if ambushed up close.",
                        },
                        {
                            "id": "e_swat1_guard",
                            "when": {"faction": "villain", "play_mode": "guard_infiltrate"},
                            "title": "Operative: Luoyun",
                            "subtitle": "16M · B / B / A / B",
                            "description": "Patrol responder; aggressive and easily baited by feints.",
                            "avatar": "/static/presets/swat2/luoyun.jpg",
                            "avatar_fallback": "Luoyun",
                            "prompt_text": "**[Defending SWAT: Luoyun (Patrol Officer)]**\n- **Profile**: 16yo Male SWAT | **[STR]** B | **[AGI]** B | **[INT]** A | **[WIL]** B\n- **Loadout**: HK416 Rifle / Tactical Armor | **Vulnerability**: Active patrol; impulsive when covering teammates.",
                        },
                        {
                            "id": "e_swat_custom_guard",
                            "when": {"faction": "villain", "play_mode": "guard_infiltrate"},
                            "title": "Custom SWAT Defenders",
                            "description": "Customize defending SWAT officer, flaws, and garrison force.",
                            "custom_fields": _swat2_role_custom_fields_en(is_enemy=True, is_villain=False),
                            "prompt_text": "**[Defending SWAT Force: Custom Squad]**\n- **Codename/Name**: {{name}} | **Gender/Age**: {{gender_age}}\n- **Unit/Role**: {{position}}\n- **Stats**: **[STR]** {{str}} | **[AGI]** {{agi}} | **[INT]** {{int}} | **[WIL]** {{wil}}\n- **Appearance/Escort**: {{appearance}}\n- **Flaws/Habits**: {{personality}}\n- **Weapons**: {{primary_wep}}\n- **Armor/Gear**: {{gear}}\n- **Support Mechanics**: {{notes}}",
                        },
                        {
                            "id": "e_swat_random_classic",
                            "when": {"faction": "villain", "play_mode": "classic"},
                            "title": "Random SWAT Assault Team (Default)",
                            "description": "AI dynamically assigns incoming SWAT team leader and breachers.",
                            "prompt_text": "**[Incoming SWAT Force: Random (AI Dynamic Deployment)]**\n- **Rules**: AI assigns an infiltrating or breaching SWAT leader and support officers based on chosen difficulty.",
                        },
                        {
                            "id": "e_swat2_classic",
                            "when": {"faction": "villain", "play_mode": "classic"},
                            "title": "Operative: Yuzuki",
                            "subtitle": "16F · C / A / A / C",
                            "description": "Perimeter sniper infiltrator; easily subdued if cornered in CQC.",
                            "avatar": "/static/presets/swat2/yuzuki.jpg",
                            "avatar_fallback": "Yuzuki",
                            "prompt_text": "**[Incoming SWAT: Yuzuki (Perimeter Sniper)]**\n- **Profile**: 16yo Female SWAT | **[STR]** C | **[AGI]** A | **[INT]** A | **[WIL]** C\n- **Loadout**: AWM Sniper Rifle | **Vulnerability**: Weak in close-quarters grappling.",
                        },
                        {
                            "id": "e_swat1_classic",
                            "when": {"faction": "villain", "play_mode": "classic"},
                            "title": "Operative: Luoyun",
                            "subtitle": "16M · B / B / A / B",
                            "description": "Frontline breacher; rash and prone to overextending into traps.",
                            "avatar": "/static/presets/swat2/luoyun.jpg",
                            "avatar_fallback": "Luoyun",
                            "prompt_text": "**[Incoming SWAT: Luoyun (Frontline Breacher)]**\n- **Profile**: 16yo Male SWAT | **[STR]** B | **[AGI]** B | **[INT]** A | **[WIL]** B\n- **Loadout**: HK416 Rifle / Tactical Armor | **Vulnerability**: Aggressive frontline pusher susceptible to ambushes.",
                        },
                        {
                            "id": "e_swat_custom_classic",
                            "when": {"faction": "villain", "play_mode": "classic"},
                            "title": "Custom Hostile SWAT",
                            "description": "Customize attacking SWAT operative, flaws, and strike squad.",
                            "custom_fields": _swat2_role_custom_fields_en(is_enemy=True, is_villain=False),
                            "prompt_text": "**[Incoming SWAT Force: Custom Strike Team]**\n- **Codename/Name**: {{name}} | **Gender/Age**: {{gender_age}}\n- **Unit/Role**: {{position}}\n- **Stats**: **[STR]** {{str}} | **[AGI]** {{agi}} | **[INT]** {{int}} | **[WIL]** {{wil}}\n- **Appearance/Escort**: {{appearance}}\n- **Flaws/Habits**: {{personality}}\n- **Weapons**: {{primary_wep}}\n- **Armor/Gear**: {{gear}}\n- **Support Mechanics**: {{notes}}",
                        },
                    ],
                },
                {
                    "id": "mission",
                    "title": "Mission Scenario",
                    "layout": "cards_4",
                    "default_option_id": "m1_guard",
                    "options": [
                        {
                            "id": "m1_guard",
                            "when": {"play_mode": "guard_infiltrate"},
                            "title": "Mission 1: Covert Infiltration",
                            "description": "Villain sneaks into the base; SWAT patrols and intercepts before compromise.",
                            "prompt_text": "**[Mission: Covert Infiltration]**\n- **Objective**: Villains secretly infiltrate the defended compound; SWAT tightens cameras and patrols to hunt down and capture or eliminate intruders.",
                        },
                        {
                            "id": "m2_guard",
                            "when": {"play_mode": "guard_infiltrate"},
                            "title": "Mission 2: Disguised Mole",
                            "description": "Villain dons a stolen uniform to slip inside; SWAT spots and ambushes the impostor.",
                            "prompt_text": "**[Mission: Disguised Mole]**\n- **Objective**: Villains blend into base personnel using stolen uniforms; SWAT must expose the disguise and isolate the infiltrator.",
                        },
                        {
                            "id": "m3_guard",
                            "when": {"play_mode": "guard_infiltrate"},
                            "title": "Mission 3: Total Assault",
                            "description": "Villain strike team storms the compound; SWAT triggers lockdown and crossfire.",
                            "prompt_text": "**[Mission: Total Assault]**\n- **Objective**: Villains mount a full-force assault; SWAT activates blast doors and defensive killzones.",
                        },
                        {
                            "id": "custom_mission_guard",
                            "when": {"play_mode": "guard_infiltrate"},
                            "title": "Custom Scenario",
                            "description": "Customize battlefield terrain, win conditions, and special hazards.",
                            "custom_fields": _swat2_mission_custom_fields_en(),
                            "prompt_text": "**[Mission: {{title}}]**\n- **Environment**: {{env}}\n- **Objectives**: SWAT ({{goal_swat}}) vs Villain ({{goal_boss}})\n- **Special Mechanics**: {{notes}}",
                        },
                        {
                            "id": "m1_classic",
                            "when": {"play_mode": "classic"},
                            "title": "Mission 1: Covert Recon",
                            "description": "SWAT infiltrates hostile turf; Villains sweep and trap intruders.",
                            "prompt_text": "**[Mission: Covert Recon]**\n- **Objective**: SWAT infiltrates a hidden cartel compound; Villains sweep every sector to capture operatives.",
                        },
                        {
                            "id": "m2_classic",
                            "when": {"play_mode": "classic"},
                            "title": "Mission 2: Deep Undercover",
                            "description": "SWAT slips into a syndicate gathering in disguise; Villains hunt the mole.",
                            "prompt_text": "**[Mission: Deep Undercover]**\n- **Objective**: SWAT goes undercover inside enemy territory; Villains expose and corner the impostor.",
                        },
                        {
                            "id": "m3_classic",
                            "when": {"play_mode": "classic"},
                            "title": "Mission 3: Stronghold Raid",
                            "description": "SWAT breaches the enemy base; Villains seal exits and unleash crossfire.",
                            "prompt_text": "**[Mission: Stronghold Raid]**\n- **Objective**: SWAT storms the enemy stronghold head-on; Villains activate full base lockdown and traps.",
                        },
                        {
                            "id": "custom_mission_classic",
                            "when": {"play_mode": "classic"},
                            "title": "Custom Scenario",
                            "description": "Customize battlefield terrain, win conditions, and special hazards.",
                            "custom_fields": _swat2_mission_custom_fields_en(),
                            "prompt_text": "**[Mission: {{title}}]**\n- **Environment**: {{env}}\n- **Objectives**: SWAT ({{goal_swat}}) vs Villain ({{goal_boss}})\n- **Special Mechanics**: {{notes}}",
                        },
                    ],
                },
                {
                    "id": "difficulty",
                    "title": "Difficulty",
                    "layout": "compact_grid",
                    "default_option_id": "Normal",
                    "options": [
                        {"id": "Easy", "title": "Easy", "subtitle": "Forgiving", "prompt_text": "Easy"},
                        {"id": "Normal", "title": "Normal", "subtitle": "Balanced", "prompt_text": "Normal"},
                        {"id": "Hard", "title": "Hard", "subtitle": "Lethal Stakes", "prompt_text": "Hard"},
                        {"id": "Hell", "title": "Hell", "subtitle": "Merciless", "prompt_text": "Hell"},
                    ],
                },
                {
                    "id": "pov",
                    "title": "Narrative POV",
                    "layout": "compact_grid",
                    "default_option_id": "3rd Person",
                    "options": [
                        {"id": "1st Person", "title": "1st Person", "subtitle": "I / Me perspective", "prompt_text": "1st Person"},
                        {"id": "2nd Person", "title": "2nd Person", "subtitle": "You immersion", "prompt_text": "2nd Person"},
                        {"id": "3rd Person", "title": "3rd Person", "subtitle": "Tight limited POV (Default)", "prompt_text": "3rd Person"},
                    ],
                },
                {
                    "id": "rating",
                    "title": "Content Rating",
                    "layout": "compact_grid",
                    "default_option_id": "R18&R18G",
                    "options": [
                        {"id": "All-Ages", "title": "All-Ages", "subtitle": "Pure tactical combat", "prompt_text": "All-Ages"},
                        {"id": "R18", "title": "R18", "subtitle": "Defeat & bondage", "prompt_text": "R18"},
                        {"id": "R18&R18G", "title": "R18&R18G", "subtitle": "Hardcore abuse & gore (Default)", "prompt_text": "R18&R18G"},
                    ],
                },
            ],
            "notes_enabled": True,
            "notes_label": "Extra Notes (Optional)",
            "notes_placeholder": "Add custom background, specific combat scenario, or special mechanics...",
            "notes_prompt_prefix": "**[Extra Core Settings]**\n",
            "prompt_template": (
                "{{play_mode}}\n\n"
                "{{infil_style}}\n"
                "{{enemy_intent}}\n\n"
                "{{player_role}}\n\n"
                "{{enemy}}\n\n"
                "{{mission}}\n\n"
                "**[CORE SYSTEM RULES]**\n"
                "- **Difficulty**: {{difficulty_title}}\n"
                "- **Narrative POV**: {{pov_title}} (Strict Fog of War: NEVER reveal unspotted enemies' positions, speech, inner thoughts, or ambush prep before actual intel)\n"
                "- **Decisive Enemy AI**: Hostiles are 100% autonomous and merciless—if the player lowers a weapon, loses focus, or exposes a blind spot, strike immediately this turn; never stall or ask the player how enemies should act\n"
                "- **Content Rating**: {{rating_title}}{{notes_block}}\n\n"
                "Opening: Follow the [{{difficulty_title}} Difficulty], [{{pov_title}} POV], and [{{rating_title}} Rating] strictly, write everything in English, enter the [Preparation Phase], and offer at least 3 tactical choices."
            ),
            "start_button_label": "Start Game",
        }
    )


def build_fantasy_setup_deck() -> Dict[str, Any]:
    """Fantasy RPG interactive setup deck template."""
    return normalize_setup_deck(
        {
            "version": 1,
            "enabled": True,
            "template_id": "fantasy_setup",
            "header": {
                "title": "奇幻冒险开局构筑",
                "subtitle": "选择主角职业、出身与冒险难度，自动带入数值并展开第一幕",
                "badge": "D20 / HP·MP",
                "tags": ["剑与魔法", "高自由度", "自定义开局"],
            },
            "sections": [
                {
                    "id": "role_class",
                    "title": "选择职业与初始属性",
                    "layout": "cards_3",
                    "default_option_id": "mage",
                    "options": [
                        {
                            "id": "mage",
                            "title": "奥术学徒",
                            "subtitle": "高魔力 / 远程施法",
                            "description": "精通元素咏唱与炼金解析，脆弱但法术强度极高。",
                            "attrs": [{"label": "力量", "value": "8"}, {"label": "敏捷", "value": "12"}, {"label": "智力", "value": "16"}, {"label": "体质", "value": "10"}],
                            "prompt_text": "**【玩家角色：奥术学徒】**\n- **属性**：力量 8 | 敏捷 12 | 智力 16 | 体质 10 | 意志 14",
                        },
                        {
                            "id": "knight",
                            "title": "落魄骑士",
                            "subtitle": "高生命 / 正面近战",
                            "description": "身披磨损铁甲的剑士，格挡与硬拼能力出众。",
                            "attrs": [{"label": "力量", "value": "15"}, {"label": "敏捷", "value": "12"}, {"label": "智力", "value": "10"}, {"label": "体质", "value": "15"}],
                            "prompt_text": "**【玩家角色：落魄骑士】**\n- **属性**：力量 15 | 敏捷 12 | 智力 10 | 体质 15 | 意志 12",
                        },
                        {
                            "id": "custom_adventurer",
                            "title": "自定义冒险者",
                            "description": "自定姓名、出身背景与初始专长。",
                            "custom_fields": [
                                {"key": "hero_name", "label": "主角姓名", "kind": "text", "default_value": "艾林"},
                                {"key": "origin", "label": "出身与特长", "kind": "text", "default_value": "边疆游侠，擅长追踪与短弓"},
                            ],
                            "prompt_text": "**【玩家角色：{{hero_name}}】**\n- **出身特长**：{{origin}}",
                        },
                    ],
                },
                {
                    "id": "start_scene",
                    "title": "选择开场地点",
                    "layout": "cards_2",
                    "default_option_id": "tavern",
                    "options": [
                        {"id": "tavern", "title": "边陲雨夜酒馆", "description": "壁炉微暖，神秘委托人正在角落等你。", "prompt_text": "**【开场地点】**：边陲雨夜酒馆，刚接下一桩报酬异常丰厚却古怪的秘密委托。"},
                        {"id": "ruins", "title": "失落星陨遗迹入口", "description": "古代石门在午夜自行开启，魔力潮汐涌出。", "prompt_text": "**【开场地点】**：失落星陨遗迹外围石阶，石门刚在雷雨中自行敞开。"},
                    ],
                },
                {
                    "id": "difficulty",
                    "title": "冒险难度",
                    "layout": "compact_grid",
                    "default_option_id": "普通",
                    "options": [
                        {"id": "简单", "title": "简单", "subtitle": "轻冒险", "prompt_text": "简单"},
                        {"id": "普通", "title": "普通", "subtitle": "标准平衡", "prompt_text": "普通"},
                        {"id": "困难", "title": "困难", "subtitle": "硬核险境", "prompt_text": "困难"},
                    ],
                },
            ],
            "notes_enabled": True,
            "notes_label": "补充角色秘密或期望剧情 (可选)",
            "prompt_template": "{{role_class}}\n\n{{start_scene}}\n\n**【游戏难度】**：{{difficulty_title}}{{notes_block}}\n\n请直接以高张力画面拉开第一幕，并给出 4 个差异化行动选项。",
            "start_button_label": "踏上冒险",
        }
    )


def build_coc_setup_deck() -> Dict[str, Any]:
    """CoC mystery investigation setup deck template."""
    return normalize_setup_deck(
        {
            "version": 1,
            "enabled": True,
            "template_id": "coc_setup",
            "header": {
                "title": "克苏鲁调查员档案配置",
                "subtitle": "选定调查员身份、案发地点与 SAN 压迫尺度，立即展开调查",
                "badge": "CoC D100",
                "tags": ["悬疑调查", "克苏鲁", "理智检定"],
            },
            "sections": [
                {
                    "id": "investigator",
                    "title": "调查员职业",
                    "layout": "cards_3",
                    "default_option_id": "detective",
                    "options": [
                        {"id": "detective", "title": "私家侦探", "subtitle": "敏锐侦查 / 潜行追踪", "prompt_text": "**【调查员身份】**：经验老道的私家侦探（擅长现场勘查、潜伏追踪与套话）。"},
                        {"id": "doctor", "title": "法医 / 精神科医师", "subtitle": "医学解剖 / 心理稳定", "prompt_text": "**【调查员身份】**：冷静但早已见惯畸形死状的法医与精神科医师。"},
                        {
                            "id": "custom_inv",
                            "title": "自定义调查员",
                            "custom_fields": [
                                {"key": "inv_name", "label": "姓名与职业", "kind": "text", "default_value": "林默 · 古董钟表修复师"},
                            ],
                            "prompt_text": "**【调查员身份】**：{{inv_name}}",
                        },
                    ],
                },
                {
                    "id": "case_location",
                    "title": "异常事件起点",
                    "layout": "cards_2",
                    "default_option_id": "fog_port",
                    "options": [
                        {"id": "fog_port", "title": "雾港断时钟老宅", "description": "所有怀表都停在 00:07 的孤岛渔村。", "prompt_text": "**【调查起点】**：1926年被海雾封锁的雾港孤岛老宅，屋里所有时钟全停在 00:07。"},
                        {"id": "asylum", "title": "暴雨夜旧疗养院", "description": "地下档案室传来指甲刮擦铁门的声音。", "prompt_text": "**【调查起点】**：暴雨夜封院已久的北翼疗养院，地下档案室传出规律刮擦声。"},
                    ],
                },
            ],
            "notes_enabled": True,
            "notes_label": "补充执念 / 随身物品 (可选)",
            "prompt_template": "{{investigator}}\n\n{{case_location}}{{notes_block}}\n\n请以压抑细腻的笔触开启第一幕调查，保持悬疑与未知感。",
            "start_button_label": "开始调查",
        }
    )


def build_fast_trpg_setup_deck() -> Dict[str, Any]:
    """Quick TRPG interactive new-chat setup deck (zh-CN)."""
    return normalize_setup_deck(
        {
            "version": 1,
            "enabled": True,
            "template_id": "fast_trpg_setup",
            "header": {
                "title": "极速跑团 · 快速开局",
                "subtitle": "选定题材、主角定位与开场节奏，一键展开高张力第一幕；也可直接在底部输入框自由输入开局",
                "badge": "极速 D20",
                "tags": ["即选即玩", "动态检定", "自由沙盒"],
            },
            "sections": [
                {
                    "id": "world",
                    "title": "1. 选择题材与开场剧本",
                    "subtitle": "点击即选，支持自定义任意世界观",
                    "layout": "cards_3",
                    "default_option_id": "ashbell",
                    "options": [
                        {
                            "id": "ashbell",
                            "title": "圣女与暗巷",
                            "badge": "暗黑奇幻",
                            "subtitle": "雨夜蒸汽 · 追捕救援",
                            "description": "雨夜蒸汽下城区，在钟楼暗巷撞见浑身湿透、正被教会黑衣审讯官追捕的银发见习圣女。",
                            "prompt_text": "**【开场剧本：圣女与暗巷（暗黑奇幻）】**\n- **开场情境**：雨夜蒸汽下城区，我因旧伤放缓脚步，在钟楼暗巷拐角偶然撞见浑身湿透、正被教会黑衣审讯官封巷追捕的银发见习圣女。",
                        },
                        {
                            "id": "fogport",
                            "title": "雾港断时钟",
                            "badge": "悬疑调查",
                            "subtitle": "1926 孤岛 · 午夜异象",
                            "description": "1926年被海雾封锁的孤岛渔村，推开钟表匠老宅铁门，屋里所有怀表全停在 00:07。",
                            "prompt_text": "**【开场剧本：雾港断时钟（悬疑调查）】**\n- **开场情境**：1926年被海雾封锁的孤岛渔村，我提着煤油灯推开钟表匠老宅生锈的铁门，壁炉余烬尚温，屋内所有怀表与座钟却诡异地全部停在 00:07。",
                        },
                        {
                            "id": "xianxia",
                            "title": "太虚剑阁卧底",
                            "badge": "古风仙侠",
                            "subtitle": "魔宗暗桩 · 潜入博弈",
                            "description": "潜入正道第一剑宗藏经阁盗取剑印，推门却撞见闭关百年的清冷师尊独自在月下擦剑。",
                            "prompt_text": "**【开场剧本：太虚剑阁卧底（古风仙侠）】**\n- **开场情境**：我是魔教安插在正道第一剑宗「太虚剑阁」的亲传弟子，今夜奉命潜入禁地藏经阁盗取剑印，却在推门瞬间迎面撞见闭关百年的清冷师尊独自在月下擦剑。",
                        },
                        {
                            "id": "cyberpunk",
                            "title": "霓虹义体猎人",
                            "badge": "赛博朋克",
                            "subtitle": "2089 黑市 · 芯片危机",
                            "description": "酸雨黑市废弃义体诊所，加密芯片雇主刚死在手术台上，门外响起企业浮空装甲车警报。",
                            "prompt_text": "**【开场剧本：霓虹义体猎人（赛博朋克）】**\n- **开场情境**：2089年的霓虹底层黑市，我正准备交接一枚高价加密芯片，却发现雇主早已死在废弃义体诊所的手术台上，而诊所外突然响起企业浮空装甲车的包围警报。",
                        },
                        {
                            "id": "urban_rules",
                            "title": "午夜末班列车",
                            "badge": "规则怪谈",
                            "subtitle": "密闭车厢 · 诡异守则",
                            "description": "误乘深夜时刻表上不存在的末班地铁，广播突然响起绝不能违反的三条乘客守则。",
                            "prompt_text": "**【开场剧本：午夜末班列车（规则怪谈）】**\n- **开场情境**：加班至深夜的我误入一班时刻表上不存在的末班地铁，车门锁死驶入漆黑隧道，头顶广播用失真的女声播报起「三条绝不能违反的乘客守则」。",
                        },
                        {
                            "id": "custom_world",
                            "title": "自由沙盒 / 自定世界",
                            "badge": "自定义",
                            "subtitle": "动漫同人 · 原创设定",
                            "description": "自定义世界观、动漫同人背景与想开局的切入点。",
                            "custom_fields": [
                                {
                                    "key": "world_setting",
                                    "label": "世界观与题材",
                                    "kind": "text",
                                    "default_value": "高自由度原创奇幻/悬疑混合世界",
                                    "placeholder": "例：战锤40K巢都 / 现代都市异能 / 剑与魔法边境领地...",
                                },
                                {
                                    "key": "opening_hook",
                                    "label": "期望开场情境",
                                    "kind": "textarea",
                                    "default_value": "直接从一场突如其来的高张力危机事件切入第一幕",
                                    "placeholder": "描述你想一开局就置身的地点、冲突或神秘事件...",
                                },
                            ],
                            "prompt_text": "**【开场题材与世界观】**：{{world_setting}}\n- **开场情境**：{{opening_hook}}",
                        },
                    ],
                },
                {
                    "id": "protagonist",
                    "title": "2. 主角定位与开局特长",
                    "subtitle": "决定开场身份与应对危机的拿手手段",
                    "layout": "cards_4",
                    "default_option_id": "auto_fit",
                    "options": [
                        {
                            "id": "auto_fit",
                            "title": "贴合剧本默认身份",
                            "subtitle": "零门槛直接开演",
                            "description": "按所选剧本自动匹配最合适的出身、装备与当下处境。",
                            "prompt_text": "**【主角定位】**：贴合当前剧本的自适应主角身份，携带符合世界观的基础随身装备。",
                        },
                        {
                            "id": "tactician",
                            "title": "冷静谋士 / 侦查系",
                            "subtitle": "高洞察 · 善推理破局",
                            "description": "擅长微表情观察、潜行跟踪、情报拼图与临场话术交涉。",
                            "prompt_text": "**【主角定位：冷静谋士 / 侦查系】**\n- **专长风格**：洞察敏锐、擅长线索推理、微表情识破、潜行匿踪与心理博弈交涉；正面肉搏并非强项。",
                        },
                        {
                            "id": "vanguard",
                            "title": "硬派战力 / 行动派",
                            "subtitle": "高身手 · 正面突围",
                            "description": "受过严酷实战训练，擅长近身搏杀、器械拆解与绝境强突。",
                            "prompt_text": "**【主角定位：硬派战力 / 行动派】**\n- **专长风格**：反应迅捷、精通实战格斗与武器运用，擅长高风险突袭与正面对抗；面对精妙机关或话术陷阱时需谨慎应对。",
                        },
                        {
                            "id": "custom_hero",
                            "title": "自定义主角",
                            "subtitle": "自定称呼 · 特长弱点",
                            "description": "输入你的专属姓名/代号、性格特征或随身信物。",
                            "custom_fields": [
                                {
                                    "key": "hero_name",
                                    "label": "主角姓名 / 代号",
                                    "kind": "text",
                                    "default_value": "贴合世界观自动生成",
                                    "placeholder": "例：林彻 / 编号09 / 见习魔导士艾琳...",
                                },
                                {
                                    "key": "hero_traits",
                                    "label": "身份特长与随身物",
                                    "kind": "text",
                                    "default_value": "反应机敏、随身带着一件来历不明的旧信物",
                                    "placeholder": "例：前法医兼黑客，左眼植入旧型热成像义眼...",
                                },
                            ],
                            "prompt_text": "**【主角定位】**：{{hero_name}}（{{hero_traits}}）",
                        },
                    ],
                },
                {
                    "id": "tone",
                    "title": "剧情氛围与节奏",
                    "layout": "compact_grid",
                    "default_option_id": "suspense",
                    "options": [
                        {"id": "suspense", "title": "高张力危机", "subtitle": "步步紧逼 · 强冲突", "prompt_text": "高张力危机（局势紧凑、突发威胁不断）"},
                        {"id": "immersive", "title": "慢热沉浸探索", "subtitle": "重细节 · 悬念伏笔", "prompt_text": "慢热沉浸探索（注重环境细节、人物互动与暗线伏笔）"},
                        {"id": "lighthearted", "title": "轻快冒险反转", "subtitle": "犀利吐糟 · 灵巧破局", "prompt_text": "轻快冒险反转（节奏明快、角色鲜活、充满意外转折）"},
                    ],
                },
                {
                    "id": "difficulty",
                    "title": "危机难度与代价",
                    "layout": "compact_grid",
                    "default_option_id": "standard",
                    "options": [
                        {"id": "casual", "title": "轻松体验", "subtitle": "重故事 · 容错较高", "prompt_text": "轻松体验（偏重剧情演绎与探索，检定宽容但仍有波折）"},
                        {"id": "standard", "title": "标准博弈", "subtitle": "有来有回 · 真实代价", "prompt_text": "标准博弈（逻辑严密、敌方具备主动行动力，失误会付出明确代价）"},
                        {"id": "hardcore", "title": "硬核严酷", "subtitle": "无光环 · 高致命风险", "prompt_text": "硬核严酷（毫无主角光环，资源紧缺、误判即面临重伤被擒或彻底败北）"},
                    ],
                },
                {
                    "id": "pov",
                    "title": "叙事视角",
                    "layout": "compact_grid",
                    "default_option_id": "second",
                    "options": [
                        {"id": "second", "title": "第二人称「你」", "subtitle": "经典跑团沉浸代入", "prompt_text": "第二人称（「你」）沉浸视角，严格遵循主角感官范围，不剧透未知盲区"},
                        {"id": "first", "title": "第一人称「我」", "subtitle": "贴身心理独白", "prompt_text": "第一人称（「我」）贴身视角，突出心理反应与感官冲击，严禁上帝视角剧透"},
                        {"id": "third", "title": "第三人称电影镜头", "subtitle": "主角名字 · 镜头感", "prompt_text": "第三人称贴身电影镜头视角（围绕主角行动与视野推演，保持战争迷雾）"},
                    ],
                },
            ],
            "notes_enabled": True,
            "notes_label": "补充期望剧情、出场 NPC 或特殊规则（可选）",
            "notes_placeholder": "例：希望开场有可靠搭档同行 / 侧重潜行与心理博弈 / 希望节奏更紧凑...",
            "notes_prompt_prefix": "**【补充开局要求】**\n",
            "prompt_template": (
                "{{world}}\n\n"
                "{{protagonist}}\n\n"
                "**【开局参数】**\n"
                "- **剧情节奏**：{{tone}}\n"
                "- **危机难度**：{{difficulty}}\n"
                "- **叙事视角**：{{pov}}{{notes_block}}\n\n"
                "请严格遵循以上设定，直接用极具画面感的第一幕拉开序幕，并在文末给出 4 个能真正改变局势的差异化行动选项。"
            ),
            "start_button_label": "开始极速跑团",
        }
    )


def build_fast_trpg_setup_deck_en() -> Dict[str, Any]:
    """Quick TRPG interactive new-chat setup deck (en-US)."""
    return normalize_setup_deck(
        {
            "version": 1,
            "enabled": True,
            "template_id": "fast_trpg_setup",
            "header": {
                "title": "Quick TRPG · Instant Setup",
                "subtitle": "Pick a world, protagonist edge, and pacing to launch Scene 1—or type any custom idea below",
                "badge": "Quick D20",
                "tags": ["Instant Start", "Dynamic Checks", "Free Sandbox"],
            },
            "sections": [
                {
                    "id": "world",
                    "title": "1. Choose World & Scenario",
                    "subtitle": "Pick a preset or build your own world",
                    "layout": "cards_3",
                    "default_option_id": "ashbell",
                    "options": [
                        {
                            "id": "ashbell",
                            "title": "Saintess in the Alley",
                            "badge": "Dark Fantasy",
                            "subtitle": "Rainy Steam · Escape",
                            "description": "Rain-lashed steam undercity at night; stumble upon a drenched silver-haired novice saintess hunted by Church inquisitors.",
                            "prompt_text": "**[Opening Scenario: Saintess in the Alley (Dark Fantasy)]**\n- **Opening Hook**: Rain-lashed steam undercity at night. Slowed by an old wound, I round a clocktower alley corner and stumble upon a drenched silver-haired novice saintess cornered by black-cloaked Church inquisitors.",
                        },
                        {
                            "id": "fogport",
                            "title": "Stalled Clocks of Fogport",
                            "badge": "Mystery",
                            "subtitle": "1926 Island · Anomaly",
                            "description": "November 1926, an isolated island fishing village swallowed by sea mist; every clock inside the watchmaker's manor stopped at 00:07.",
                            "prompt_text": "**[Opening Scenario: Stalled Clocks of Fogport (Mystery)]**\n- **Opening Hook**: November 1926, an isolated island fishing town sealed by sea mist. Carrying a brass kerosene lantern, I push open the watchmaker's iron gate—embers still glow in the hearth, yet every clock inside is frozen at 00:07.",
                        },
                        {
                            "id": "xianxia",
                            "title": "Demon Mole in Taixu Sect",
                            "badge": "Xianxia",
                            "subtitle": "Undercover · High Stakes",
                            "description": "Sneak into the forbidden ninth-floor archive to steal the Sect Sword Seal, only to find your aloof Grandmaster polishing her blade.",
                            "prompt_text": "**[Opening Scenario: Demon Mole in Taixu Sect (Xianxia)]**\n- **Opening Hook**: I am an undercover disciple planted inside the righteous Taixu Sword Pavilion. Tonight I slip into the forbidden ninth-floor archive for the Sect Sword Seal, only to meet my supposedly secluded Grandmaster polishing her blade alone under the moon.",
                        },
                        {
                            "id": "cyberpunk",
                            "title": "Neon Chrome Hunter",
                            "badge": "Cyberpunk",
                            "subtitle": "2089 Black Market · Heist",
                            "description": "Acid-rain abandoned ripperdoc clinic; your chip client is dead on the table as corporate gunship sirens echo outside.",
                            "prompt_text": "**[Opening Scenario: Neon Chrome Hunter (Cyberpunk)]**\n- **Opening Hook**: 2089 undercity black market. I arrive at an abandoned ripperdoc clinic to hand off an encrypted shard, only to find the client dead on the operating table while corporate aerial gunship sirens close in outside.",
                        },
                        {
                            "id": "urban_rules",
                            "title": "Midnight Last Train",
                            "badge": "Urban Horror",
                            "subtitle": "Locked Car · Strange Rules",
                            "description": "Board an unlisted midnight subway train; the doors lock into pitch-black tunnels as the PA announces three unbreakable rules.",
                            "prompt_text": "**[Opening Scenario: Midnight Last Train (Urban Horror)]**\n- **Opening Hook**: Working late, I accidentally board an unlisted midnight subway train. The doors lock into pitch-black tunnels as the intercom crackles to life with three passenger rules that must never be broken.",
                        },
                        {
                            "id": "custom_world",
                            "title": "Free Sandbox / Custom World",
                            "badge": "Custom",
                            "subtitle": "Any Setting or Fandom",
                            "description": "Define your own worldbuilding, fandom setting, and opening hook.",
                            "custom_fields": [
                                {
                                    "key": "world_setting",
                                    "label": "Worldview & Genre",
                                    "kind": "text",
                                    "default_value": "Original high-freedom fantasy & mystery sandbox",
                                    "placeholder": "e.g., Warhammer 40K hive city / Modern urban esper / Frontier tavern...",
                                },
                                {
                                    "key": "opening_hook",
                                    "label": "Desired Opening Hook",
                                    "kind": "textarea",
                                    "default_value": "Open directly in the middle of a sudden high-tension crisis",
                                    "placeholder": "Describe where Scene 1 starts, the conflict, or mysterious hook...",
                                },
                            ],
                            "prompt_text": "**[Worldview & Genre]**: {{world_setting}}\n- **Opening Hook**: {{opening_hook}}",
                        },
                    ],
                },
                {
                    "id": "protagonist",
                    "title": "2. Protagonist Role & Edge",
                    "subtitle": "Shapes your opening role and signature strengths",
                    "layout": "cards_4",
                    "default_option_id": "auto_fit",
                    "options": [
                        {
                            "id": "auto_fit",
                            "title": "Auto-Fit Scenario Role",
                            "subtitle": "Jump straight in",
                            "description": "Automatically tailor starting identity, gear, and footing to fit the chosen world.",
                            "prompt_text": "**[Protagonist Role]**: Scenario-tailored protagonist starting with setting-appropriate gear and situational footing.",
                        },
                        {
                            "id": "tactician",
                            "title": "Tactician / Investigator",
                            "subtitle": "Sharp Eye · Outsmart",
                            "description": "Excels at reading micro-expressions, stealth tailing, clue synthesis, and persuasion.",
                            "prompt_text": "**[Protagonist Role: Tactician / Investigator]**\n- **Specialty**: Keen deduction, reading tells, stealth reconnaissance, and social leverage; avoids brute-force brawls.",
                        },
                        {
                            "id": "vanguard",
                            "title": "Vanguard / Fighter",
                            "subtitle": "High Reflex · Direct Force",
                            "description": "Battle-hardened operative skilled in close-quarters combat, hardware, and forced breakthroughs.",
                            "prompt_text": "**[Protagonist Role: Vanguard / Fighter]**\n- **Specialty**: Fast reflexes, close-quarters combat, weapon mastery, and decisive breakthroughs under pressure; vulnerable to subtle traps or deceit.",
                        },
                        {
                            "id": "custom_hero",
                            "title": "Custom Protagonist",
                            "subtitle": "Custom Name · Traits",
                            "description": "Specify your callsign, specialty, quirk, or signature keepsake.",
                            "custom_fields": [
                                {
                                    "key": "hero_name",
                                    "label": "Name / Callsign",
                                    "kind": "text",
                                    "default_value": "Auto-generated to fit the setting",
                                    "placeholder": "e.g., Kael / Unit-09 / Apprentice Elena...",
                                },
                                {
                                    "key": "hero_traits",
                                    "label": "Traits & Signature Item",
                                    "kind": "text",
                                    "default_value": "Quick-witted, carrying a mysterious keepsake",
                                    "placeholder": "e.g., Ex-coroner hacker with an old thermal cyber-eye...",
                                },
                            ],
                            "prompt_text": "**[Protagonist Role]**: {{hero_name}} ({{hero_traits}})",
                        },
                    ],
                },
                {
                    "id": "tone",
                    "title": "Story Tone & Pacing",
                    "layout": "compact_grid",
                    "default_option_id": "suspense",
                    "options": [
                        {"id": "suspense", "title": "High-Stakes Tension", "subtitle": "Relentless · Sharp Conflict", "prompt_text": "High-Stakes Tension (fast pacing, immediate threats and pressure)"},
                        {"id": "immersive", "title": "Atmospheric Slow-Burn", "subtitle": "Rich Detail · Deep Hooks", "prompt_text": "Atmospheric Slow-Burn (rich sensory worldbuilding, NPC nuance, hidden mysteries)"},
                        {"id": "lighthearted", "title": "Lively Adventure", "subtitle": "Witty · Clever Twists", "prompt_text": "Lively Adventure (energetic pacing, lively banter, surprising reversals)"},
                    ],
                },
                {
                    "id": "difficulty",
                    "title": "Stakes & Difficulty",
                    "layout": "compact_grid",
                    "default_option_id": "standard",
                    "options": [
                        {"id": "casual", "title": "Story-Focused", "subtitle": "Forgiving Checks", "prompt_text": "Story-Focused (forgiving checks, emphasizes roleplay and discovery)"},
                        {"id": "standard", "title": "Balanced Stakes", "subtitle": "Real Consequences", "prompt_text": "Balanced Stakes (active foes, tactical give-and-take, meaningful costs on failure)"},
                        {"id": "hardcore", "title": "Hardcore Survival", "subtitle": "No Plot Armor", "prompt_text": "Hardcore Survival (zero plot armor, scarce supplies, severe defeat or injury risks)"},
                    ],
                },
                {
                    "id": "pov",
                    "title": "Narrative POV",
                    "layout": "compact_grid",
                    "default_option_id": "second",
                    "options": [
                        {"id": "second", "title": "Second Person (You)", "subtitle": "Classic Immersive TRPG", "prompt_text": "Second-person ('you') POV, strictly bounded by immediate sensory awareness"},
                        {"id": "first", "title": "First Person (I)", "subtitle": "Visceral Inner Monologue", "prompt_text": "First-person ('I') POV, intimate thoughts and immediate sensory tension without spoilers"},
                        {"id": "third", "title": "Third Person (Cinematic)", "subtitle": "Over-the-Shoulder Camera", "prompt_text": "Close third-person cinematic camera following the protagonist with strict fog-of-war"},
                    ],
                },
            ],
            "notes_enabled": True,
            "notes_label": "Extra Plot Wishes, NPCs, or House Rules (Optional)",
            "notes_placeholder": "e.g., Start with an uneasy partner / Focus on stealth & mind games / Keep the culprit hidden...",
            "notes_prompt_prefix": "**[Extra Opening Requests]**\n",
            "prompt_template": (
                "{{world}}\n\n"
                "{{protagonist}}\n\n"
                "**[Session Settings]**\n"
                "- **Tone & Pacing**: {{tone}}\n"
                "- **Stakes & Difficulty**: {{difficulty}}\n"
                "- **Narrative POV**: {{pov}}{{notes_block}}\n\n"
                "Follow the setup above strictly. Open Scene 1 immediately with vivid cinematic detail in English, and end with 4 distinct action choices that meaningfully shift the situation."
            ),
            "start_button_label": "Start Quick TRPG",
        }
    )


def get_setup_deck_templates(lang: str = "zh-CN") -> List[Dict[str, Any]]:
    """Return built-in transparent setup_deck templates for editors."""
    is_en = str(lang or "").lower().startswith("en")
    return [
        {
            "id": "fast_trpg_setup",
            "name": "Quick TRPG Instant Setup Deck" if is_en else "极速跑团 · 快速开局引导页",
            "description": "Guided scenario, protagonist role, tone, difficulty, and POV setup deck for rapid TRPG starts." if is_en else "包含题材剧本选卡、主角定位、节奏难度与叙事视角选择，点击即可秒开第一幕。",
            "setup_deck": build_fast_trpg_setup_deck_en() if is_en else build_fast_trpg_setup_deck(),
        },
        {
            "id": "swat2_setup",
            "name": "SWAT2 Full Dual-Faction Setup Deck" if is_en else "特警2 完整双阵营/守卫潜入交互开局页",
            "description": "Complete SWAT Defeat Simulator 2 mode, faction, operative/boss, custom fields, and difficulty setup." if is_en else "完整还原《特警败北模拟器2》对局模式、正反阵营、结月/洛云/鲁克/克洛伊选角、自定义表单、任务与难度尺度配置页。",
            "setup_deck": build_swat2_setup_deck_en() if is_en else build_swat2_setup_deck(),
        },
        {
            "id": "fantasy_setup",
            "name": "奇幻冒险开局构筑页",
            "description": "包含职业选卡（附属性条）、开场地点与难度选择，适合剑与魔法 / 仙侠类游戏卡。",
            "setup_deck": build_fantasy_setup_deck(),
        },
        {
            "id": "coc_setup",
            "name": "克苏鲁调查员档案页",
            "description": "适合悬疑推理与 CoC D100 剧本的调查员职业/案发地快速选角页。",
            "setup_deck": build_coc_setup_deck(),
        },
        {
            "id": "custom_blank",
            "name": "空白自定义交互开局页",
            "description": "保留基础结构，从零添加专属选项模块与组装模板。",
            "setup_deck": normalize_setup_deck({"enabled": True, "template_id": "custom"}),
        },
    ]


# ==================== Universal Setup Deck Prompt Renderer ====================

def matches_deck_when(when: Optional[Dict[str, Any]], selections: Dict[str, str]) -> bool:
    if not isinstance(when, dict) or not when:
        return True
    for key, expected in when.items():
        cur = str(selections.get(key) or "")
        if isinstance(expected, list):
            if cur not in [str(x) for x in expected]:
                return False
        else:
            if cur != str(expected):
                return False
    return True


def _interpolate_tokens(template: str, mapping: Dict[str, str], *, keep_unknown: bool = False) -> str:
    if not template:
        return ""
    if keep_unknown:
        return re.sub(
            r"\{\{\s*([a-zA-Z0-9_\u4e00-\u9fff]+)\s*\}\}",
            lambda m: mapping.get(m.group(1), m.group(0)),
            template,
        )
    return re.sub(r"\{\{\s*([a-zA-Z0-9_\u4e00-\u9fff]+)\s*\}\}", lambda m: mapping.get(m.group(1), ""), template)


def render_setup_deck_prompt(
    deck: Dict[str, Any],
    selections: Optional[Dict[str, str]] = None,
    custom_values: Optional[Dict[str, Dict[str, str]]] = None,
    notes: str = "",
) -> str:
    """Resolve conditional sections, custom fields, and final prompt template."""
    cfg = normalize_setup_deck(deck)
    sel: Dict[str, str] = dict(selections or {})
    cvals = custom_values or {}

    # Pass 1: resolve effective selected option per visible section
    resolved_opts: Dict[str, Dict[str, Any]] = {}
    for sec in cfg.get("sections") or []:
        if not matches_deck_when(sec.get("when"), sel):
            continue
        vis_opts = [o for o in (sec.get("options") or []) if matches_deck_when(o.get("when"), sel)]
        if not vis_opts:
            continue
        chosen_id = sel.get(sec["id"])
        chosen = next((o for o in vis_opts if o["id"] == chosen_id), None)
        if chosen is None:
            chosen = next((o for o in vis_opts if o["id"] == sec.get("default_option_id")), vis_opts[0])
        sel[sec["id"]] = chosen["id"]
        resolved_opts[sec["id"]] = chosen

    # Pass 2: collect titles & field values per section (keep cross-section tokens for Pass 3)
    empty_lbl = "Not set" if str(cfg.get("start_button_label") or "").isascii() else "未填写"
    tokens: Dict[str, str] = {}
    for sec_id, opt in resolved_opts.items():
        tokens[f"{sec_id}_id"] = str(opt.get("id") or "")
        tokens[f"{sec_id}_title"] = str(opt.get("title") or "")
        opt_fields = cvals.get(sec_id) if isinstance(cvals.get(sec_id), dict) else {}
        local_map: Dict[str, str] = {}
        for cf in opt.get("custom_fields") or []:
            fk = str(cf.get("key") or "")
            if fk:
                v = str(opt_fields.get(fk) if opt_fields.get(fk) is not None else cf.get("default_value") or "").strip()
                local_map[fk] = v or empty_lbl
                tokens[f"{sec_id}.{fk}"] = local_map[fk]
        raw_pt = str(opt.get("prompt_text") or opt.get("title") or "")
        tokens[sec_id] = _interpolate_tokens(raw_pt, local_map, keep_unknown=True)

    # Pass 3: cross-section interpolation inside option prompt_text (e.g., {{infil_style_title}})
    for sec_id in list(resolved_opts.keys()):
        tokens[sec_id] = _interpolate_tokens(tokens[sec_id], tokens, keep_unknown=False).strip()

    clean_notes = str(notes or "").strip()
    if cfg.get("notes_enabled", True) and clean_notes:
        tokens["notes"] = clean_notes
        tokens["notes_block"] = f"\n\n{cfg.get('notes_prompt_prefix', '')}{clean_notes}"
    else:
        tokens["notes"] = ""
        tokens["notes_block"] = ""

    tpl = str(cfg.get("prompt_template") or "").strip()
    if tpl:
        rendered = _interpolate_tokens(tpl, tokens, keep_unknown=False)
        return re.sub(r"\n{3,}", "\n\n", rendered).strip()

    parts = [tokens[sec["id"]] for sec in (cfg.get("sections") or []) if sec["id"] in tokens and tokens[sec["id"]]]
    if tokens["notes_block"]:
        parts.append(tokens["notes_block"].strip())
    return "\n\n".join(parts).strip()
