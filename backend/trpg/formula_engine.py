# -*- coding: utf-8 -*-
"""Universal customizable math-formula sandbox & transparent TRPG rule engine.

Eliminates hardcoded black-box rules by expressing resources, derived attributes,
action detection domains, conditional modifiers, probability/dice formulas,
and director directives as inspectable, JSON-serializable project configuration.
"""
from __future__ import annotations

import ast
import copy
import math
import operator
import re
import secrets
from typing import Any, Callable, Dict, List, Optional, Tuple


class FormulaError(ValueError):
    """Raised when a user-defined math expression is unsafe or invalid."""


def _safe_int(val: Any, default: int = 0) -> int:
    try:
        if isinstance(val, bool):
            return int(val)
        return int(float(val))
    except (TypeError, ValueError):
        return default


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        if isinstance(val, bool):
            return float(int(val))
        return float(val)
    except (TypeError, ValueError):
        return default


DEFAULT_RANK_SCORES: Dict[str, float] = {
    "S+": 96,
    "S": 90,
    "S-": 86,
    "A+": 84,
    "A": 78,
    "A-": 73,
    "B+": 68,
    "B": 62,
    "B-": 56,
    "C+": 50,
    "C": 44,
    "C-": 38,
    "D+": 33,
    "D": 28,
    "D-": 23,
    "E+": 20,
    "E": 16,
    "E-": 12,
}

# ==================== Safe AST Math Sandbox ====================

_MAX_EXPR_LEN = 1000
_MAX_AST_NODES = 160
_MAX_AST_DEPTH = 24

_BIN_OPS: Dict[type, Callable[[Any, Any], Any]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

_UNARY_OPS: Dict[type, Callable[[Any], Any]] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
    ast.Not: operator.not_,
}

_CMP_OPS: Dict[type, Callable[[Any, Any], bool]] = {
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.In: lambda a, b: a in b,
    ast.NotIn: lambda a, b: a not in b,
}

_ALLOWED_NODE_TYPES = (
    ast.Expression,
    ast.Constant,
    ast.Name,
    ast.Load,
    ast.BinOp,
    ast.UnaryOp,
    ast.BoolOp,
    ast.And,
    ast.Or,
    ast.Compare,
    ast.IfExp,
    ast.List,
    ast.Tuple,
    ast.Call,
    ast.Add,
    ast.Sub,
    ast.Mult,
    ast.Div,
    ast.FloorDiv,
    ast.Mod,
    ast.Pow,
    ast.UAdd,
    ast.USub,
    ast.Not,
    ast.Lt,
    ast.LtE,
    ast.Gt,
    ast.GtE,
    ast.Eq,
    ast.NotEq,
    ast.In,
    ast.NotIn,
)


def _clamp_fn(x: Any, lo: Any, hi: Any) -> float:
    fx = _safe_float(x, 0.0)
    flo = _safe_float(lo, 0.0)
    fhi = _safe_float(hi, 1.0)
    if flo > fhi:
        flo, fhi = fhi, flo
    return max(flo, min(fhi, fx))


def _sigmoid_fn(x: Any) -> float:
    v = max(-30.0, min(30.0, _safe_float(x, 0.0)))
    return 1.0 / (1.0 + math.exp(-v))


def _lerp_fn(a: Any, b: Any, t: Any) -> float:
    fa = _safe_float(a, 0.0)
    fb = _safe_float(b, 0.0)
    ft = _safe_float(t, 0.0)
    return fa + (fb - fa) * ft


def _split_keywords(keywords: Any) -> List[str]:
    if isinstance(keywords, (list, tuple, set)):
        return [str(k).strip() for k in keywords if str(k).strip()]
    if isinstance(keywords, str):
        return [k.strip() for k in re.split(r"[,，|;；]+", keywords) if k.strip()]
    return []


def _has_any_fn(text: Any, keywords: Any) -> bool:
    hay = str(text or "")
    if not hay:
        return False
    low_hay = hay.lower()
    for kw in _split_keywords(keywords):
        if kw in hay or kw.lower() in low_hay:
            return True
    return False


def _has_all_fn(text: Any, keywords: Any) -> bool:
    hay = str(text or "")
    kws = _split_keywords(keywords)
    if not hay or not kws:
        return False
    low_hay = hay.lower()
    return all((kw in hay or kw.lower() in low_hay) for kw in kws)


def _safe_pow(base: Any, exp: Any) -> float:
    fb = _safe_float(base, 0.0)
    fe = _safe_float(exp, 0.0)
    if abs(fe) > 100.0 or (abs(fb) > 1000.0 and abs(fe) > 12.0):
        raise FormulaError(f"幂运算指数超出安全范围: {fb} ** {fe}")
    res = fb ** fe
    if isinstance(res, complex) or math.isnan(res) or math.isinf(res):
        raise FormulaError("幂运算结果无效或溢出")
    return res


def _safe_exp(x: Any) -> float:
    return math.exp(max(-50.0, min(50.0, _safe_float(x, 0.0))))


def _safe_sqrt(x: Any) -> float:
    fx = _safe_float(x, 0.0)
    if fx < 0:
        raise FormulaError(f"sqrt 不能对负数求平方根: {fx}")
    return math.sqrt(fx)


def _safe_log(x: Any) -> float:
    fx = _safe_float(x, 0.0)
    if fx <= 0:
        raise FormulaError(f"log 参数必须大于 0: {fx}")
    return math.log(fx)


def _safe_log10(x: Any) -> float:
    fx = _safe_float(x, 0.0)
    if fx <= 0:
        raise FormulaError(f"log10 参数必须大于 0: {fx}")
    return math.log10(fx)


def _check_ast_safety(node: ast.AST, depth: int = 0) -> int:
    if depth > _MAX_AST_DEPTH:
        raise FormulaError(f"公式嵌套深度超过上限 ({_MAX_AST_DEPTH})")
    if not isinstance(node, _ALLOWED_NODE_TYPES):
        raise FormulaError(f"不允许的公式语法节点: {type(node).__name__}")
    if isinstance(node, ast.Constant):
        if not isinstance(node.value, (int, float, bool, str, type(None))):
            raise FormulaError("不允许的常量类型")
    elif isinstance(node, ast.Name):
        if node.id.startswith("_"):
            raise FormulaError(f"不允许访问下划线开头标识符: {node.id}")
    elif isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name):
            raise FormulaError("只允许直接调用白名单函数名")
        if node.keywords:
            raise FormulaError("公式函数调用暂不支持关键字参数")

    count = 1
    for child in ast.iter_child_nodes(node):
        count += _check_ast_safety(child, depth + 1)
        if count > _MAX_AST_NODES:
            raise FormulaError(f"公式复杂度超过上限 ({_MAX_AST_NODES} 节点)")
    return count


def _build_safe_funcs(
    rank_scores: Optional[Dict[str, float]] = None,
    state_stats: Optional[Dict[str, Dict[str, float]]] = None,
) -> Dict[str, Callable[..., Any]]:
    rk_map = {str(k).strip().upper(): _safe_float(v, 50.0) for k, v in (rank_scores or DEFAULT_RANK_SCORES).items()}
    stats_idx = state_stats or {}

    def rank_score(val: Any, default: float = 50.0) -> float:
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            return float(val)
        s = str(val or "").strip()
        if not s:
            return float(default)
        try:
            return float(s)
        except ValueError:
            pass
        return rk_map.get(s.upper(), float(default))

    def stat_fn(key: Any, default: float = 0.0) -> float:
        k = str(key or "").strip()
        info = stats_idx.get(k) or stats_idx.get(k.lower())
        if info is not None and "current" in info:
            return float(info["current"])
        return float(default)

    def stat_max_fn(key: Any, default: float = 100.0) -> float:
        k = str(key or "").strip()
        info = stats_idx.get(k) or stats_idx.get(k.lower())
        if info is not None and "max" in info:
            return float(info["max"])
        return float(default)

    def stat_ratio_fn(key: Any, default: float = 1.0) -> float:
        k = str(key or "").strip()
        info = stats_idx.get(k) or stats_idx.get(k.lower())
        if info is not None and "current" in info:
            mx = float(info.get("max", 0.0) or 0.0)
            if mx > 0:
                return float(info["current"]) / mx
            return float(default)
        return float(default)

    def _safe_round(x: Any, ndigits: Any = 0) -> float | int:
        nd = _safe_int(ndigits, 0)
        return round(_safe_float(x, 0.0), nd) if nd != 0 else round(_safe_float(x, 0.0))

    return {
        "min": min,
        "max": max,
        "abs": abs,
        "round": _safe_round,
        "floor": lambda x: math.floor(_safe_float(x, 0.0)),
        "ceil": lambda x: math.ceil(_safe_float(x, 0.0)),
        "sqrt": _safe_sqrt,
        "exp": _safe_exp,
        "log": _safe_log,
        "log10": _safe_log10,
        "pow": _safe_pow,
        "clamp": _clamp_fn,
        "sigmoid": _sigmoid_fn,
        "lerp": _lerp_fn,
        "int": lambda x: _safe_int(x, 0),
        "float": lambda x: _safe_float(x, 0.0),
        "bool": bool,
        "len": len,
        "rank_score": rank_score,
        "has_any": _has_any_fn,
        "has_all": _has_all_fn,
        "stat": stat_fn,
        "stat_max": stat_max_fn,
        "stat_ratio": stat_ratio_fn,
    }


def validate_formula(expr: Any, *, allow_empty: bool = False) -> Optional[str]:
    """Validate formula syntax and AST safety; return None if valid else error message."""
    raw = str(expr if expr is not None else "").strip()
    if not raw:
        return None if allow_empty else "公式不能为空"
    if len(raw) > _MAX_EXPR_LEN:
        return f"公式长度不能超过 {_MAX_EXPR_LEN} 字符"
    try:
        tree = ast.parse(raw, mode="eval")
        _check_ast_safety(tree)
    except FormulaError as exc:
        return str(exc)
    except SyntaxError as exc:
        return f"语法错误 (第{exc.offset or 1}列): {exc.msg}"

    # Verify any Call targets exist in the whitelist
    funcs = _build_safe_funcs()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id not in funcs:
                return f"未授权的函数名: {node.func.id}"
    return None


def _eval_ast(node: ast.AST, env: Dict[str, Any], funcs: Dict[str, Callable[..., Any]]) -> Any:
    if isinstance(node, ast.Expression):
        return _eval_ast(node.body, env, funcs)
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        if node.id == "True":
            return True
        if node.id == "False":
            return False
        if node.id == "None":
            return None
        if node.id in env:
            return env[node.id]
        raise FormulaError(f"未定义变量: {node.id}")
    if isinstance(node, ast.List):
        return [_eval_ast(e, env, funcs) for e in node.elts]
    if isinstance(node, ast.Tuple):
        return tuple(_eval_ast(e, env, funcs) for e in node.elts)
    if isinstance(node, ast.UnaryOp):
        val = _eval_ast(node.operand, env, funcs)
        return _UNARY_OPS[type(node.op)](val)
    if isinstance(node, ast.BoolOp):
        if isinstance(node.op, ast.And):
            res: Any = True
            for val_node in node.values:
                res = _eval_ast(val_node, env, funcs)
                if not res:
                    return res
            return res
        res = False
        for val_node in node.values:
            res = _eval_ast(val_node, env, funcs)
            if res:
                return res
        return res
    if isinstance(node, ast.Compare):
        left = _eval_ast(node.left, env, funcs)
        for op, comp in zip(node.ops, node.comparators):
            right = _eval_ast(comp, env, funcs)
            if isinstance(op, (ast.In, ast.NotIn)) and not isinstance(right, (str, list, tuple, set, dict)):
                right = _split_keywords(right)
            if not _CMP_OPS[type(op)](left, right):
                return False
            left = right
        return True
    if isinstance(node, ast.IfExp):
        cond = _eval_ast(node.test, env, funcs)
        return _eval_ast(node.body if cond else node.orelse, env, funcs)
    if isinstance(node, ast.BinOp):
        left = _eval_ast(node.left, env, funcs)
        right = _eval_ast(node.right, env, funcs)
        if isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)):
            if _safe_float(right, 0.0) == 0.0:
                raise FormulaError("除数不能为 0")
        if isinstance(node.op, ast.Pow):
            return _safe_pow(left, right)
        return _BIN_OPS[type(node.op)](left, right)
    if isinstance(node, ast.Call):
        fn_name = node.func.id  # type: ignore[attr-defined]
        fn = funcs.get(fn_name)
        if fn is None:
            raise FormulaError(f"未授权的函数名: {fn_name}")
        args = [_eval_ast(a, env, funcs) for a in node.args]
        return fn(*args)
    raise FormulaError(f"不支持的表达式节点: {type(node).__name__}")


def eval_math_formula(
    expr: Any,
    env: Optional[Dict[str, Any]] = None,
    *,
    rank_scores: Optional[Dict[str, float]] = None,
    state_stats: Optional[Dict[str, Dict[str, float]]] = None,
) -> Any:
    """Safely parse and evaluate a math/logic formula against `env`."""
    raw = str(expr if expr is not None else "").strip()
    err = validate_formula(raw, allow_empty=False)
    if err:
        raise FormulaError(err)
    tree = ast.parse(raw, mode="eval")
    funcs = _build_safe_funcs(rank_scores=rank_scores, state_stats=state_stats)
    merged_env = dict(env or {})
    merged_env.setdefault("pi", math.pi)
    merged_env.setdefault("e", math.e)
    return _eval_ast(tree, merged_env, funcs)


# ==================== Canonical Rule Engine Schema ====================

def empty_rule_engine() -> Dict[str, Any]:
    """Return an empty (disabled) standardized rule_engine definition."""
    return {
        "version": 1,
        "enabled": False,
        "stats_enabled": True,
        "judgment_enabled": True,
        "template_id": "custom",
        "dice_expression": "1d100",
        "rank_scores": dict(DEFAULT_RANK_SCORES),
        "stats": [],
        "difficulties": [
            {"name": "普通", "mod": 0.0, "crit_s_delta": 0.0, "crit_f_scale": 1.0, "min_prob": 0.05, "max_prob": 0.95},
        ],
        "default_difficulty": "普通",
        "character_defaults": [],
        "action_domains": [],
        "triggers": {
            "require_history": True,
            "setup_markers": [],
            "meta_hints": ["不要写", "别写", "换人称", "修改设定", "ooc"],
            "skip_stages": [],
            "passive_setup_hints": [],
            "active_override_hints": [],
            "settlement_stages": [],
            "settlement_admin_hints": [],
            "restricted_stages": [],
            "restricted_active_hints": [],
            "high_risk_keywords": [],
            "high_risk_delta": 8.0,
            "high_risk_cap": 70.0,
            "low_risk_keywords": [],
            "low_risk_delta": -5.0,
            "low_risk_floor": 35.0,
            "stage_choice_fallbacks": [],
        },
        "modifiers": [],
        "scene_mod_min": -35.0,
        "scene_mod_max": 30.0,
        "formulas": {
            "ability_score": "round(0.7 * primary_score + 0.3 * secondary_score, 1) if has_secondary else round(primary_score, 1)",
            "advantage": "0.50 * (roll - dice_mid) + 0.70 * (ability_score - 50.0) + scene_mod + diff_mod - (action_risk - 50.0)",
            "success_prob": "clamp(sigmoid(advantage / 15.0), diff_min_prob, diff_max_prob)",
            "crit_success_prob": "min(success_prob * 0.60, success_prob * clamp(0.06 + 0.34 * max(0.0, (success_prob - 0.50) / 0.46) + diff_crit_s_delta + (0.10 if roll >= dice_max * 0.95 else 0.0), 0.03, 0.55))",
            "crit_fail_prob": "min((1.0 - success_prob) * 0.60, (1.0 - success_prob) * clamp((0.06 + 0.34 * max(0.0, ((1.0 - success_prob) - 0.50) / 0.46)) * diff_crit_f_scale + (0.10 if roll <= max(1, dice_min + floor((dice_max - dice_min) * 0.05)) else 0.0), 0.02, 0.60))",
        },
        "directive": {
            "hidden": True,
            "silent_prose": True,
            "header": "【后台剧情裁定（严格锁定，仅作导演指令）】",
            "anti_meta_rule": "【沉浸铁律】本条仅为后台导演暗线指令，严禁在正文剧情、对白、心理描写、系统面板或行动推荐中出现“骰子、点数、检定、判定、成功率、系统裁定、大成功、大失败”等任何桌游或元叙事字眼，必须完全转化为合乎逻辑的动作细节、感官描写与战局变化来自然呈现上述结果。",
            "tier_labels": {
                "crit_success": "大成功",
                "success": "成功",
                "fail": "失败",
                "crit_fail": "大失败",
            },
            "tier_descriptions": {
                "crit_success": "压倒性成功（超常发挥，达成预期并创造额外战术优势或关键破绽）",
                "success": "顺利成功（行动达成目标，但敌人仍保持警觉或留下合理后续代价）",
                "fail": "受挫失败（行动落空、受阻或暴露，必须承担受伤、被逼退或陷入劣势的后果）",
                "crit_fail": "严重溃败（致命失手，行动彻底崩盘并导致重大伤势、缴械或陷入绝境危机）",
            },
        },
    }


def _norm_str_list(val: Any) -> List[str]:
    if isinstance(val, str):
        return [x.strip() for x in re.split(r"[,，\n]+", val) if x.strip()]
    if isinstance(val, list):
        return [str(x).strip() for x in val if str(x).strip()]
    return []


def normalize_rule_engine(raw: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Normalize a partial or user-edited rule_engine dict to canonical shape."""
    base = empty_rule_engine()
    if not isinstance(raw, dict):
        return base

    base["version"] = _safe_int(raw.get("version"), 1)
    base["enabled"] = bool(raw.get("enabled", False))
    base["stats_enabled"] = bool(raw.get("stats_enabled", True))
    base["judgment_enabled"] = bool(raw.get("judgment_enabled", True))
    base["template_id"] = str(raw.get("template_id") or "custom").strip() or "custom"
    base["dice_expression"] = str(raw.get("dice_expression") or "1d100").strip() or "1d100"

    if isinstance(raw.get("rank_scores"), dict) and raw["rank_scores"]:
        base["rank_scores"] = {
            str(k).strip().upper(): _safe_float(v, 50.0)
            for k, v in raw["rank_scores"].items()
            if str(k).strip()
        }

    norm_stats: List[Dict[str, Any]] = []
    if isinstance(raw.get("stats"), list):
        for idx, st in enumerate(raw["stats"]):
            if not isinstance(st, dict):
                continue
            key = str(st.get("key") or st.get("name") or f"stat_{idx+1}").strip()
            if not key:
                continue
            kind = str(st.get("kind") or "resource").strip().lower()
            if kind not in ("resource", "attribute", "derived"):
                kind = "resource"
            norm_stats.append(
                {
                    "key": key,
                    "label": str(st.get("label") or key).strip(),
                    "kind": kind,
                    "initial": "" if st.get("initial") is None else str(st.get("initial")),
                    "min": "" if st.get("min") is None else str(st.get("min")),
                    "max": "" if st.get("max") is None else str(st.get("max")),
                    "formula": "" if st.get("formula") is None else str(st.get("formula")),
                    "visible": bool(st.get("visible", True)),
                    "parse_patterns": _norm_str_list(st.get("parse_patterns")),
                }
            )
    base["stats"] = norm_stats

    if isinstance(raw.get("difficulties"), list) and raw["difficulties"]:
        norm_diffs: List[Dict[str, Any]] = []
        for d in raw["difficulties"]:
            if not isinstance(d, dict) or not str(d.get("name") or "").strip():
                continue
            norm_diffs.append(
                {
                    "name": str(d["name"]).strip(),
                    "mod": _safe_float(d.get("mod"), 0.0),
                    "crit_s_delta": _safe_float(d.get("crit_s_delta"), 0.0),
                    "crit_f_scale": _safe_float(d.get("crit_f_scale"), 1.0),
                    "min_prob": max(0.0, min(1.0, _safe_float(d.get("min_prob"), 0.04))),
                    "max_prob": max(0.0, min(1.0, _safe_float(d.get("max_prob"), 0.96))),
                }
            )
        if norm_diffs:
            base["difficulties"] = norm_diffs
    base["default_difficulty"] = str(raw.get("default_difficulty") or base["difficulties"][0]["name"]).strip()

    if isinstance(raw.get("character_defaults"), list):
        cdefs = []
        for cd in raw["character_defaults"]:
            if not isinstance(cd, dict):
                continue
            aliases = _norm_str_list(cd.get("aliases"))
            attrs = cd.get("attributes") if isinstance(cd.get("attributes"), dict) else {}
            if aliases and attrs:
                cdefs.append({"aliases": aliases, "attributes": dict(attrs)})
        base["character_defaults"] = cdefs

    if isinstance(raw.get("action_domains"), list):
        doms = []
        for dm in raw["action_domains"]:
            if not isinstance(dm, dict):
                continue
            attr = str(dm.get("attr") or "").strip()
            if not attr:
                continue
            doms.append(
                {
                    "attr": attr,
                    "aliases": _norm_str_list(dm.get("aliases")),
                    "keywords": _norm_str_list(dm.get("keywords")),
                    "base_risk": _safe_float(dm.get("base_risk"), 50.0),
                }
            )
        base["action_domains"] = doms

    if isinstance(raw.get("triggers"), dict):
        rt = raw["triggers"]
        bt = base["triggers"]
        bt["require_history"] = bool(rt.get("require_history", bt["require_history"]))
        for k in (
            "setup_markers",
            "meta_hints",
            "skip_stages",
            "passive_setup_hints",
            "active_override_hints",
            "settlement_stages",
            "settlement_admin_hints",
            "restricted_stages",
            "restricted_active_hints",
            "high_risk_keywords",
            "low_risk_keywords",
        ):
            if k in rt:
                bt[k] = _norm_str_list(rt.get(k))
        for k in ("high_risk_delta", "high_risk_cap", "low_risk_delta", "low_risk_floor"):
            if k in rt:
                bt[k] = _safe_float(rt.get(k), bt[k])
        if isinstance(rt.get("stage_choice_fallbacks"), list):
            fbs = []
            for fb in rt["stage_choice_fallbacks"]:
                if isinstance(fb, dict) and str(fb.get("primary_attr") or "").strip():
                    fbs.append(
                        {
                            "stage_keywords": _norm_str_list(fb.get("stage_keywords")),
                            "primary_attr": str(fb["primary_attr"]).strip(),
                            "secondary_attr": str(fb.get("secondary_attr") or "").strip(),
                            "action_keywords": _norm_str_list(fb.get("action_keywords")),
                        }
                    )
            bt["stage_choice_fallbacks"] = fbs

    if isinstance(raw.get("modifiers"), list):
        mods = []
        for idx, m in enumerate(raw["modifiers"]):
            if not isinstance(m, dict):
                continue
            name = str(m.get("name") or f"修正#{idx+1}").strip()
            mods.append(
                {
                    "id": str(m.get("id") or f"mod_{idx+1}"),
                    "name": name,
                    "enabled": bool(m.get("enabled", True)),
                    "exclusive_group": str(m.get("exclusive_group") or "").strip(),
                    "condition": str(m.get("condition") if m.get("condition") is not None else "True").strip() or "True",
                    "delta": str(m.get("delta") if m.get("delta") is not None else "0").strip() or "0",
                }
            )
        base["modifiers"] = mods

    base["scene_mod_min"] = _safe_float(raw.get("scene_mod_min"), -35.0)
    base["scene_mod_max"] = _safe_float(raw.get("scene_mod_max"), 30.0)
    if base["scene_mod_min"] > base["scene_mod_max"]:
        base["scene_mod_min"], base["scene_mod_max"] = base["scene_mod_max"], base["scene_mod_min"]

    if isinstance(raw.get("formulas"), dict):
        rf = raw["formulas"]
        for k in ("ability_score", "advantage", "success_prob", "crit_success_prob", "crit_fail_prob"):
            if k in rf and rf[k] is not None and str(rf[k]).strip():
                base["formulas"][k] = str(rf[k]).strip()

    if isinstance(raw.get("directive"), dict):
        rd = raw["directive"]
        bd = base["directive"]
        bd["hidden"] = bool(rd.get("hidden", bd["hidden"]))
        bd["silent_prose"] = bool(rd.get("silent_prose", bd["silent_prose"]))
        if rd.get("header") is not None:
            bd["header"] = str(rd["header"])
        if rd.get("anti_meta_rule") is not None:
            bd["anti_meta_rule"] = str(rd["anti_meta_rule"])
        if isinstance(rd.get("tier_labels"), dict):
            bd["tier_labels"].update({str(k): str(v) for k, v in rd["tier_labels"].items()})
        if isinstance(rd.get("tier_descriptions"), dict):
            bd["tier_descriptions"].update({str(k): str(v) for k, v in rd["tier_descriptions"].items()})

    return base


# ==================== Standard Templates (SWAT2 & General TRPG) ====================

def build_swat2_rule_engine() -> Dict[str, Any]:
    """Standardized, fully editable rule_engine matching 《特警败北模拟器2》."""
    return normalize_rule_engine(
        {
            "version": 1,
            "enabled": True,
            "stats_enabled": True,
            "judgment_enabled": True,
            "template_id": "swat2_standard",
            "dice_expression": "1d100",
            "rank_scores": dict(DEFAULT_RANK_SCORES),
            "stats": [
                {
                    "key": "hp",
                    "label": "健康值",
                    "kind": "resource",
                    "initial": "100",
                    "min": "0",
                    "max": "100",
                    "formula": "",
                    "visible": True,
                    "parse_patterns": [r"HP[：:\*\s]*(\d+)\s*/\s*(\d+)"],
                },
                {
                    "key": "corruption",
                    "label": "恶堕/屈服度",
                    "kind": "resource",
                    "initial": "0",
                    "min": "0",
                    "max": "100",
                    "formula": "",
                    "visible": True,
                    "parse_patterns": [r"(?:恶堕/屈服度|恶堕值?)[：:\*\s]*(\d+)\s*/\s*(\d+)"],
                },
                {
                    "key": "sanity",
                    "label": "理智/抗性",
                    "kind": "resource",
                    "initial": "100",
                    "min": "0",
                    "max": "100",
                    "formula": "",
                    "visible": True,
                    "parse_patterns": [r"(?:理智/抗性|理智值?)[：:\*\s]*(\d+)\s*/\s*(\d+)"],
                },
                {"key": "力量", "label": "力量", "kind": "attribute", "initial": "", "min": "", "max": "", "formula": "", "visible": True},
                {"key": "敏捷", "label": "敏捷", "kind": "attribute", "initial": "", "min": "", "max": "", "formula": "", "visible": True},
                {"key": "智力", "label": "智力", "kind": "attribute", "initial": "", "min": "", "max": "", "formula": "", "visible": True},
                {"key": "意志", "label": "意志", "kind": "attribute", "initial": "", "min": "", "max": "", "formula": "", "visible": True},
            ],
            "difficulties": [
                {"name": "简单", "mod": 14.0, "crit_s_delta": 0.05, "crit_f_scale": 0.55, "min_prob": 0.08, "max_prob": 0.97},
                {"name": "普通", "mod": 0.0, "crit_s_delta": 0.0, "crit_f_scale": 1.0, "min_prob": 0.04, "max_prob": 0.96},
                {"name": "困难", "mod": -12.0, "crit_s_delta": -0.04, "crit_f_scale": 1.25, "min_prob": 0.03, "max_prob": 0.93},
                {"name": "地狱", "mod": -22.0, "crit_s_delta": -0.08, "crit_f_scale": 1.50, "min_prob": 0.02, "max_prob": 0.90},
            ],
            "default_difficulty": "普通",
            "character_defaults": [
                {"aliases": ["結月", "结月"], "attributes": {"力量": "C", "敏捷": "A", "智力": "A", "意志": "C"}},
                {"aliases": ["洛云"], "attributes": {"力量": "B", "敏捷": "B", "智力": "A", "意志": "B"}},
                {"aliases": ["鲁克"], "attributes": {"力量": "S", "敏捷": "C", "智力": "B", "意志": "S"}},
                {"aliases": ["克洛伊"], "attributes": {"力量": "B", "敏捷": "S", "智力": "S", "意志": "C"}},
            ],
            "action_domains": [
                {
                    "attr": "力量",
                    "aliases": ["STR"],
                    "base_risk": 52,
                    "keywords": [
                        "格斗", "肉搏", "搏斗", "挥拳", "踢", "砸", "撞", "破门", "强攻", "硬闯",
                        "挣脱", "挣扎", "松绑", "撕扯", "压制", "制服", "按倒", "锁喉", "近战",
                        "夺枪", "夺取", "反杀", "蛮力", "扛", "抱摔", "格挡",
                        "反击", "裸绞", "勒死", "勒紧", "勒着", "绞死", "施压", "冲锋", "搏杀",
                        "拼死", "活捉", "抓捕", "围捕", "拦截", "撞破", "拽", "拖",
                    ],
                },
                {
                    "attr": "敏捷",
                    "aliases": ["AGI"],
                    "base_risk": 50,
                    "keywords": [
                        "潜行", "潜入", "潜伏", "匿踪", "绕后", "偷袭", "暗杀", "狙击", "瞄准",
                        "射击", "开枪", "点射", "扫射", "爆头", "闪避", "躲避", "翻滚", "翻越",
                        "攀爬", "翻窗", "逃跑", "逃脱", "突围", "撤离", "偷溜", "甩开", "缴械",
                        "撬锁", "开锁", "躲藏", "隐蔽", "摸过去", "飞扑",
                        "拔枪", "开火", "掏出", "追击", "追捕", "撤退", "后撤", "掩护", "突袭",
                        "封锁", "锁门", "拉响", "警报", "救人", "救援",
                    ],
                },
                {
                    "attr": "智力",
                    "aliases": ["INT"],
                    "base_risk": 48,
                    "keywords": [
                        "侦察", "调查", "搜索", "搜刮", "排查", "观察", "监听", "黑客", "骇入",
                        "破解", "干扰", "拆弹", "布雷", "设伏", "陷阱", "伪装", "混入", "欺骗",
                        "撒谎", "套话", "谈判", "说服", "拖延", "识破", "分析", "追踪", "窃取",
                        "偷取", "寻找", "隐藏", "包抄", "战术", "布局", "诱饵", "策反",
                        "布防", "巡逻", "站岗", "警戒", "听声", "辨位", "搜查", "盘查", "检查",
                        "审问", "医疗", "包扎", "止血", "处理伤情", "打药", "呼叫支援", "呼救", "监控",
                    ],
                },
                {
                    "attr": "意志",
                    "aliases": ["WIL"],
                    "base_risk": 52,
                    "keywords": [
                        "忍耐", "硬扛", "咬牙", "死守", "抗拒", "反抗", "抵抗", "保持理智",
                        "冷静", "忍痛", "撑住", "威慑", "审讯", "拷问", "逼供", "洗脑", "调教",
                        "折磨", "征服", "支配", "挑衅", "激怒", "求饶", "勾引", "诱惑", "周旋",
                        "屈服", "坚持", "逼问", "招供", "死扛", "硬撑", "顶住", "稳住", "坚守",
                    ],
                },
            ],
            "triggers": {
                "require_history": True,
                "setup_markers": ["开场白：", "【⚙️ 核心运行规则】", "【玩家视角：", "【玩家扮演反派："],
                "meta_hints": [
                    "不要写", "别写", "换人称", "改人称", "修改设定", "字数", "文风",
                    "快进到结束", "重开", "重新开始", "查看状态", "ooc", "系统提示",
                ],
                "skip_stages": ["准备阶段", "装备阶段"],
                "passive_setup_hints": ["任务", "装备", "set", "第一套", "第二套", "第三套", "换装", "穿戴", "回基地", "结算", "继续", "跳过", "接取"],
                "active_override_hints": ["开枪", "强攻", "破门", "偷袭", "暗杀", "反杀", "挣脱", "逃跑", "搏斗", "肉搏", "拔枪", "反击", "裸绞", "勒死"],
                "settlement_stages": ["结算阶段"],
                "settlement_admin_hints": ["回基地", "结算", "继续", "快进", "跳过", "离开"],
                "restricted_stages": ["处刑阶段"],
                "restricted_active_hints": ["挣脱", "反抗", "反杀", "逃脱", "偷袭", "忍耐", "保持理智", "求饶", "诱惑", "谈判", "挑衅"],
                "high_risk_keywords": ["反杀", "硬闯", "强攻", "暗杀", "爆头", "拆弹", "夺枪", "越狱", "突围", "审讯", "挣脱"],
                "high_risk_delta": 8.0,
                "high_risk_cap": 66.0,
                "low_risk_keywords": ["观察", "侦察", "搜索", "排查", "隐蔽", "躲藏", "监听", "拖延", "配合"],
                "low_risk_delta": -5.0,
                "low_risk_floor": 44.0,
                "stage_choice_fallbacks": [
                    {"stage_keywords": ["潜行", "潜入"], "primary_attr": "敏捷", "secondary_attr": ""},
                    {"stage_keywords": ["交战", "战斗"], "primary_attr": "力量", "secondary_attr": "敏捷"},
                    {"stage_keywords": ["被捕"], "primary_attr": "意志", "secondary_attr": ""},
                    {"stage_keywords": [], "primary_attr": "智力", "secondary_attr": "", "action_keywords": ["观察", "侦查", "自由", "线索"]},
                    {"stage_keywords": [], "primary_attr": "敏捷", "secondary_attr": ""},
                ],
            },
            "modifiers": [
                {
                    "id": "swat2_fit_sniper",
                    "name": "狙击专精与武器契合",
                    "enabled": True,
                    "exclusive_group": "specialty_fit",
                    "condition": "has_any(action_text, ['狙击', '瞄准', '爆头', '点射', '射击', '开枪']) and has_any(equip_and_specialty, ['狙击', 'AWM', '精确'])",
                    "delta": "14",
                },
                {
                    "id": "swat2_fit_stealth",
                    "name": "潜行侦察专精契合",
                    "enabled": True,
                    "exclusive_group": "specialty_fit",
                    "condition": "has_any(action_text, ['潜行', '潜入', '匿踪', '侦察', '绕后', '偷袭', '隐蔽', '躲藏']) and has_any(equip_and_specialty, ['侦察', '潜行', '消音', '夜视'])",
                    "delta": "10",
                },
                {
                    "id": "swat2_fit_assault",
                    "name": "突击火力与护具契合",
                    "enabled": True,
                    "exclusive_group": "specialty_fit",
                    "condition": "has_any(action_text, ['强攻', '突破', '交战', '开枪', '射击', '压制', '扫射']) and has_any(equip_and_specialty, ['突击步枪', 'HK416', '全套战术', '突破', '防弹衣'])",
                    "delta": "10",
                },
                {
                    "id": "swat2_fit_tactics",
                    "name": "战术指挥专精契合",
                    "enabled": True,
                    "exclusive_group": "specialty_fit",
                    "condition": "has_any(action_text, ['设伏', '陷阱', '布雷', '战术', '包抄']) and has_any(role_specialty, ['陷阱', '反制', '战术', '指挥官'])",
                    "delta": "12",
                },
                {
                    "id": "swat2_fit_dom",
                    "name": "反派支配优势",
                    "enabled": True,
                    "exclusive_group": "specialty_fit",
                    "condition": "faction == 'villain' and has_any(action_text, ['审讯', '拷问', '威慑', '支配', '调教', '围捕', '压制']) and has_any(role_specialty, ['支配', '征服', '压迫'])",
                    "delta": "12",
                },
                {
                    "id": "swat2_tactical_gear",
                    "name": "战术器材辅助",
                    "enabled": True,
                    "exclusive_group": "",
                    "condition": "has_any(action_text, ['闪光弹', '手雷', '烟雾弹', '夜视仪', '匕首', '撬锁', '兴奋剂']) and has_any(equipment_text + ' ' + action_text, ['闪光弹', '手雷', '烟雾弹', '夜视仪', '匕首', '撬锁', '兴奋剂'])",
                    "delta": "8",
                },
                {
                    "id": "swat2_home_guard",
                    "name": "守卫主场布防优势",
                    "enabled": True,
                    "exclusive_group": "home_turf",
                    "condition": "play_mode != 'classic' and faction == 'swat' and not is_restrained_basic and has_any(action_text, ['布防', '封锁', '锁门', '警报', '巡逻', '识破', '围捕', '活捉', '拦截'])",
                    "delta": "10",
                },
                {
                    "id": "swat2_infil_raid",
                    "name": "潜入突袭优势",
                    "enabled": True,
                    "exclusive_group": "home_turf",
                    "condition": "play_mode != 'classic' and faction == 'villain' and has_any(action_text, ['潜入', '渗透', '伪装', '偷袭', '暗杀', '设伏', '突围'])",
                    "delta": "10",
                },
                {
                    "id": "swat2_classic_villain",
                    "name": "据点主场布防优势",
                    "enabled": True,
                    "exclusive_group": "home_turf",
                    "condition": "play_mode == 'classic' and faction == 'villain' and not is_restrained_basic and has_any(action_text, ['布防', '封锁', '锁门', '警报', '巡逻', '识破', '围捕', '活捉', '拦截'])",
                    "delta": "10",
                },
                {
                    "id": "swat2_classic_swat",
                    "name": "特警潜入突袭优势",
                    "enabled": True,
                    "exclusive_group": "home_turf",
                    "condition": "play_mode == 'classic' and faction == 'swat' and not is_restrained_basic and has_any(action_text, ['潜入', '渗透', '伪装', '偷袭', '暗杀', '设伏', '突围'])",
                    "delta": "10",
                },
                {
                    "id": "swat2_brawl_mismatch",
                    "name": "近身硬拼短板",
                    "enabled": True,
                    "exclusive_group": "",
                    "condition": "has_any(action_text, ['肉搏', '搏斗', '挥拳', '锁喉', '硬闯']) and (has_any(role_specialty, ['狙击']) or rank_score(力量, 62) <= 44)",
                    "delta": "-10",
                },
                {
                    "id": "swat2_hp_full",
                    "name": "体能充沛",
                    "enabled": True,
                    "exclusive_group": "hp_band",
                    "condition": "hp >= 85",
                    "delta": "3",
                },
                {
                    "id": "swat2_hp_light",
                    "name": "轻伤影响",
                    "enabled": True,
                    "exclusive_group": "hp_band",
                    "condition": "50 <= hp <= 74",
                    "delta": "-6",
                },
                {
                    "id": "swat2_hp_heavy",
                    "name": "重伤衰弱",
                    "enabled": True,
                    "exclusive_group": "hp_band",
                    "condition": "25 <= hp <= 49",
                    "delta": "-16",
                },
                {
                    "id": "swat2_hp_dying",
                    "name": "濒死重创",
                    "enabled": True,
                    "exclusive_group": "hp_band",
                    "condition": "hp <= 24",
                    "delta": "-28",
                },
                {
                    "id": "swat2_restraint",
                    "name": "受制/拘束压制",
                    "enabled": True,
                    "exclusive_group": "restraint_band",
                    "condition": "faction == 'swat' and is_restrained",
                    "delta": "(-14 if primary_attr in ['力量', '敏捷'] else -7) + (-6 if (primary_attr in ['力量', '敏捷'] and has_any(restraint_text, ['手铐', '捆绑', '束缚', '缴械'])) else 0)",
                },
                {
                    "id": "swat2_captor_home",
                    "name": "掌控俘虏主场",
                    "enabled": True,
                    "exclusive_group": "restraint_band",
                    "condition": "faction == 'villain' and has_any(stage, ['被捕', '处刑'])",
                    "delta": "10",
                },
                {
                    "id": "swat2_corr_high",
                    "name": "高度恶堕动摇",
                    "enabled": True,
                    "exclusive_group": "corruption_band",
                    "condition": "faction == 'swat' and corruption >= 80",
                    "delta": "-16 if primary_attr == '意志' else -8",
                },
                {
                    "id": "swat2_corr_mid",
                    "name": "恶堕侵蚀意志",
                    "enabled": True,
                    "exclusive_group": "corruption_band",
                    "condition": "faction == 'swat' and corruption >= 60 and corruption < 80 and primary_attr == '意志'",
                    "delta": "-10",
                },
                {
                    "id": "swat2_san_low",
                    "name": "理智濒危",
                    "enabled": True,
                    "exclusive_group": "",
                    "condition": "faction == 'swat' and sanity <= 30 and primary_attr in ['意志', '智力']",
                    "delta": "-10",
                },
            ],
            "scene_mod_min": -35.0,
            "scene_mod_max": 30.0,
            "formulas": {
                "ability_score": "round(0.7 * primary_score + 0.3 * secondary_score, 1) if has_secondary else round(primary_score, 1)",
                "advantage": "0.50 * (roll - 50.5) + 0.70 * (ability_score - 50.0) + scene_mod + diff_mod - (action_risk - 50.0)",
                "success_prob": "clamp(sigmoid(advantage / 15.0), diff_min_prob, diff_max_prob)",
                "crit_success_prob": "min(success_prob * 0.60, success_prob * clamp(0.06 + 0.34 * max(0.0, (success_prob - 0.50) / 0.46) + diff_crit_s_delta + (0.10 if roll >= 95 else 0.0), 0.03, 0.55))",
                "crit_fail_prob": "min((1.0 - success_prob) * 0.60, (1.0 - success_prob) * clamp((0.06 + 0.34 * max(0.0, ((1.0 - success_prob) - 0.50) / 0.46)) * diff_crit_f_scale + (0.10 if roll <= 5 else 0.0), 0.02, 0.60))",
            },
            "directive": {
                "hidden": True,
                "silent_prose": True,
                "header": "【后台剧情裁定（严格锁定，仅作导演指令）】",
                "anti_meta_rule": "【沉浸铁律】本条仅为后台导演暗线指令，严禁在正文剧情、对白、心理描写、系统面板或行动推荐中出现“骰子、点数、检定、判定、成功率、系统裁定、大成功、大失败”等任何桌游或元叙事字眼，必须完全转化为合乎逻辑的动作细节、感官描写与战局变化来自然呈现上述结果。",
                "tier_labels": {
                    "crit_success": "大成功",
                    "success": "成功",
                    "fail": "失败",
                    "crit_fail": "大失败",
                },
                "tier_descriptions": {
                    "crit_success": "压倒性成功（超常发挥，达成预期并创造额外战术优势或关键破绽）",
                    "success": "顺利成功（行动达成目标，但敌人仍保持警觉或留下合理后续代价）",
                    "fail": "受挫失败（行动落空、受阻或暴露，必须承担受伤、被逼退或陷入劣势的后果）",
                    "crit_fail": "严重溃败（致命失手，行动彻底崩盘并导致重大伤势、缴械或陷入绝境危机）",
                },
            },
        }
    )


def build_swat2_rule_engine_en() -> Dict[str, Any]:
    """English edition of the customizable SWAT2 1d100 probability rule_engine."""
    return normalize_rule_engine(
        {
            "version": 1,
            "enabled": True,
            "stats_enabled": True,
            "judgment_enabled": True,
            "template_id": "swat2_standard",
            "dice_expression": "1d100",
            "rank_scores": dict(DEFAULT_RANK_SCORES),
            "stats": [
                {
                    "key": "hp",
                    "label": "Health",
                    "kind": "resource",
                    "initial": "100",
                    "min": "0",
                    "max": "100",
                    "formula": "",
                    "visible": True,
                    "parse_patterns": [r"HP[：:\*\s]*(\d+)\s*/\s*(\d+)"],
                },
                {
                    "key": "corruption",
                    "label": "Corruption / Submission",
                    "kind": "resource",
                    "initial": "0",
                    "min": "0",
                    "max": "100",
                    "formula": "",
                    "visible": True,
                    "parse_patterns": [r"(?:Corruption(?:\s*/\s*Submission)?|Submission|恶堕/屈服度|恶堕值?)[：:\*\s]*(\d+)\s*/\s*(\d+)"],
                },
                {
                    "key": "sanity",
                    "label": "Sanity / Resistance",
                    "kind": "resource",
                    "initial": "100",
                    "min": "0",
                    "max": "100",
                    "formula": "",
                    "visible": True,
                    "parse_patterns": [r"(?:Sanity(?:\s*/\s*Resistance)?|Resistance|理智/抗性|理智值?)[：:\*\s]*(\d+)\s*/\s*(\d+)"],
                },
                {"key": "STR", "label": "STR", "kind": "attribute", "initial": "", "min": "", "max": "", "formula": "", "visible": True},
                {"key": "AGI", "label": "AGI", "kind": "attribute", "initial": "", "min": "", "max": "", "formula": "", "visible": True},
                {"key": "INT", "label": "INT", "kind": "attribute", "initial": "", "min": "", "max": "", "formula": "", "visible": True},
                {"key": "WIL", "label": "WIL", "kind": "attribute", "initial": "", "min": "", "max": "", "formula": "", "visible": True},
            ],
            "difficulties": [
                {"name": "Easy", "mod": 14.0, "crit_s_delta": 0.05, "crit_f_scale": 0.55, "min_prob": 0.08, "max_prob": 0.97},
                {"name": "Normal", "mod": 0.0, "crit_s_delta": 0.0, "crit_f_scale": 1.0, "min_prob": 0.04, "max_prob": 0.96},
                {"name": "Hard", "mod": -12.0, "crit_s_delta": -0.04, "crit_f_scale": 1.25, "min_prob": 0.03, "max_prob": 0.93},
                {"name": "Hell", "mod": -22.0, "crit_s_delta": -0.08, "crit_f_scale": 1.50, "min_prob": 0.02, "max_prob": 0.90},
            ],
            "default_difficulty": "Normal",
            "character_defaults": [
                {"aliases": ["Yuzuki", "結月", "结月"], "attributes": {"STR": "C", "AGI": "A", "INT": "A", "WIL": "C"}},
                {"aliases": ["Luoyun", "洛云"], "attributes": {"STR": "B", "AGI": "B", "INT": "A", "WIL": "B"}},
                {"aliases": ["Rook", "鲁克"], "attributes": {"STR": "S", "AGI": "C", "INT": "B", "WIL": "S"}},
                {"aliases": ["Chloe", "克洛伊"], "attributes": {"STR": "B", "AGI": "S", "INT": "S", "WIL": "C"}},
            ],
            "action_domains": [
                {
                    "attr": "STR",
                    "aliases": ["力量"],
                    "base_risk": 52,
                    "keywords": [
                        "fight", "brawl", "melee", "punch", "kick", "smash", "ram", "breach", "assault", "charge",
                        "struggle", "break free", "tear", "pin", "subdue", "restrain", "choke", "chokehold",
                        "disarm", "wrestle", "grapple", "block", "counter", "rush", "capture", "intercept", "drag",
                    ],
                },
                {
                    "attr": "AGI",
                    "aliases": ["敏捷"],
                    "base_risk": 50,
                    "keywords": [
                        "stealth", "sneak", "infiltrate", "flank", "ambush", "assassinate", "snipe", "aim",
                        "shoot", "fire", "headshot", "dodge", "evade", "roll", "vault", "climb", "escape",
                        "flee", "break out", "retreat", "slip away", "picklock", "lockpick", "hide", "duck",
                        "draw", "pursuit", "chase", "cover", "raid", "lockdown", "alarm", "rescue",
                    ],
                },
                {
                    "attr": "INT",
                    "aliases": ["智力"],
                    "base_risk": 48,
                    "keywords": [
                        "recon", "scout", "investigate", "search", "loot", "sweep", "observe", "listen", "hack",
                        "decrypt", "jam", "defuse", "plant", "trap", "disguise", "blend in", "deceive",
                        "bluff", "interrogate", "negotiate", "persuade", "stall", "spot", "analyze", "track",
                        "steal", "tactical", "patrol", "guard", "check", "inspect", "treat", "bandage",
                        "radio", "backup", "monitor", "camera",
                    ],
                },
                {
                    "attr": "WIL",
                    "aliases": ["意志"],
                    "base_risk": 52,
                    "keywords": [
                        "endure", "resist", "hold on", "sanity", "calm", "bear", "defy", "intimidate",
                        "torture", "break", "dominate", "provoke", "taunt", "beg", "plead", "seduce",
                        "stall", "submit", "withstand", "grit", "persevere",
                    ],
                },
            ],
            "triggers": {
                "require_history": True,
                "setup_markers": ["Opening:", "[CORE SYSTEM RULES]", "[Player POV:", "[Player Villain:"],
                "meta_hints": [
                    "don't write", "do not write", "switch pov", "change pov", "rewrite rules",
                    "word count", "fast-forward", "restart", "check status", "ooc", "system prompt",
                ],
                "skip_stages": ["Preparation Phase", "Equipment Phase", "Preparation", "Equipment"],
                "passive_setup_hints": ["mission", "gear", "kit", "set", "loadout", "equip", "base", "settlement", "continue", "skip", "accept"],
                "active_override_hints": ["shoot", "fire", "breach", "raid", "ambush", "assassinate", "counter", "break free", "escape", "brawl", "choke"],
                "settlement_stages": ["Settlement Phase", "Settlement"],
                "settlement_admin_hints": ["base", "settlement", "continue", "fast-forward", "skip", "leave"],
                "restricted_stages": ["Execution Phase", "Execution"],
                "restricted_active_hints": ["break free", "resist", "counter", "escape", "ambush", "endure", "sanity", "beg", "seduce", "negotiate", "provoke"],
                "high_risk_keywords": ["counter", "storm", "raid", "assassinate", "headshot", "defuse", "disarm", "jailbreak", "breakout", "interrogate", "break free"],
                "high_risk_delta": 8.0,
                "high_risk_cap": 66.0,
                "low_risk_keywords": ["observe", "recon", "search", "sweep", "hide", "duck", "listen", "stall", "comply"],
                "low_risk_delta": -5.0,
                "low_risk_floor": 44.0,
                "stage_choice_fallbacks": [
                    {"stage_keywords": ["stealth", "infiltrat"], "primary_attr": "AGI", "secondary_attr": ""},
                    {"stage_keywords": ["combat", "engage"], "primary_attr": "STR", "secondary_attr": "AGI"},
                    {"stage_keywords": ["captured"], "primary_attr": "WIL", "secondary_attr": ""},
                    {"stage_keywords": [], "primary_attr": "INT", "secondary_attr": "", "action_keywords": ["observe", "recon", "clue", "free"]},
                    {"stage_keywords": [], "primary_attr": "AGI", "secondary_attr": ""},
                ],
            },
            "modifiers": [
                {
                    "id": "swat2_fit_sniper",
                    "name": "Sniper Specialty & Rifle Synergy",
                    "enabled": True,
                    "exclusive_group": "specialty_fit",
                    "condition": "has_any(action_text, ['snipe', 'aim', 'headshot', 'shoot', 'fire']) and has_any(equip_and_specialty, ['Sniper', 'AWM', 'Precision'])",
                    "delta": "14",
                },
                {
                    "id": "swat2_fit_stealth",
                    "name": "Stealth & Recon Synergy",
                    "enabled": True,
                    "exclusive_group": "specialty_fit",
                    "condition": "has_any(action_text, ['stealth', 'sneak', 'infiltrate', 'recon', 'flank', 'ambush', 'hide']) and has_any(equip_and_specialty, ['Recon', 'Stealth', 'Suppressed', 'Night Vision'])",
                    "delta": "10",
                },
                {
                    "id": "swat2_fit_assault",
                    "name": "Assault Firepower & Armor Synergy",
                    "enabled": True,
                    "exclusive_group": "specialty_fit",
                    "condition": "has_any(action_text, ['breach', 'raid', 'assault', 'fire', 'shoot', 'suppress']) and has_any(equip_and_specialty, ['Assault Rifle', 'HK416', 'Full Tactical', 'Breach', 'Armor'])",
                    "delta": "10",
                },
                {
                    "id": "swat2_fit_tactics",
                    "name": "Tactical Command & Trap Synergy",
                    "enabled": True,
                    "exclusive_group": "specialty_fit",
                    "condition": "has_any(action_text, ['ambush', 'trap', 'mine', 'tactical', 'flank']) and has_any(role_specialty, ['trap', 'counter', 'tactical', 'Commander'])",
                    "delta": "12",
                },
                {
                    "id": "swat2_fit_dom",
                    "name": "Villain Domination Edge",
                    "enabled": True,
                    "exclusive_group": "specialty_fit",
                    "condition": "faction == 'villain' and has_any(action_text, ['interrogate', 'torture', 'intimidate', 'dominate', 'subdue', 'capture']) and has_any(role_specialty, ['Domination', 'Conquest', 'Oppress'])",
                    "delta": "12",
                },
                {
                    "id": "swat2_tactical_gear",
                    "name": "Tactical Equipment Boost",
                    "enabled": True,
                    "exclusive_group": "",
                    "condition": "has_any(action_text, ['flashbang', 'grenade', 'smoke', 'night vision', 'knife', 'lockpick', 'stimulant']) and has_any(equipment_text + ' ' + action_text, ['flashbang', 'grenade', 'smoke', 'night vision', 'knife', 'lockpick', 'stimulant'])",
                    "delta": "8",
                },
                {
                    "id": "swat2_home_guard",
                    "name": "Defender Home-Turf Advantage",
                    "enabled": True,
                    "exclusive_group": "home_turf",
                    "condition": "play_mode != 'classic' and faction == 'swat' and not is_restrained_basic and has_any(action_text, ['fortify', 'lockdown', 'alarm', 'patrol', 'spot', 'capture', 'intercept'])",
                    "delta": "10",
                },
                {
                    "id": "swat2_infil_raid",
                    "name": "Infiltration Strike Advantage",
                    "enabled": True,
                    "exclusive_group": "home_turf",
                    "condition": "play_mode != 'classic' and faction == 'villain' and has_any(action_text, ['infiltrate', 'stealth', 'disguise', 'ambush', 'assassinate', 'trap', 'breakout'])",
                    "delta": "10",
                },
                {
                    "id": "swat2_classic_villain",
                    "name": "Lair Defense Advantage",
                    "enabled": True,
                    "exclusive_group": "home_turf",
                    "condition": "play_mode == 'classic' and faction == 'villain' and not is_restrained_basic and has_any(action_text, ['fortify', 'lockdown', 'alarm', 'patrol', 'spot', 'capture', 'intercept'])",
                    "delta": "10",
                },
                {
                    "id": "swat2_classic_swat",
                    "name": "SWAT Assault Advantage",
                    "enabled": True,
                    "exclusive_group": "home_turf",
                    "condition": "play_mode == 'classic' and faction == 'swat' and not is_restrained_basic and has_any(action_text, ['infiltrate', 'stealth', 'disguise', 'ambush', 'assassinate', 'trap', 'breakout'])",
                    "delta": "10",
                },
                {
                    "id": "swat2_brawl_mismatch",
                    "name": "Close-Quarters Weakness",
                    "enabled": True,
                    "exclusive_group": "",
                    "condition": "has_any(action_text, ['brawl', 'melee', 'punch', 'chokehold', 'charge']) and (has_any(role_specialty, ['Sniper']) or rank_score(STR, 62) <= 44)",
                    "delta": "-10",
                },
                {"id": "swat2_hp_full", "name": "Peak Stamina", "enabled": True, "exclusive_group": "hp_band", "condition": "hp >= 85", "delta": "3"},
                {"id": "swat2_hp_light", "name": "Light Wounds", "enabled": True, "exclusive_group": "hp_band", "condition": "50 <= hp <= 74", "delta": "-6"},
                {"id": "swat2_hp_heavy", "name": "Heavy Wounds", "enabled": True, "exclusive_group": "hp_band", "condition": "25 <= hp <= 49", "delta": "-16"},
                {"id": "swat2_hp_dying", "name": "Critical Condition", "enabled": True, "exclusive_group": "hp_band", "condition": "hp <= 24", "delta": "-28"},
                {
                    "id": "swat2_restraint",
                    "name": "Restrained / Bound Penalty",
                    "enabled": True,
                    "exclusive_group": "restraint_band",
                    "condition": "faction == 'swat' and is_restrained",
                    "delta": "(-14 if primary_attr in ['STR', 'AGI'] else -7) + (-6 if (primary_attr in ['STR', 'AGI'] and has_any(restraint_text, ['handcuff', 'bound', 'restrained', 'disarm'])) else 0)",
                },
                {
                    "id": "swat2_captor_home",
                    "name": "Captor Control Advantage",
                    "enabled": True,
                    "exclusive_group": "restraint_band",
                    "condition": "faction == 'villain' and has_any(stage, ['Captured', 'Execution'])",
                    "delta": "10",
                },
                {
                    "id": "swat2_corr_high",
                    "name": "Severe Corruption Instability",
                    "enabled": True,
                    "exclusive_group": "corruption_band",
                    "condition": "faction == 'swat' and corruption >= 80",
                    "delta": "-16 if primary_attr == 'WIL' else -8",
                },
                {
                    "id": "swat2_corr_mid",
                    "name": "Eroded Willpower",
                    "enabled": True,
                    "exclusive_group": "corruption_band",
                    "condition": "faction == 'swat' and corruption >= 60 and corruption < 80 and primary_attr == 'WIL'",
                    "delta": "-10",
                },
                {
                    "id": "swat2_san_low",
                    "name": "Sanity Breakdown",
                    "enabled": True,
                    "exclusive_group": "",
                    "condition": "faction == 'swat' and sanity <= 30 and primary_attr in ['WIL', 'INT']",
                    "delta": "-10",
                },
            ],
            "scene_mod_min": -35.0,
            "scene_mod_max": 30.0,
            "formulas": {
                "ability_score": "round(0.7 * primary_score + 0.3 * secondary_score, 1) if has_secondary else round(primary_score, 1)",
                "advantage": "0.50 * (roll - 50.5) + 0.70 * (ability_score - 50.0) + scene_mod + diff_mod - (action_risk - 50.0)",
                "success_prob": "clamp(sigmoid(advantage / 15.0), diff_min_prob, diff_max_prob)",
                "crit_success_prob": "min(success_prob * 0.60, success_prob * clamp(0.06 + 0.34 * max(0.0, (success_prob - 0.50) / 0.46) + diff_crit_s_delta + (0.10 if roll >= 95 else 0.0), 0.03, 0.55))",
                "crit_fail_prob": "min((1.0 - success_prob) * 0.60, (1.0 - success_prob) * clamp((0.06 + 0.34 * max(0.0, ((1.0 - success_prob) - 0.50) / 0.46)) * diff_crit_f_scale + (0.10 if roll <= 5 else 0.0), 0.02, 0.60))",
            },
            "directive": {
                "hidden": True,
                "silent_prose": True,
                "header": "[Background Action Resolution (Strictly Hidden Director Instruction)]",
                "anti_meta_rule": "[Anti-Meta Immersion Rule] This is a silent director constraint. NEVER mention words like 'dice, roll, check, probability, critical success/fail, system ruling' in prose, dialogue, inner thoughts, status panels, or choices. Translate the outcome purely into grounded tactical actions, sensory details, and battlefield consequences.",
                "tier_labels": {
                    "crit_success": "Crit Success",
                    "success": "Success",
                    "fail": "Failure",
                    "crit_fail": "Crit Failure",
                },
                "tier_descriptions": {
                    "crit_success": "Decisive Success (flawless execution creating extra tactical leverage or an immediate opening)",
                    "success": "Clean Success (objective achieved cleanly while opponents remain reactive and alert)",
                    "fail": "Setback / Failure (the attempt falters or gets countered, forcing injury, exposure, or lost ground)",
                    "crit_fail": "Catastrophic Failure (fatal blunder causing severe wounds, disarmament, or immediate capture danger)",
                },
            },
        }
    )


def build_fantasy_hp_mp_template() -> Dict[str, Any]:
    """Ready-to-use Fantasy RPG rule_engine showcasing HP/MP/derived formulas & d20 judgment."""
    return normalize_rule_engine(
        {
            "version": 1,
            "enabled": True,
            "stats_enabled": True,
            "judgment_enabled": True,
            "template_id": "fantasy_hp_mp",
            "dice_expression": "1d20",
            "rank_scores": dict(DEFAULT_RANK_SCORES),
            "stats": [
                {"key": "体质", "label": "体质", "kind": "attribute", "initial": "12", "min": "1", "max": "30", "formula": "", "visible": True},
                {"key": "力量", "label": "力量", "kind": "attribute", "initial": "12", "min": "1", "max": "30", "formula": "", "visible": True},
                {"key": "敏捷", "label": "敏捷", "kind": "attribute", "initial": "12", "min": "1", "max": "30", "formula": "", "visible": True},
                {"key": "智力", "label": "智力", "kind": "attribute", "initial": "14", "min": "1", "max": "30", "formula": "", "visible": True},
                {"key": "意志", "label": "意志", "kind": "attribute", "initial": "12", "min": "1", "max": "30", "formula": "", "visible": True},
                {"key": "hp", "label": "生命值 HP", "kind": "resource", "initial": "80 + 体质 * 5", "min": "0", "max": "80 + 体质 * 5", "formula": "", "visible": True},
                {"key": "mp", "label": "魔力值 MP", "kind": "resource", "initial": "30 + 智力 * 4", "min": "0", "max": "30 + 智力 * 4", "formula": "", "visible": True},
                {"key": "物理攻击力", "label": "物理攻击力", "kind": "derived", "initial": "", "min": "1", "max": "9999", "formula": "round(力量 * 1.5 + 敏捷 * 0.5)", "visible": True},
                {"key": "法术强度", "label": "法术强度", "kind": "derived", "initial": "", "min": "1", "max": "9999", "formula": "round(智力 * 1.8 + 意志 * 0.4)", "visible": True},
            ],
            "difficulties": [
                {"name": "简单", "mod": 12.0, "crit_s_delta": 0.05, "crit_f_scale": 0.6, "min_prob": 0.10, "max_prob": 0.96},
                {"name": "普通", "mod": 0.0, "crit_s_delta": 0.0, "crit_f_scale": 1.0, "min_prob": 0.05, "max_prob": 0.95},
                {"name": "困难", "mod": -10.0, "crit_s_delta": -0.03, "crit_f_scale": 1.25, "min_prob": 0.03, "max_prob": 0.92},
                {"name": "史诗", "mod": -18.0, "crit_s_delta": -0.05, "crit_f_scale": 1.4, "min_prob": 0.02, "max_prob": 0.88},
            ],
            "default_difficulty": "普通",
            "action_domains": [
                {"attr": "力量", "aliases": ["STR"], "base_risk": 50, "keywords": ["劈砍", "挥剑", "格挡", "破门", "撞击", "肉搏", "角力", "强攻"]},
                {"attr": "敏捷", "aliases": ["AGI", "DEX"], "base_risk": 50, "keywords": ["闪避", "潜行", "射箭", "偷袭", "翻越", "开锁", "逃脱", "疾跑"]},
                {"attr": "智力", "aliases": ["INT"], "base_risk": 48, "keywords": ["施法", "咏唱", "火球", "治疗术", "魔法", "魔导", "调查", "解析", "识破", "炼金"]},
                {"attr": "意志", "aliases": ["WIL"], "base_risk": 50, "keywords": ["抵御", "冥想", "交涉", "威慑", "说服", "抗拒", "忍耐"]},
            ],
            "triggers": {
                "require_history": False,
                "meta_hints": ["不要写", "别写", "换人称", "ooc", "修改设定"],
                "high_risk_keywords": ["强攻", "禁咒", "刺杀", "突围"],
                "high_risk_delta": 8.0,
                "high_risk_cap": 68.0,
                "low_risk_keywords": ["调查", "观察", "冥想", "搜索"],
                "low_risk_delta": -5.0,
                "low_risk_floor": 40.0,
            },
            "modifiers": [
                {"id": "fan_low_mp", "name": "魔力枯竭施法惩罚", "enabled": True, "exclusive_group": "", "condition": "primary_attr == '智力' and mp < 15", "delta": "-18"},
                {"id": "fan_low_hp", "name": "重伤垂危状态", "enabled": True, "exclusive_group": "hp_state", "condition": "stat_ratio('hp', 1.0) <= 0.30", "delta": "-15"},
                {"id": "fan_full_hp", "name": "状态极佳", "enabled": True, "exclusive_group": "hp_state", "condition": "stat_ratio('hp', 1.0) >= 0.85", "delta": "4"},
            ],
            "scene_mod_min": -30.0,
            "scene_mod_max": 30.0,
            "formulas": {
                "ability_score": "clamp((primary_score - 10.0) * 5.0 + 50.0, 10.0, 98.0)",
                "advantage": "2.4 * (roll - 10.5) + 0.65 * (ability_score - 50.0) + scene_mod + diff_mod - (action_risk - 50.0)",
                "success_prob": "clamp(sigmoid(advantage / 14.0), diff_min_prob, diff_max_prob)",
                "crit_success_prob": "min(success_prob * 0.55, success_prob * clamp((0.25 if roll >= 20 else 0.06) + 0.25 * max(0.0, success_prob - 0.50) + diff_crit_s_delta, 0.04, 0.50))",
                "crit_fail_prob": "min((1.0 - success_prob) * 0.55, (1.0 - success_prob) * clamp(((0.25 if roll <= 1 else 0.06) + 0.25 * max(0.0, 0.50 - success_prob)) * diff_crit_f_scale, 0.02, 0.50))",
            },
            "directive": {
                "hidden": True,
                "silent_prose": True,
                "header": "【后台奇幻法则裁定（仅作导演参考）】",
                "anti_meta_rule": "【沉浸铁律】请将上述成败转化为魔法波动、体力消耗、剑招交锋与局势转折，勿直接暴露检定或骰子术语。",
            },
        }
    )


def build_coc_d100_san_template() -> Dict[str, Any]:
    """CoC D100 style HP / MP / SAN rule_engine template."""
    return normalize_rule_engine(
        {
            "version": 1,
            "enabled": True,
            "stats_enabled": True,
            "judgment_enabled": True,
            "template_id": "coc_d100_san",
            "dice_expression": "1d100",
            "stats": [
                {"key": "体质", "label": "CON 体质", "kind": "attribute", "initial": "55", "min": "5", "max": "99", "formula": "", "visible": True},
                {"key": "体型", "label": "SIZ 体型", "kind": "attribute", "initial": "55", "min": "5", "max": "99", "formula": "", "visible": True},
                {"key": "力量", "label": "STR 力量", "kind": "attribute", "initial": "50", "min": "5", "max": "99", "formula": "", "visible": True},
                {"key": "敏捷", "label": "DEX 敏捷", "kind": "attribute", "initial": "60", "min": "5", "max": "99", "formula": "", "visible": True},
                {"key": "智力", "label": "INT 智力", "kind": "attribute", "initial": "70", "min": "5", "max": "99", "formula": "", "visible": True},
                {"key": "意志", "label": "POW 意志", "kind": "attribute", "initial": "60", "min": "5", "max": "99", "formula": "", "visible": True},
                {"key": "hp", "label": "生命值 HP", "kind": "resource", "initial": "floor((体质 + 体型) / 10)", "min": "0", "max": "max(1, floor((体质 + 体型) / 10))", "formula": "", "visible": True},
                {"key": "mp", "label": "魔法值 MP", "kind": "resource", "initial": "floor(意志 / 5)", "min": "0", "max": "max(1, floor(意志 / 5))", "formula": "", "visible": True},
                {"key": "san", "label": "理智值 SAN", "kind": "resource", "initial": "意志", "min": "0", "max": "99", "formula": "", "visible": True},
            ],
            "difficulties": [
                {"name": "常规", "mod": 0.0, "crit_s_delta": 0.0, "crit_f_scale": 1.0, "min_prob": 0.04, "max_prob": 0.96},
                {"name": "困难", "mod": -15.0, "crit_s_delta": -0.02, "crit_f_scale": 1.2, "min_prob": 0.03, "max_prob": 0.92},
                {"name": "极难", "mod": -28.0, "crit_s_delta": -0.04, "crit_f_scale": 1.4, "min_prob": 0.02, "max_prob": 0.85},
            ],
            "default_difficulty": "常规",
            "action_domains": [
                {"attr": "智力", "aliases": ["INT", "侦查"], "base_risk": 48, "keywords": ["调查", "搜索", "翻找", "推理", "解读", "聆听", "观察", "资料"]},
                {"attr": "敏捷", "aliases": ["DEX", "闪避"], "base_risk": 50, "keywords": ["潜行", "躲藏", "逃跑", "闪避", "射击", "撬锁", "翻窗"]},
                {"attr": "力量", "aliases": ["STR", "格斗"], "base_risk": 52, "keywords": ["破门", "格斗", "推开", "搏斗", "挣脱", "擒拿"]},
                {"attr": "意志", "aliases": ["POW", "SAN"], "base_risk": 50, "keywords": ["直视", "理智", "抗拒", "镇定", "仪式", "说服", "交涉"]},
            ],
            "triggers": {"require_history": False},
            "modifiers": [
                {"id": "coc_low_san", "name": "理智动摇惊恐", "enabled": True, "exclusive_group": "", "condition": "san <= 35", "delta": "-15"},
                {"id": "coc_low_hp", "name": "重伤失血惩罚", "enabled": True, "exclusive_group": "", "condition": "stat_ratio('hp', 1.0) <= 0.35", "delta": "-12"},
            ],
            "formulas": {
                "ability_score": "clamp(primary_score, 5.0, 99.0)",
                "advantage": "0.50 * (50.5 - roll) + 0.75 * (ability_score - 50.0) + scene_mod + diff_mod - (action_risk - 50.0)",
                "success_prob": "clamp(sigmoid(advantage / 15.0), diff_min_prob, diff_max_prob)",
                "crit_success_prob": "min(success_prob * 0.5, success_prob * clamp((0.35 if roll <= 5 else 0.05) + diff_crit_s_delta, 0.02, 0.45))",
                "crit_fail_prob": "min((1.0 - success_prob) * 0.5, (1.0 - success_prob) * clamp((0.35 if roll >= 96 else 0.05) * diff_crit_f_scale, 0.02, 0.45))",
            },
        }
    )


def get_rule_engine_templates() -> List[Dict[str, Any]]:
    """Return all built-in transparent rule engine templates for the Studio editor."""
    return [
        {
            "id": "swat2_standard",
            "name": "特警2 标准化概率暗骰体系 (1d100)",
            "description": "完整还原《特警败北模拟器2》S+~E-等级、4维属性、4难度、20条情境修正公式与反元叙事导演指令，全部参数与公式可自由改写。",
            "rule_engine": build_swat2_rule_engine(),
        },
        {
            "id": "fantasy_hp_mp",
            "name": "奇幻冒险 HP / MP 与派生属性体系 (1d20)",
            "description": "展示自定义数值计算（HP上限 = 80+体质*5、MP上限 = 30+智力*4、攻击力与法术强度自动派生）及 1d20 数学判定公式。",
            "rule_engine": build_fantasy_hp_mp_template(),
        },
        {
            "id": "coc_d100_san",
            "name": "克苏鲁 D100 理智与衍生数值体系 (1d100)",
            "description": "包含体质/体型派生HP、意志派生MP与SAN理智联动惩罚，适合调查悬疑向剧本。",
            "rule_engine": build_coc_d100_san_template(),
        },
        {
            "id": "custom_blank",
            "name": "空白自定义公式模板",
            "description": "清空自定义修正与数值，从零编写专属 HP/MP 公式和判定数学模型。",
            "rule_engine": normalize_rule_engine({"enabled": True, "template_id": "custom"}),
        },
    ]


# ==================== Deterministic Stats & Formula Evaluation ====================

def _make_blank_state(state: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    base: Dict[str, Any] = {
        "resources": [],
        "attributes": {},
        "equipment": {},
        "inventory": [],
        "npcs": [],
        "quests": [],
        "clocks": [],
        "scene": {"time": "", "location": "", "condition": ""},
    }
    if isinstance(state, dict):
        for k in base:
            if k in state and state[k] is not None:
                base[k] = copy.deepcopy(state[k])
    return base


def _stat_map_for_env(
    state: Dict[str, Any],
    rank_scores: Dict[str, float],
) -> Tuple[Dict[str, Any], Dict[str, Dict[str, float]]]:
    env: Dict[str, Any] = {}
    stats_idx: Dict[str, Dict[str, float]] = {}

    for k, v in (state.get("attributes") or {}).items():
        sk = str(k).strip()
        if not sk:
            continue
        env[f"{sk}_raw"] = v
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            env[sk] = float(v)
        else:
            s_val = str(v or "").strip()
            env[f"{sk}_rank"] = s_val
            try:
                env[sk] = float(s_val)
            except ValueError:
                up = s_val.upper()
                if up in rank_scores:
                    env[sk] = float(rank_scores[up])
                else:
                    env[sk] = s_val

    for r in state.get("resources") or []:
        if not isinstance(r, dict):
            continue
        rk = str(r.get("key") or r.get("label") or "").strip()
        rlbl = str(r.get("label") or rk).strip()
        cur = _safe_float(r.get("current"), 0.0)
        mx = _safe_float(r.get("max"), 100.0)
        if rk:
            env[rk] = cur
            env[f"max_{rk}"] = mx
            stats_idx[rk] = {"current": cur, "max": mx}
            stats_idx[rk.lower()] = {"current": cur, "max": mx}
        if rlbl and rlbl != rk:
            env[rlbl] = cur
            stats_idx[rlbl] = {"current": cur, "max": mx}
    return env, stats_idx


def _parse_stat_from_text(ai_text: str, patterns: List[str]) -> Optional[Tuple[int, Optional[int]]]:
    if not ai_text or not patterns:
        return None
    for pat in patterns:
        try:
            m = re.search(pat, ai_text, re.IGNORECASE)
        except re.error:
            continue
        if m:
            cur = _safe_int(m.group(1), 0)
            mx = _safe_int(m.group(2), 0) if m.lastindex and m.lastindex >= 2 else None
            return cur, mx
    return None


def apply_rule_engine_stats_to_state(
    state: Optional[Dict[str, Any]],
    rule_engine: Optional[Dict[str, Any]],
    *,
    ai_text: str = "",
    is_init: bool = False,
) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """Deterministically initialize and recalculate custom stats/HP/MP/derived formulas."""
    st = _make_blank_state(state)
    if not isinstance(rule_engine, dict) or not rule_engine.get("enabled"):
        return st, []
    if rule_engine.get("stats_enabled", True) is False:
        return st, []
    stat_defs = rule_engine.get("stats") or []
    if not stat_defs:
        return st, []

    rk_scores = {
        str(k).strip().upper(): _safe_float(v, 50.0)
        for k, v in (rule_engine.get("rank_scores") or DEFAULT_RANK_SCORES).items()
    }
    res_list: List[Dict[str, Any]] = [dict(r) for r in (st.get("resources") or []) if isinstance(r, dict)]
    res_by_key: Dict[str, Dict[str, Any]] = {}
    for r in res_list:
        k = str(r.get("key") or r.get("label") or "").strip()
        if k:
            res_by_key[k] = r
    attrs: Dict[str, Any] = dict(st.get("attributes") or {})
    trace: List[Dict[str, Any]] = []

    def _cur_env() -> Tuple[Dict[str, Any], Dict[str, Dict[str, float]]]:
        temp_st = {**st, "resources": res_list, "attributes": attrs}
        env, idx = _stat_map_for_env(temp_st, rk_scores)
        for sd in stat_defs:
            sk = str(sd.get("key") or "").strip()
            if sk and sk not in env:
                env[sk] = 0.0
                env.setdefault(f"max_{sk}", 100.0)
        return env, idx

    # Pass 1: Attributes (initial & non-derived)
    for sd in stat_defs:
        if sd.get("kind") != "attribute":
            continue
        key = str(sd.get("key") or "").strip()
        if not key:
            continue
        init_expr = str(sd.get("initial") or "").strip()
        if is_init and key not in attrs and init_expr:
            env, idx = _cur_env()
            try:
                if init_expr.upper() in rk_scores:
                    attrs[key] = init_expr.upper()
                else:
                    val = eval_math_formula(init_expr, env, rank_scores=rk_scores, state_stats=idx)
                    attrs[key] = int(round(val)) if isinstance(val, (int, float)) and abs(val - round(val)) < 1e-6 else val
                trace.append({"key": key, "kind": "attribute", "value": attrs[key], "source": "initial"})
            except Exception as exc:
                trace.append({"key": key, "kind": "attribute", "error": str(exc)})

    # Pass 2: Resources (HP / MP / SAN / etc.)
    for sd in stat_defs:
        if sd.get("kind") != "resource":
            continue
        key = str(sd.get("key") or "").strip()
        label = str(sd.get("label") or key).strip()
        if not key:
            continue
        env, idx = _cur_env()
        err_msg: Optional[str] = None

        min_expr = str(sd.get("min") or "0").strip()
        max_expr = str(sd.get("max") or "100").strip()
        init_expr = str(sd.get("initial") or "").strip()
        formula_expr = str(sd.get("formula") or "").strip()

        min_val = 0.0
        max_val = 100.0
        try:
            if min_expr:
                min_val = _safe_float(eval_math_formula(min_expr, env, rank_scores=rk_scores, state_stats=idx), 0.0)
        except Exception as exc:
            err_msg = f"min: {exc}"
        try:
            if max_expr:
                max_val = _safe_float(eval_math_formula(max_expr, env, rank_scores=rk_scores, state_stats=idx), 100.0)
        except Exception as exc:
            err_msg = f"max: {exc}"
        if min_val > max_val:
            max_val = min_val

        existing = res_by_key.get(key)
        if existing is None:
            parsed = _parse_stat_from_text(ai_text, sd.get("parse_patterns") or [])
            if parsed is not None:
                cur_val = float(parsed[0])
                if parsed[1] is not None and not max_expr:
                    max_val = float(parsed[1])
            elif init_expr:
                try:
                    cur_val = _safe_float(eval_math_formula(init_expr, env, rank_scores=rk_scores, state_stats=idx), max_val)
                except Exception as exc:
                    cur_val = max_val
                    err_msg = err_msg or f"initial: {exc}"
            else:
                cur_val = max_val
            if not sd.get("visible", True):
                continue
            existing = {"key": key, "label": label, "current": int(round(cur_val)), "max": int(round(max_val))}
            res_list.append(existing)
            res_by_key[key] = existing
        else:
            existing["label"] = label
            cur_val = _safe_float(existing.get("current"), max_val)
            if is_init and init_expr and cur_val == 0 and _safe_float(existing.get("max"), 0) == 0:
                try:
                    cur_val = _safe_float(eval_math_formula(init_expr, env, rank_scores=rk_scores, state_stats=idx), max_val)
                except Exception:
                    pass
            elif formula_expr and not is_init:
                try:
                    cur_val = _safe_float(eval_math_formula(formula_expr, env, rank_scores=rk_scores, state_stats=idx), cur_val)
                except Exception as exc:
                    err_msg = err_msg or f"formula: {exc}"

        if formula_expr and is_init:
            try:
                cur_val = _safe_float(eval_math_formula(formula_expr, env, rank_scores=rk_scores, state_stats=idx), cur_val)
            except Exception as exc:
                err_msg = err_msg or f"formula: {exc}"

        clamped = max(min_val, min(max_val, cur_val))
        existing["current"] = int(round(clamped)) if abs(clamped - round(clamped)) < 1e-6 else round(clamped, 2)
        existing["max"] = int(round(max_val)) if abs(max_val - round(max_val)) < 1e-6 else round(max_val, 2)
        trace.append(
            {
                "key": key,
                "label": label,
                "kind": "resource",
                "current": existing["current"],
                "max": existing["max"],
                **({"error": err_msg} if err_msg else {}),
            }
        )

    # Pass 3: Derived stats & attributes with formulas
    for sd in stat_defs:
        kind = sd.get("kind")
        formula_expr = str(sd.get("formula") or "").strip()
        if kind != "derived" and not (kind == "attribute" and formula_expr):
            continue
        key = str(sd.get("key") or "").strip()
        if not key or not formula_expr:
            continue
        env, idx = _cur_env()
        try:
            val = eval_math_formula(formula_expr, env, rank_scores=rk_scores, state_stats=idx)
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                fval = float(val)
                min_s = str(sd.get("min") or "").strip()
                max_s = str(sd.get("max") or "").strip()
                if min_s:
                    fval = max(_safe_float(eval_math_formula(min_s, env, rank_scores=rk_scores, state_stats=idx), fval), fval)
                if max_s:
                    fval = min(_safe_float(eval_math_formula(max_s, env, rank_scores=rk_scores, state_stats=idx), fval), fval)
                out_val: Any = int(round(fval)) if abs(fval - round(fval)) < 1e-6 else round(fval, 2)
            else:
                out_val = val
            if sd.get("visible", True):
                attrs[key] = out_val
            trace.append({"key": key, "label": sd.get("label") or key, "kind": "derived", "value": out_val})
        except Exception as exc:
            trace.append({"key": key, "label": sd.get("label") or key, "kind": "derived", "error": str(exc)})

    st["resources"] = res_list
    st["attributes"] = attrs
    return st, trace


# ==================== Legacy SWAT2 Detection & Rule Resolution ====================

def is_legacy_swat2_project(project_data: Optional[Dict[str, Any]]) -> bool:
    """Detect whether a legacy project without explicit rule_engine is SWAT2."""
    if not isinstance(project_data, dict):
        return False
    meta = project_data.get("guided_meta") or {}
    if isinstance(meta, dict):
        if meta.get("auto_decision_dice") is False:
            return False
        if meta.get("auto_decision_dice") is True or meta.get("setup_deck") == "swat2":
            return True
    if str(project_data.get("id") or "") == "camp_swat_defeat_2":
        return True
    norm_name = re.sub(r"\s+", "", str(project_data.get("name") or "")).lower()
    return any(title in norm_name for title in ("特警败北模拟器2", "特警战败模拟器2", "swatdefeatsimulator2"))


def resolve_project_rule_engine(project_data: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Return normalized project rule_engine (with automatic upgrade for legacy SWAT2 cards)."""
    if not isinstance(project_data, dict):
        return empty_rule_engine()
    raw_re = project_data.get("rule_engine")
    if isinstance(raw_re, dict) and "enabled" in raw_re:
        return normalize_rule_engine(raw_re)
    if is_legacy_swat2_project(project_data):
        return build_swat2_rule_engine()
    return empty_rule_engine()


# ==================== Context Extraction, Detection & Evaluation ====================

def _extract_action_choices_local(text: str) -> List[Dict[str, Any]]:
    choices: List[Dict[str, Any]] = []
    if not text:
        return choices
    sec = text
    m = re.search(r"<summary>\s*(?:行动推荐|Recommended Actions|Action Options)\s*</summary>([\s\S]*?)</details>", text, re.IGNORECASE)
    if m:
        sec = m.group(1)
    for ln in sec.splitlines():
        mc = re.match(r"^\s*([1-6])\s*[.、:：]\s*(.+)$", ln)
        if mc:
            choices.append({"index": int(mc.group(1)), "text": mc.group(2).strip()})
    return choices


def _parse_attr_val_from_text(text: str, domains: List[Dict[str, Any]], rank_scores: Dict[str, float]) -> Dict[str, Any]:
    found: Dict[str, Any] = {}
    for dm in domains:
        attr = str(dm.get("attr") or "").strip()
        if not attr:
            continue
        names = [attr] + [str(a).strip() for a in (dm.get("aliases") or []) if str(a).strip()]
        pat = r"(?:" + "|".join(re.escape(n) for n in names) + r")\s*[\]*：:\s]*([SABCDE][+-]?|\d+(?:\.\d+)?)"
        m = re.search(pat, text or "", re.IGNORECASE)
        if m:
            raw = m.group(1).strip()
            if raw.upper() in rank_scores:
                found[attr] = raw.upper()
            else:
                try:
                    found[attr] = float(raw) if "." in raw else int(raw)
                except ValueError:
                    found[attr] = raw
    return found


def extract_rule_context(
    rule_engine: Dict[str, Any],
    chat_messages: List[Dict[str, Any]],
    active_state: Optional[Dict[str, Any]] = None,
    chat_variables: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Extract normalized character attributes, difficulty, stage, resources & equipment."""
    msgs = chat_messages or []
    user_msgs = [str(m.get("prompt_content") or m.get("content") or "") for m in msgs if m.get("role") == "user"]
    asst_msgs = [str(m.get("content") or "") for m in msgs if m.get("role") == "assistant"]
    first_user = user_msgs[0] if user_msgs else ""
    last_asst = asst_msgs[-1] if asst_msgs else ""

    rk_scores = {
        str(k).strip().upper(): _safe_float(v, 50.0)
        for k, v in (rule_engine.get("rank_scores") or DEFAULT_RANK_SCORES).items()
    }
    domains = rule_engine.get("action_domains") or []
    stat_defs = rule_engine.get("stats") or []

    # 1. Attributes: stat_def initial -> character_defaults -> opening -> panel -> active_state
    attrs: Dict[str, Any] = {}
    for sd in stat_defs:
        if sd.get("kind") == "attribute":
            k = str(sd.get("key") or "").strip()
            init_v = str(sd.get("initial") or "").strip()
            if k:
                if init_v.upper() in rk_scores:
                    attrs[k] = init_v.upper()
                elif init_v:
                    try:
                        attrs[k] = float(init_v) if "." in init_v else int(init_v)
                    except ValueError:
                        attrs[k] = init_v
                else:
                    attrs[k] = "B"
    for dm in domains:
        k = str(dm.get("attr") or "").strip()
        if k and k not in attrs:
            attrs[k] = "B"

    opening_protag_slice = re.split(r"【(?:敌对|来犯|潜入方|守卫方)|\[\**(?:Hostile|Incoming|Infiltrating|Defending|Enemy)", first_user, maxsplit=1)[0]
    for cd in rule_engine.get("character_defaults") or []:
        aliases = cd.get("aliases") or []
        if any(a.lower() in opening_protag_slice.lower() for a in aliases):
            attrs.update(cd.get("attributes") or {})
            break

    attrs.update(_parse_attr_val_from_text(opening_protag_slice, domains, rk_scores))
    if last_asst:
        m_panel = re.search(r"<summary>\s*(?:系统面板|System Panel)\s*</summary>([\s\S]*?)</details>", last_asst, re.IGNORECASE)
        if m_panel:
            attrs.update(_parse_attr_val_from_text(m_panel.group(1), domains, rk_scores))

    st_attrs = (active_state or {}).get("attributes") or {}
    if isinstance(st_attrs, dict):
        for k, v in st_attrs.items():
            if v is not None and str(v).strip() != "":
                attrs[str(k)] = v

    # 2. Difficulty
    diffs = rule_engine.get("difficulties") or [{"name": "普通", "mod": 0.0}]
    diff_names = [str(d["name"]) for d in diffs if isinstance(d, dict) and d.get("name")]
    default_diff = str(rule_engine.get("default_difficulty") or (diff_names[0] if diff_names else "普通"))
    game_difficulty = default_diff if default_diff in diff_names else (diff_names[0] if diff_names else "普通")
    if isinstance(chat_variables, dict):
        for key in ("game_difficulty", "difficulty"):
            v = str(chat_variables.get(key) or "").strip()
            if v in diff_names:
                game_difficulty = v
                break
    if diff_names:
        diff_alt = "|".join(re.escape(dn) for dn in diff_names)
        for u_txt in reversed(user_msgs):
            m_diff = re.search(rf"(?:游戏难度|难度|Difficulty)[：:\s\*]*({diff_alt})", u_txt, re.IGNORECASE)
            if m_diff:
                game_difficulty = m_diff.group(1)
                break
            m_diff2 = re.search(rf"({diff_alt})(?:难度|\s+Difficulty)", u_txt, re.IGNORECASE)
            if m_diff2:
                game_difficulty = m_diff2.group(1)
                break

    # 3. Faction, play mode & specialty
    all_u = "\n".join(user_msgs)
    faction = (
        "villain"
        if (
            "玩家扮演反派" in all_u
            or "反方阵营" in first_user
            or "Player Villain" in all_u
            or "Play as Villain" in first_user
            or "Villain Faction" in first_user
        )
        else "swat"
    )
    play_mode = (
        "classic"
        if ("经典双阵营对抗模式" in first_user or "Classic Dual-Faction" in first_user)
        else "guard_infiltrate"
    )

    spec_lines = [
        ln.strip()
        for ln in opening_protag_slice.splitlines()
        if any(
            tag in ln.lower()
            for tag in ("定位", "战术倾向", "装备", "武器", "防具", "特长", "职业", "流派", "role", "specialty", "gear", "loadout", "weapons", "armor", "tactics")
        )
    ]
    role_specialty = "\n".join(spec_lines)

    # 4. Stage & restraint
    scene = (active_state or {}).get("scene") or {}
    cond = str(scene.get("condition") or "")
    stage = ""
    restraint_text = cond
    if last_asst:
        m_st = re.search(r"(?:当前阶段|Current Phase)[：:\*\s]*[【\[]?([^】\]\n]+)[】\]]?", last_asst, re.IGNORECASE)
        if m_st:
            stage = m_st.group(1).strip()
        m_rst = re.search(r"(?:当前暴露/拘束状态|受限/负面影响|Exposure / Restraint Status|Penalties / Debuffs)[：:\*\s]*([^\n]+)", last_asst, re.IGNORECASE)
        if m_rst:
            restraint_text = f"{restraint_text} {m_rst.group(1).strip()}".strip()
    if not stage and cond:
        for st_kw in (
            "准备阶段", "装备阶段", "潜行阶段", "交战阶段", "被捕阶段", "处刑阶段", "结算阶段", "自由阶段",
            "Preparation Phase", "Equipment Phase", "Stealth Phase", "Combat Phase", "Captured Phase", "Execution Phase", "Settlement Phase", "Free Phase",
        ):
            if st_kw.lower() in cond.lower():
                stage = st_kw
                break

    # 5. Resources (all defined + active_state resources)
    resources: Dict[str, Dict[str, float]] = {}
    for sd in stat_defs:
        if sd.get("kind") == "resource":
            rk = str(sd.get("key") or "").strip()
            if rk:
                init_num = _safe_float(sd.get("initial"), 0.0) if str(sd.get("initial") or "").strip().isdigit() else 0.0
                mx_num = _safe_float(sd.get("max"), 100.0) if str(sd.get("max") or "").strip().isdigit() else 100.0
                if rk == "hp" and init_num == 0.0:
                    init_num = 100.0
                if rk == "sanity" and init_num == 0.0:
                    init_num = 100.0
                resources[rk] = {"current": init_num, "max": mx_num}
    # Ensure classic SWAT2 convenience aliases even on custom cards
    for r in (active_state or {}).get("resources") or []:
        if not isinstance(r, dict):
            continue
        key = str(r.get("key") or "").strip().lower()
        lbl = str(r.get("label") or "")
        cur_val = _safe_float(r.get("current"), 0.0)
        mx_val = _safe_float(r.get("max"), 100.0)
        if key:
            resources[key] = {"current": cur_val, "max": mx_val}
        if key == "hp" or "健康" in lbl or "生命" in lbl or "health" in lbl.lower():
            resources["hp"] = {"current": cur_val, "max": mx_val}
        elif key == "corruption" or "恶堕" in lbl or "屈服" in lbl or "corruption" in lbl.lower() or "submission" in lbl.lower():
            resources["corruption"] = {"current": cur_val, "max": mx_val}
        elif key == "sanity" or key == "san" or "理智" in lbl or "抗性" in lbl or "sanity" in lbl.lower() or "resistance" in lbl.lower():
            resources["sanity"] = {"current": cur_val, "max": mx_val}
            resources["san"] = {"current": cur_val, "max": mx_val}
        elif key == "mp" or "魔力" in lbl or "法力" in lbl or "mana" in lbl.lower():
            resources["mp"] = {"current": cur_val, "max": mx_val}

    # 6. Equipment & inventory text
    eq_parts: List[str] = [opening_protag_slice]
    for slot, item in ((active_state or {}).get("equipment") or {}).items():
        nm = item.get("name") if isinstance(item, dict) else str(item or "")
        if nm:
            eq_parts.append(f"{slot}:{nm}")
    for it in (active_state or {}).get("inventory") or []:
        if isinstance(it, dict) and it.get("name"):
            eq_parts.append(str(it["name"]))
    equipment_text = " ".join(eq_parts)

    last_choices = _extract_action_choices_local(last_asst) if last_asst else []

    return {
        "attributes": attrs,
        "game_difficulty": game_difficulty,
        "faction": faction,
        "play_mode": play_mode,
        "role_specialty": role_specialty,
        "stage": stage,
        "restraint_text": restraint_text,
        "resources": resources,
        "hp": resources.get("hp", {}).get("current", 100.0),
        "corruption": resources.get("corruption", {}).get("current", 0.0),
        "sanity": resources.get("sanity", resources.get("san", {})).get("current", 100.0),
        "mp": resources.get("mp", {}).get("current", 100.0),
        "equipment_text": equipment_text,
        "last_choices": last_choices,
    }


def detect_rule_decision(
    rule_engine: Dict[str, Any],
    user_text: str,
    ctx: Dict[str, Any],
    *,
    has_history: bool,
    ignore_history_gate: bool = False,
) -> Optional[Dict[str, Any]]:
    """Detect whether the player input triggers an action check under `rule_engine`."""
    raw = str(user_text or "").strip()
    trig = rule_engine.get("triggers") or {}
    if not raw:
        return None
    if not ignore_history_gate and trig.get("require_history", True) and not has_history:
        return None

    setup_markers = trig.get("setup_markers") or []
    if any(mk in raw for mk in setup_markers):
        return None

    # Resolve numbered choice selections against last assistant choices
    resolved = raw
    m_num = re.match(r"^(?:选|选择|行动|choose|pick|option|action)?\s*([1-6])\s*(?:[.、:：\)]\s*(.*))?$", raw, re.IGNORECASE)
    picked_choice_idx: Optional[int] = None
    if m_num:
        idx = int(m_num.group(1))
        picked_choice_idx = idx
        choice_obj = next((c for c in (ctx.get("last_choices") or []) if int(c.get("index", 0)) == idx), None)
        if choice_obj:
            extra = (m_num.group(2) or "").strip()
            resolved = f"{choice_obj.get('text', '')} {extra}".strip()

    low = resolved.lower()
    domains = rule_engine.get("action_domains") or []
    all_kws = [kw for dm in domains for kw in (dm.get("keywords") or [])]
    has_action_kw = any((kw in resolved or str(kw).lower() in low) for kw in all_kws)

    meta_hints = trig.get("meta_hints") or []
    if any(meta.lower() in low for meta in meta_hints) and not has_action_kw:
        return None

    stage = str(ctx.get("stage") or "")
    stage_low = stage.lower()
    skip_stages = trig.get("skip_stages") or []
    passive_hints = trig.get("passive_setup_hints") or []
    active_override = trig.get("active_override_hints") or []
    if skip_stages and any(s.lower() in stage_low for s in skip_stages):
        if any(p.lower() in low for p in passive_hints) and not any(act.lower() in low for act in active_override):
            return None

    settlement_stages = trig.get("settlement_stages") or []
    settlement_admin = trig.get("settlement_admin_hints") or []
    if settlement_stages and any(s.lower() in stage_low for s in settlement_stages):
        if any(p.lower() in low for p in settlement_admin) and not has_action_kw:
            return None

    restricted_stages = trig.get("restricted_stages") or []
    restricted_active = trig.get("restricted_active_hints") or []
    if restricted_stages and any(s.lower() in stage_low for s in restricted_stages):
        if not any(act.lower() in low for act in restricted_active):
            return None

    domain_hits: Dict[str, List[str]] = {}
    domain_risk: Dict[str, float] = {}
    for dm in domains:
        attr = str(dm.get("attr") or "").strip()
        if not attr:
            continue
        domain_risk[attr] = _safe_float(dm.get("base_risk"), 50.0)
        hits = [kw for kw in (dm.get("keywords") or []) if (kw in resolved or str(kw).lower() in low)]
        if hits:
            domain_hits[attr] = hits

    primary_attr = ""
    secondary_attr = ""
    matched_kws: List[str] = []

    if domain_hits:
        ranked = sorted(domain_hits.items(), key=lambda kv: (len(kv[1]), max(len(w) for w in kv[1])), reverse=True)
        primary_attr = ranked[0][0]
        matched_kws = list(ranked[0][1])
        if len(ranked) > 1:
            secondary_attr = ranked[1][0]
            matched_kws.extend(ranked[1][1])
    elif picked_choice_idx is not None and not any(p in low for p in ("继续", "跳过", "快进", "continue", "skip", "fast-forward")):
        if skip_stages and any(s.lower() in stage_low for s in skip_stages):
            return None
        if restricted_stages and any(s.lower() in stage_low for s in restricted_stages):
            return None
        for fb in trig.get("stage_choice_fallbacks") or []:
            skws = fb.get("stage_keywords") or []
            akws = fb.get("action_keywords") or []
            if skws and not any(s.lower() in stage_low for s in skws):
                continue
            if akws and not any(a.lower() in low for a in akws):
                continue
            primary_attr = str(fb.get("primary_attr") or "")
            secondary_attr = str(fb.get("secondary_attr") or "")
            break
        if not primary_attr and domains:
            primary_attr = str(domains[0].get("attr") or "")
        elif not primary_attr:
            return None
    else:
        return None

    base_risk = domain_risk.get(primary_attr, 50.0)
    if any(w.lower() in low for w in (trig.get("high_risk_keywords") or [])):
        cap = _safe_float(trig.get("high_risk_cap"), 66.0)
        delta = _safe_float(trig.get("high_risk_delta"), 8.0)
        base_risk = min(cap, base_risk + delta)
    elif any(w.lower() in low for w in (trig.get("low_risk_keywords") or [])):
        floor = _safe_float(trig.get("low_risk_floor"), 44.0)
        delta = _safe_float(trig.get("low_risk_delta"), -5.0)
        base_risk = max(floor, base_risk + delta)

    skill_label = matched_kws[0] if matched_kws else (f"{primary_attr} Check" if primary_attr.isascii() else f"{primary_attr}判定")
    if len(skill_label) > 10:
        skill_label = skill_label[:10]

    return {
        "resolved_text": resolved,
        "primary_attr": primary_attr,
        "secondary_attr": secondary_attr,
        "action_risk": base_risk,
        "skill": skill_label,
        "matched_keywords": matched_kws[:5],
    }


def _roll_dice_from_expr(expr: str, forced_roll: Optional[int] = None) -> Dict[str, Any]:
    raw = str(expr or "1d100").strip()
    m = re.match(r"^\s*(\d{1,2})?d(\d{1,4})(?:(kh|kl)(\d{1,2}))?(\s*[+-]\s*\d{1,4})?\s*$", raw, re.IGNORECASE)
    if not m:
        count, sides, keep_mode, keep_n, mod = 1, 100, "", 1, 0
        raw = "1d100"
    else:
        count = max(1, min(20, int(m.group(1) or 1)))
        sides = max(2, min(1000, int(m.group(2))))
        keep_mode = (m.group(3) or "").lower()
        keep_n = max(1, min(count, int(m.group(4)))) if m.group(4) else count
        mod = int(re.sub(r"\s+", "", m.group(5) or "0"))

    dice_min = keep_n * 1 + mod
    dice_max = keep_n * sides + mod
    dice_mid = (dice_min + dice_max) / 2.0

    if forced_roll is not None:
        total = max(dice_min, min(dice_max, int(forced_roll)))
        rolls = [total - mod]
        kept = list(rolls)
        raw_sum = total - mod
    else:
        rolls = [secrets.randbelow(sides) + 1 for _ in range(count)]
        if keep_mode == "kh":
            kept = sorted(rolls, reverse=True)[:keep_n]
        elif keep_mode == "kl":
            kept = sorted(rolls)[:keep_n]
        else:
            kept = list(rolls)
        raw_sum = sum(kept)
        total = raw_sum + mod

    return {
        "expression": raw,
        "rolls": rolls,
        "kept": kept,
        "dice_mod": mod,
        "raw_total": raw_sum,
        "total": total,
        "dice_min": float(dice_min),
        "dice_max": float(dice_max),
        "dice_mid": float(dice_mid),
    }


def _score_to_rank_label(score: float, rank_scores: Dict[str, float]) -> str:
    best_rank = "B"
    best_dist = 1e9
    for rk, val in rank_scores.items():
        d = abs(val - score)
        if d < best_dist:
            best_dist = d
            best_rank = rk
    return best_rank


def evaluate_rule_engine_roll(
    rule_engine: Dict[str, Any],
    user_text: str,
    chat_messages: List[Dict[str, Any]],
    active_state: Optional[Dict[str, Any]] = None,
    chat_variables: Optional[Dict[str, Any]] = None,
    *,
    forced_roll: Optional[int] = None,
    forced_u: Optional[float] = None,
    ignore_history_gate: bool = False,
) -> Optional[Dict[str, Any]]:
    """Evaluate a player turn using the customizable `rule_engine` formulas."""
    re_cfg = normalize_rule_engine(rule_engine)
    if not re_cfg.get("enabled") or re_cfg.get("judgment_enabled") is False:
        return None

    ctx = extract_rule_context(re_cfg, chat_messages, active_state, chat_variables)
    has_history = bool(chat_messages)
    decision = detect_rule_decision(
        re_cfg,
        user_text,
        ctx,
        has_history=has_history,
        ignore_history_gate=ignore_history_gate,
    )
    if decision is None:
        return None

    rk_scores = {
        str(k).strip().upper(): _safe_float(v, 50.0)
        for k, v in (re_cfg.get("rank_scores") or DEFAULT_RANK_SCORES).items()
    }
    attrs = ctx["attributes"]
    p_attr = decision["primary_attr"]
    s_attr = decision["secondary_attr"]
    p_raw = attrs.get(p_attr, "B")
    p_score = float(p_raw) if isinstance(p_raw, (int, float)) else rk_scores.get(str(p_raw).strip().upper(), 62.0)
    has_secondary = bool(s_attr and s_attr in attrs)
    if has_secondary:
        s_raw = attrs[s_attr]
        s_score = float(s_raw) if isinstance(s_raw, (int, float)) else rk_scores.get(str(s_raw).strip().upper(), 62.0)
    else:
        s_score = 0.0

    # Roll dice
    dice_res = _roll_dice_from_expr(re_cfg.get("dice_expression") or "1d100", forced_roll=forced_roll)
    roll = float(dice_res["total"])

    # Build formula evaluation environment
    stage = str(ctx.get("stage") or "")
    restraint = str(ctx.get("restraint_text") or "")
    restraint_blob = f"{stage} {restraint}".lower()
    restraint_words_basic = ("被捕", "处刑", "手铐", "捆绑", "束缚", "缴械", "captured", "execution", "handcuff", "bound", "restrained", "disarm")
    restraint_words_full = ("被捕", "处刑", "手铐", "捆绑", "束缚", "缴械", "装备剥夺", "药物", "麻痹", "captured", "execution", "handcuff", "bound", "restrained", "disarm", "stripped", "sedated", "paralyzed")

    # Difficulty lookup
    diffs = re_cfg.get("difficulties") or []
    diff_name = ctx.get("game_difficulty") or re_cfg.get("default_difficulty") or "普通"
    diff_cfg = next((d for d in diffs if d.get("name") == diff_name), diffs[0] if diffs else {})
    diff_mod = _safe_float(diff_cfg.get("mod"), 0.0)

    env: Dict[str, Any] = {
        "roll": roll,
        "raw_total": float(dice_res["raw_total"]),
        "dice_min": dice_res["dice_min"],
        "dice_max": dice_res["dice_max"],
        "dice_mid": dice_res["dice_mid"],
        "primary_attr": p_attr,
        "secondary_attr": s_attr,
        "primary_score": p_score,
        "secondary_score": s_score,
        "has_secondary": has_secondary,
        "action_risk": float(decision["action_risk"]),
        "action_text": decision["resolved_text"],
        "stage": stage,
        "restraint_text": restraint,
        "faction": ctx.get("faction") or "swat",
        "play_mode": ctx.get("play_mode") or "guard_infiltrate",
        "role_specialty": ctx.get("role_specialty") or "",
        "equipment_text": ctx.get("equipment_text") or "",
        "equip_and_specialty": f"{ctx.get('equipment_text', '')}\n{ctx.get('role_specialty', '')}",
        "is_restrained_basic": any(w in restraint_blob for w in restraint_words_basic),
        "is_restrained": any(w in restraint_blob for w in restraint_words_full),
        "game_difficulty": diff_name,
        "diff_mod": diff_mod,
        "diff_crit_s_delta": _safe_float(diff_cfg.get("crit_s_delta"), 0.0),
        "diff_crit_f_scale": _safe_float(diff_cfg.get("crit_f_scale"), 1.0),
        "diff_min_prob": max(0.0, min(1.0, _safe_float(diff_cfg.get("min_prob"), 0.04))),
        "diff_max_prob": max(0.0, min(1.0, _safe_float(diff_cfg.get("max_prob"), 0.96))),
        "hp": float(ctx.get("hp", 100.0)),
        "mp": float(ctx.get("mp", 100.0)),
        "corruption": float(ctx.get("corruption", 0.0)),
        "sanity": float(ctx.get("sanity", 100.0)),
        "san": float(ctx.get("sanity", 100.0)),
    }
    for k, v in attrs.items():
        env[k] = v
        if not isinstance(v, (int, float)):
            env[f"{k}_score"] = rk_scores.get(str(v).strip().upper(), 62.0)
    for rk, rinfo in (ctx.get("resources") or {}).items():
        env[rk] = float(rinfo.get("current", 0.0))
        env[f"max_{rk}"] = float(rinfo.get("max", 100.0))
    for dm in re_cfg.get("action_domains") or []:
        ak = str(dm.get("attr") or "").strip()
        if ak and ak not in env:
            env[ak] = "B"

    state_stats = ctx.get("resources") or {}

    # Evaluate custom modifiers
    scene_mod = 0.0
    factors: List[str] = []
    fired_groups = set()
    mod_errors: List[str] = []

    for mod_item in re_cfg.get("modifiers") or []:
        if not mod_item.get("enabled", True):
            continue
        grp = str(mod_item.get("exclusive_group") or "").strip()
        if grp and grp in fired_groups:
            continue
        cond_expr = str(mod_item.get("condition") or "True").strip()
        delta_expr = str(mod_item.get("delta") or "0").strip()
        try:
            matched = bool(eval_math_formula(cond_expr, env, rank_scores=rk_scores, state_stats=state_stats))
        except Exception as exc:
            mod_errors.append(f"{mod_item.get('name')}: condition -> {exc}")
            continue
        if not matched:
            continue
        if grp:
            fired_groups.add(grp)
        try:
            delta_val = _safe_float(eval_math_formula(delta_expr, env, rank_scores=rk_scores, state_stats=state_stats), 0.0)
        except Exception as exc:
            mod_errors.append(f"{mod_item.get('name')}: delta -> {exc}")
            continue
        if delta_val != 0.0:
            scene_mod += delta_val
            d_int = int(round(delta_val))
            d_str = f"{d_int:+d}" if d_int >= 0 else f"{d_int}"
            factors.append(f"{mod_item.get('name', '修正')} {d_str}")

    s_min = _safe_float(re_cfg.get("scene_mod_min"), -35.0)
    s_max = _safe_float(re_cfg.get("scene_mod_max"), 30.0)
    scene_mod = max(s_min, min(s_max, scene_mod))
    if diff_mod != 0:
        lbl_diff = "Diff" if diff_name.isascii() else "难度"
        factors.append(f"{lbl_diff}[{diff_name}] {int(round(diff_mod)):+d}")

    env["scene_mod"] = scene_mod

    # Evaluate core formulas sequentially
    formulas = re_cfg.get("formulas") or {}
    formula_errors: Dict[str, str] = {}

    def _eval_stage(name: str, default_val: float) -> float:
        expr = str(formulas.get(name) or "").strip()
        if not expr:
            return default_val
        try:
            val = _safe_float(eval_math_formula(expr, env, rank_scores=rk_scores, state_stats=state_stats), default_val)
            return val
        except Exception as exc:
            formula_errors[name] = str(exc)
            return default_val

    ability_score = round(_eval_stage("ability_score", p_score), 1)
    env["ability_score"] = ability_score

    advantage = _eval_stage("advantage", 0.0)
    env["advantage"] = advantage

    success_prob = max(0.0, min(1.0, _eval_stage("success_prob", 0.5)))
    env["success_prob"] = success_prob
    env["fail_prob"] = 1.0 - success_prob

    p_crit_success = max(0.0, min(success_prob, _eval_stage("crit_success_prob", success_prob * 0.06)))
    p_crit_fail = max(0.0, min(1.0 - success_prob, _eval_stage("crit_fail_prob", (1.0 - success_prob) * 0.06)))
    p_fail = (1.0 - success_prob) - p_crit_fail

    u = (secrets.randbelow(10000) / 10000.0) if forced_u is None else max(0.0, min(0.999999, float(forced_u)))
    if u < p_crit_success:
        tier, success = "crit_success", True
    elif u < success_prob:
        tier, success = "success", True
    elif u < success_prob + p_fail:
        tier, success = "fail", False
    else:
        tier, success = "crit_fail", False

    directive_cfg = re_cfg.get("directive") or {}
    tier_labels = directive_cfg.get("tier_labels") or {
        "crit_success": "大成功",
        "success": "成功",
        "fail": "失败",
        "crit_fail": "大失败",
    }
    tier_label = str(tier_labels.get(tier) or tier)

    is_swat2_tpl = re_cfg.get("template_id") == "swat2_standard"
    ruleset_tag = "swat2_prob" if is_swat2_tpl else "formula_engine"

    return {
        "expression": dice_res["expression"],
        "ruleset": ruleset_tag,
        "skill": decision["skill"],
        "rolls": dice_res["rolls"],
        "kept": dice_res["kept"],
        "modifier": int(round(scene_mod + diff_mod)),
        "raw_total": dice_res["raw_total"],
        "total": dice_res["total"],
        "difficulty": None,
        "game_difficulty": diff_name,
        "difficulty_mod": int(round(diff_mod)),
        "primary_attr": p_attr,
        "primary_rank": str(p_raw),
        "secondary_attr": s_attr,
        "ability_score": ability_score,
        "ability_rank": _score_to_rank_label(ability_score, rk_scores),
        "scene_mod": int(round(scene_mod)),
        "action_risk": int(round(decision["action_risk"])),
        "success_prob": round(success_prob * 100.0, 1),
        "crit_success_prob": round(p_crit_success * 100.0, 1),
        "crit_fail_prob": round(p_crit_fail * 100.0, 1),
        "factors": factors,
        "success": success,
        "tier": tier,
        "tier_label": tier_label,
        "hidden": bool(directive_cfg.get("hidden", True)),
        "silent_prose": bool(directive_cfg.get("silent_prose", True)),
        "formula_trace": {
            "template_id": re_cfg.get("template_id", "custom"),
            "primary_score": round(p_score, 2),
            "secondary_score": round(s_score, 2) if has_secondary else None,
            "ability_score": ability_score,
            "advantage": round(advantage, 3),
            "scene_mod": round(scene_mod, 2),
            "diff_mod": round(diff_mod, 2),
            "success_prob": round(success_prob * 100.0, 2),
            "crit_success_prob": round(p_crit_success * 100.0, 2),
            "crit_fail_prob": round(p_crit_fail * 100.0, 2),
            "mod_errors": mod_errors,
            "formula_errors": formula_errors,
        },
    }


def format_rule_engine_directive(
    roll: Dict[str, Any],
    rule_engine: Optional[Dict[str, Any]] = None,
) -> str:
    """Format director directive based on `rule_engine.directive` config."""
    re_cfg = normalize_rule_engine(rule_engine) if rule_engine else build_swat2_rule_engine()
    d_cfg = re_cfg.get("directive") or {}
    tier = str(roll.get("tier") or "success")
    success = bool(roll.get("success", True))
    raw_roll = _safe_int(roll.get("raw_total"), 50)
    ability_score = float(roll.get("ability_score") or 60.0)
    p_attr = str(roll.get("primary_attr") or "综合能力")
    scene_mod = float(roll.get("scene_mod") or 0.0)
    diff = str(roll.get("game_difficulty") or "普通")

    header = str(d_cfg.get("header") or "【后台剧情裁定（严格锁定，仅作导演指令）】").strip()
    anti_meta = str(
        d_cfg.get("anti_meta_rule")
        or "【沉浸铁律】本条仅为后台导演暗线指令，严禁在正文剧情、对白、心理描写、系统面板或行动推荐中出现“骰子、点数、检定、判定、成功率、系统裁定、大成功、大失败”等任何桌游或元叙事字眼，必须完全转化为合乎逻辑的动作细节、感官描写与战局变化来自然呈现上述结果。"
    ).strip()
    is_en = header.isascii() and anti_meta.isascii()

    tier_descs = d_cfg.get("tier_descriptions") or {}
    default_outcomes = (
        {
            "crit_success": "Decisive Success (flawless execution creating extra tactical leverage or an immediate opening)",
            "success": "Clean Success (objective achieved cleanly while opponents remain reactive and alert)",
            "fail": "Setback / Failure (the attempt falters or gets countered, forcing injury, exposure, or lost ground)",
            "crit_fail": "Catastrophic Failure (fatal blunder causing severe wounds, disarmament, or immediate capture danger)",
        }
        if is_en
        else {
            "crit_success": "压倒性成功（超常发挥，达成预期并创造额外战术优势或关键破绽）",
            "success": "顺利成功（行动达成目标，但敌人仍保持警觉或留下合理后续代价）",
            "fail": "受挫失败（行动落空、受阻或暴露，必须承担受伤、被逼退或陷入劣势的后果）",
            "crit_fail": "严重溃败（致命失手，行动彻底崩盘并导致重大伤势、缴械或陷入绝境危机）",
        }
    )
    outcome_desc = str(tier_descs.get(tier) or default_outcomes.get(tier, default_outcomes["success"]))

    causal_notes: List[str] = []
    if is_en:
        if raw_roll <= 35 and success:
            causal_notes.append(f"Despite an initial snag or close call, solid {p_attr} fundamentals and battlefield positioning turned the tide.")
        elif raw_roll >= 70 and not success:
            causal_notes.append(f"Despite a promising opening, a {p_attr} gap, enemy pressure, or tactical surprise ruined the attempt at the critical moment.")
        elif success and (ability_score >= 75 or scene_mod >= 10):
            causal_notes.append(f"Strong {p_attr} alignment with current gear and timing enabled crisp execution.")
        elif not success and (ability_score <= 45 or scene_mod <= -10):
            causal_notes.append(f"Limited {p_attr}, wounds, or active restraints prevented breaking through the resistance.")

        if diff in ("Hard", "Hell", "困难", "地狱", "史诗", "极难"):
            causal_notes.append(f"At {diff} difficulty, enemies respond ruthlessly and decisively—do not grant free escapes.")
        elif diff in ("Easy", "简单"):
            causal_notes.append("At Easy difficulty, environmental openings and minor enemy lapses may naturally assist the attempt.")
        causal_line = " ".join(causal_notes) if causal_notes else "Ground the execution cleanly in current injuries, gear, and positioning."
        stat_line = (
            f"Reference: {roll.get('expression')}={roll.get('total')}, "
            f"success_prob={roll.get('success_prob')}%, tier={roll.get('tier_label')}.\n"
            if not bool(d_cfg.get("silent_prose", True))
            else ""
        )
        return (
            f"{header}\n"
            f"Objective turn outcome locked by engine: {outcome_desc}.\n"
            f"{stat_line}"
            f"Execution guidance: {causal_line}\n"
            f"{anti_meta}"
        )

    if raw_roll <= 35 and success:
        causal_notes.append(f"行动起步虽有惊险波折或短暂滞涩，但凭借扎实的{p_attr}底子与临场环境配合硬生生扳回局面。")
    elif raw_roll >= 70 and not success:
        causal_notes.append(f"起手虽一度看似顺遂，但在关键节点因自身{p_attr}短板、敌情压迫或战场意外功亏一篑。")
    elif success and (ability_score >= 75 or scene_mod >= 10):
        causal_notes.append(f"角色自身{p_attr}与当前装备、时机高度契合，行动执行得干脆利落。")
    elif not success and (ability_score <= 45 or scene_mod <= -10):
        causal_notes.append(f"受限于自身{p_attr}条件或当下负伤/受制处境，未能突破阻力。")

    if diff in ("困难", "地狱", "史诗", "极难"):
        causal_notes.append(f"当前战局处于{diff}态势，敌人反应狠辣果断，切勿给主角无代价白嫖的机会。")
    elif diff == "简单":
        causal_notes.append("当前战局容错相对宽松，可合理体现敌方破绽或环境助力。")

    causal_line = " ".join(causal_notes) if causal_notes else "请紧扣角色当前伤势、装备、敌我态势合理推演过程细节。"

    silent = bool(d_cfg.get("silent_prose", True))
    if not silent:
        stat_line = (
            f"参考参数：{roll.get('expression')}={roll.get('total')}，"
            f"综合成功率={roll.get('success_prob')}%，结果={roll.get('tier_label')}。\n"
        )
    else:
        stat_line = ""

    return (
        f"{header}\n"
        f"本回合核心行动结果已由引擎客观锁定：{outcome_desc}。\n"
        f"{stat_line}"
        f"推演契合提示：{causal_line}\n"
        f"{anti_meta}"
    )


# ==================== Live Validation & Dry-Run Tester ====================

def validate_and_test_rule_engine(
    rule_engine_raw: Optional[Dict[str, Any]],
    test_input: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Validate all formulas inside `rule_engine` and run a full dry-run stat + roll test."""
    re_cfg = normalize_rule_engine(rule_engine_raw)
    errors: List[Dict[str, str]] = []

    # Validate stat formulas
    for sd in re_cfg.get("stats") or []:
        k = str(sd.get("key") or "")
        for field in ("initial", "min", "max", "formula"):
            expr = str(sd.get(field) or "").strip()
            if not expr:
                continue
            # Allow rank literals like "A+" or "B" in attribute initial
            if field == "initial" and sd.get("kind") == "attribute" and expr.upper() in (re_cfg.get("rank_scores") or {}):
                continue
            err = validate_formula(expr, allow_empty=True)
            if err:
                errors.append({"scope": f"stat:{k}.{field}", "message": err})

    # Validate modifier formulas
    for m in re_cfg.get("modifiers") or []:
        name = str(m.get("name") or m.get("id") or "modifier")
        for field in ("condition", "delta"):
            err = validate_formula(m.get(field), allow_empty=False)
            if err:
                errors.append({"scope": f"modifier:{name}.{field}", "message": err})

    # Validate core formulas
    for fname, fexpr in (re_cfg.get("formulas") or {}).items():
        err = validate_formula(fexpr, allow_empty=False)
        if err:
            errors.append({"scope": f"formula:{fname}", "message": err})

    ti = test_input or {}
    seed_state = _make_blank_state(ti.get("state") if isinstance(ti.get("state"), dict) else {})

    # Apply ad-hoc attribute/resource overrides from tester inputs
    if isinstance(ti.get("attributes"), dict):
        seed_state["attributes"].update(ti["attributes"])
    if isinstance(ti.get("resources"), dict):
        res_map = {str(r.get("key")): dict(r) for r in seed_state["resources"] if isinstance(r, dict) and r.get("key")}
        for rk, rv in ti["resources"].items():
            if isinstance(rv, dict):
                res_map[rk] = {"key": rk, "label": rv.get("label", rk), "current": _safe_float(rv.get("current"), 0), "max": _safe_float(rv.get("max"), 100)}
            else:
                prev_mx = res_map.get(rk, {}).get("max", 100)
                res_map[rk] = {"key": rk, "label": res_map.get(rk, {}).get("label", rk), "current": _safe_float(rv, 0), "max": prev_mx}
        seed_state["resources"] = list(res_map.values())

    stage = str(ti.get("stage") or "交战阶段").strip()
    if stage and not seed_state["scene"].get("condition"):
        seed_state["scene"]["condition"] = stage

    computed_state, stat_trace = apply_rule_engine_stats_to_state(seed_state, re_cfg, is_init=True)
    for tr in stat_trace:
        if tr.get("error"):
            errors.append({"scope": f"eval_stat:{tr.get('key')}", "message": str(tr["error"])})

    action_text = str(ti.get("action_text") or "狙击远程精准点射敌方哨兵").strip()
    forced_roll = _safe_int(ti["forced_roll"], 55) if ti.get("forced_roll") is not None else None
    forced_u = _safe_float(ti["forced_u"], 0.4) if ti.get("forced_u") is not None else None
    diff_override = str(ti.get("difficulty") or re_cfg.get("default_difficulty") or "普通").strip()

    attr_line = " | ".join(f"**[{k}]** {v}" for k, v in (computed_state.get("attributes") or {}).items())
    synthetic_opening = (
        f"**【玩家视角：测试角色】**\n"
        f"- **定位**：{ti.get('role_specialty') or '通用'}\n"
        f"- **属性**：{attr_line}\n"
        f"- **装备**：{ti.get('equipment_text') or '标准装备'}\n"
        f"- **游戏难度**：{diff_override}\n"
        f"开场白：进入【{stage}】"
    )
    synthetic_panel = (
        "<details open><summary>系统面板</summary>\n"
        f"> **当前阶段：** 【{stage}】\n"
        f"> **当前暴露/拘束状态：** {ti.get('restraint_text') or '无'}\n"
        "</details>"
    )
    synthetic_msgs = [
        {"id": "t_u1", "role": "user", "content": synthetic_opening, "prompt_content": synthetic_opening},
        {"id": "t_a1", "role": "assistant", "content": synthetic_panel, "prompt_content": synthetic_panel},
    ]

    # Temporarily force judgment on during tester even if card currently disabled? Respect enabled unless test_force_enable=True
    eval_cfg = dict(re_cfg)
    if ti.get("force_enable"):
        eval_cfg["enabled"] = True
        eval_cfg["judgment_enabled"] = True

    roll_res = evaluate_rule_engine_roll(
        eval_cfg,
        action_text,
        synthetic_msgs,
        computed_state,
        {"game_difficulty": diff_override},
        forced_roll=forced_roll,
        forced_u=forced_u,
        ignore_history_gate=True,
    )

    directive_preview = format_rule_engine_directive(roll_res, eval_cfg) if roll_res else ""
    if roll_res and isinstance(roll_res.get("formula_trace"), dict):
        ft = roll_res["formula_trace"]
        for me in ft.get("mod_errors") or []:
            errors.append({"scope": "modifier_eval", "message": str(me)})
        for fk, fe in (ft.get("formula_errors") or {}).items():
            errors.append({"scope": f"formula_eval:{fk}", "message": str(fe)})

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "computed_state": computed_state,
        "stat_trace": stat_trace,
        "triggered": roll_res is not None,
        "roll_result": roll_res,
        "directive_preview": directive_preview,
    }
