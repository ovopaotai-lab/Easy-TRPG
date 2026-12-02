# -*- coding: utf-8 -*-
"""Deterministic TRPG GameState machine with <state_patch> & legacy <status> fallback."""
from __future__ import annotations

import copy
import json
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from backend.config import safe_int

logger = logging.getLogger("easy_trpg.state")

GameState = Dict[str, Any]

_STATE_PATCH_RE = re.compile(r"<state_patch>\s*([\s\S]*?)\s*</state_patch>", re.IGNORECASE)
_STATUS_TAG_RE = re.compile(r"<status(?:\s+[^>]*)?>([\s\S]*?)</status>|＜status＞([\s\S]*?)＜/status＞", re.IGNORECASE)


def empty_game_state(initial: Optional[Dict[str, Any]] = None) -> GameState:
    base: GameState = {
        "resources": [],
        "attributes": {},
        "equipment": {},
        "inventory": [],
        "npcs": [],
        "quests": [],
        "clocks": [],
        "scene": {"time": "", "location": "", "condition": ""},
    }
    if isinstance(initial, dict):
        for k in base:
            if k in initial and initial[k] is not None:
                base[k] = copy.deepcopy(initial[k])
    return base


def extract_state_patch_json(text: str) -> Optional[Dict[str, Any]]:
    if not text:
        return None
    m = _STATE_PATCH_RE.search(text)
    if not m:
        return None
    raw = m.group(1).strip()
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.I).strip()
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError as exc:
        logger.debug("Invalid <state_patch> JSON ignored: %s", exc)
        return None


def strip_state_patch_tags(text: str) -> str:
    return _STATE_PATCH_RE.sub("", text or "").strip()


def apply_state_patch(prev_state: Optional[GameState], patch: Optional[Dict[str, Any]]) -> GameState:
    """Apply deterministic atomic operations onto a cloned GameState."""
    st = empty_game_state(prev_state)
    if not patch or not isinstance(patch, dict):
        return st

    # 1. Resources delta / set (supports dict {"hp": -10} or list)
    res_list: List[Dict[str, Any]] = list(st.get("resources") or [])
    res_by_key = {str(r.get("key") or r.get("label")): r for r in res_list if isinstance(r, dict)}

    for key, delta in (patch.get("resources_delta") or {}).items() if isinstance(patch.get("resources_delta"), dict) else []:
        r = res_by_key.get(str(key))
        if r is None:
            r = {"key": str(key), "label": str(key), "current": 100, "max": 100}
            res_list.append(r)
            res_by_key[str(key)] = r
        new_val = safe_int(r.get("current"), 0) + safe_int(delta, 0)
        mx = safe_int(r.get("max"), 0)
        if mx > 0:
            new_val = max(0, min(mx, new_val))
        else:
            new_val = max(0, new_val)
        r["current"] = new_val

    for key, val in (patch.get("resources_set") or {}).items() if isinstance(patch.get("resources_set"), dict) else []:
        r = res_by_key.get(str(key))
        if r is None:
            r = {"key": str(key), "label": str(key), "current": 0, "max": 100}
            res_list.append(r)
            res_by_key[str(key)] = r
        if isinstance(val, dict):
            if "current" in val:
                r["current"] = safe_int(val["current"], r.get("current", 0))
            if "max" in val:
                r["max"] = safe_int(val["max"], r.get("max", 100))
            if "label" in val:
                r["label"] = str(val["label"])
        else:
            r["current"] = safe_int(val, r.get("current", 0))
    st["resources"] = res_list

    # 2. Attributes
    attrs = dict(st.get("attributes") or {})
    if isinstance(patch.get("attrs_set"), dict):
        for k, v in patch["attrs_set"].items():
            attrs[str(k)] = v
    st["attributes"] = attrs

    # 3. Equipment
    equip = dict(st.get("equipment") or {})
    if isinstance(patch.get("equip"), dict):
        for slot, item_info in patch["equip"].items():
            if isinstance(item_info, dict):
                equip[str(slot)] = {"name": str(item_info.get("name") or ""), "desc": str(item_info.get("desc") or "")}
            else:
                equip[str(slot)] = {"name": str(item_info), "desc": ""}
    for slot in (patch.get("unequip") or []) if isinstance(patch.get("unequip"), list) else []:
        equip.pop(str(slot), None)
    st["equipment"] = equip

    # 4. Inventory
    inv: List[Dict[str, Any]] = [dict(x) for x in (st.get("inventory") or []) if isinstance(x, dict)]
    inv_map = {str(x.get("name")): x for x in inv if x.get("name")}
    for add_item in (patch.get("inv_add") or []) if isinstance(patch.get("inv_add"), list) else []:
        if isinstance(add_item, str):
            add_item = {"name": add_item, "qty": 1, "desc": ""}
        if not isinstance(add_item, dict) or not add_item.get("name"):
            continue
        nm = str(add_item["name"]).strip()
        qty = max(1, safe_int(add_item.get("qty"), 1))
        if nm in inv_map:
            inv_map[nm]["qty"] = safe_int(inv_map[nm].get("qty"), 0) + qty
            if add_item.get("desc"):
                inv_map[nm]["desc"] = str(add_item["desc"])
        else:
            entry = {"name": nm, "qty": qty, "desc": str(add_item.get("desc") or "")}
            inv.append(entry)
            inv_map[nm] = entry

    for rem_item in (patch.get("inv_remove") or []) if isinstance(patch.get("inv_remove"), list) else []:
        if isinstance(rem_item, str):
            rem_name, rem_qty = rem_item.strip(), 1
        elif isinstance(rem_item, dict):
            rem_name = str(rem_item.get("name") or "").strip()
            rem_qty = max(1, safe_int(rem_item.get("qty"), 1))
        else:
            continue
        if rem_name in inv_map:
            inv_map[rem_name]["qty"] = safe_int(inv_map[rem_name].get("qty"), 1) - rem_qty
    st["inventory"] = [x for x in inv if safe_int(x.get("qty"), 0) > 0]

    # 5. NPCs
    npcs = [dict(x) for x in (st.get("npcs") or []) if isinstance(x, dict)]
    npc_map = {str(n.get("name")): n for n in npcs if n.get("name")}
    for nup in (patch.get("npc_upsert") or []) if isinstance(patch.get("npc_upsert"), list) else []:
        if not isinstance(nup, dict) or not nup.get("name"):
            continue
        nm = str(nup["name"]).strip()
        if nm in npc_map:
            if "affinity_delta" in nup:
                npc_map[nm]["affinity"] = max(0, min(100, safe_int(npc_map[nm].get("affinity"), 50) + safe_int(nup["affinity_delta"], 0)))
            for fld in ("relation", "status", "mood", "notes", "affinity"):
                if fld in nup:
                    npc_map[nm][fld] = nup[fld]
        else:
            entry = {
                "name": nm,
                "affinity": safe_int(nup.get("affinity"), 50),
                "relation": str(nup.get("relation") or "中立"),
                "status": str(nup.get("status") or ""),
                "mood": str(nup.get("mood") or ""),
                "notes": str(nup.get("notes") or ""),
            }
            npcs.append(entry)
            npc_map[nm] = entry
    st["npcs"] = npcs

    # 6. Quests
    quests = [dict(x) for x in (st.get("quests") or []) if isinstance(x, dict)]
    q_map = {str(q.get("title")): q for q in quests if q.get("title")}
    for qup in (patch.get("quest_upsert") or []) if isinstance(patch.get("quest_upsert"), list) else []:
        if not isinstance(qup, dict) or not qup.get("title"):
            continue
        qt = str(qup["title"]).strip()
        if qt in q_map:
            q_map[qt].update(qup)
        else:
            nq = {"title": qt, "status": str(qup.get("status") or "进行中"), "progress": str(qup.get("progress") or "")}
            quests.append(nq)
            q_map[qt] = nq
    st["quests"] = quests

    # 7. Clocks (PbtA / Blades in the Dark progress/threat clocks)
    clocks = [dict(x) for x in (st.get("clocks") or []) if isinstance(x, dict)]
    clk_map = {str(c.get("name")): c for c in clocks if c.get("name")}
    for c_name, delta in (patch.get("clock_delta") or {}).items() if isinstance(patch.get("clock_delta"), dict) else []:
        c = clk_map.get(str(c_name))
        if c is None:
            c = {"name": str(c_name), "current": 0, "max": 6, "kind": "threat"}
            clocks.append(c)
            clk_map[str(c_name)] = c
        c["current"] = max(0, min(safe_int(c.get("max"), 6), safe_int(c.get("current"), 0) + safe_int(delta, 0)))
    st["clocks"] = clocks

    # 8. Scene
    scene = dict(st.get("scene") or {"time": "", "location": "", "condition": ""})
    if isinstance(patch.get("scene_set"), dict):
        for k, v in patch["scene_set"].items():
            scene[str(k)] = str(v)
    st["scene"] = scene

    return st


def parse_legacy_status_into_state(prev_state: Optional[GameState], ai_text: str) -> Optional[GameState]:
    """Backwards-compat parser: extract <status>[栏位]...</status> into structured GameState."""
    m = _STATUS_TAG_RE.search(ai_text or "")
    if not m:
        return None
    body = (m.group(1) or m.group(2) or "").strip()
    if not body:
        return None

    st = empty_game_state(prev_state)
    section = ""
    new_resources: List[Dict[str, Any]] = []
    new_equip: Dict[str, Any] = {}
    new_inv: List[Dict[str, Any]] = []
    new_npcs: List[Dict[str, Any]] = []
    cur_npc: Optional[Dict[str, Any]] = None

    for raw_line in body.splitlines():
        ln = raw_line.strip()
        if not ln:
            continue
        sec_m = re.match(r"^\[([^\]]+)\]$", ln)
        if sec_m:
            section = sec_m.group(1).strip()
            continue

        if "物品" in section or "背包" in section:
            if "暂无" in ln:
                continue
            im = re.match(r"^(.+?)(?:\(([^)]*)\))?\s*[x×]\s*(\d+)$", ln, re.I)
            if im:
                qty = int(im.group(3))
                if qty > 0:
                    new_inv.append({"name": im.group(1).strip(), "desc": (im.group(2) or "").strip(), "qty": qty})
            else:
                new_inv.append({"name": ln, "desc": "", "qty": 1})
            continue

        if ":" in ln or "：" in ln:
            k, v = re.split(r"[:：]", ln, maxsplit=1)
            k, v = k.strip(), v.strip()
            if "装备" in section:
                if v and v not in ("无", "暂无"):
                    new_equip[k] = {"name": v, "desc": ""}
            elif "角色" in section or "关系" in section:
                if k in ("角色", "姓名", "人物"):
                    cur_npc = {"name": v, "affinity": 50, "relation": "", "status": "", "mood": "", "notes": ""}
                    new_npcs.append(cur_npc)
                elif cur_npc is not None:
                    if k in ("好感", "好感度"):
                        num_m = re.search(r"(\d+)", v)
                        if num_m:
                            cur_npc["affinity"] = int(num_m.group(1))
                    elif k in ("态度", "关系"):
                        cur_npc["relation"] = v
                    elif k in ("动态", "状态"):
                        cur_npc["status"] = v
                    else:
                        cur_npc["notes"] = f"{k}: {v}"
            else:
                frac = re.match(r"^(\d+)\s*/\s*(\d+)", v)
                if frac:
                    new_resources.append({"key": k, "label": k, "current": int(frac.group(1)), "max": int(frac.group(2))})
                else:
                    st["attributes"][k] = v

    if new_resources:
        st["resources"] = new_resources
    if new_equip:
        st["equipment"] = new_equip
    if "物品" in section or new_inv:
        st["inventory"] = new_inv
    if new_npcs:
        st["npcs"] = new_npcs
    return st


def _extract_details_section(text: str, title: str) -> str:
    m = re.search(
        rf"<details[^>]*>\s*<summary>\s*{re.escape(title)}\s*</summary>([\s\S]*?)</details>",
        text or "",
        re.IGNORECASE,
    )
    return m.group(1).strip() if m else ""


def _clean_md_value(raw: str) -> str:
    s = re.sub(r"<!--[\s\S]*?-->", "", raw or "").strip()
    s = re.sub(r"</?span[^>]*>", "", s, flags=re.I).strip()
    s = re.sub(r"^[*_`~\s]+|[*_`~\s]+$", "", s).strip()
    if not s or (s.startswith("{") and s.endswith("}")):
        return ""
    return s


def parse_terminal_details_into_state(prev_state: Optional[GameState], ai_text: str) -> Optional[GameState]:
    """Extract structured GameState from <details><summary>SYSTEM TERMINAL / 主角信息|Protagonist Info / NPC信息|NPC Info / 系统面板|System Panel</summary>."""
    txt = ai_text or ""
    if not re.search(r"<summary>\s*(?:系统面板|主角信息|System Panel|Protagonist Info)\s*</summary>", txt, re.IGNORECASE):
        return None

    st = empty_game_state(prev_state)
    protag_sec = _extract_details_section(txt, "主角信息") or _extract_details_section(txt, "Protagonist Info")
    npc_sec = _extract_details_section(txt, "NPC信息") or _extract_details_section(txt, "NPC Info")
    panel_sec = _extract_details_section(txt, "系统面板") or _extract_details_section(txt, "System Panel")

    # 1. Scene from terminal header { time | location } and panel_sec
    scene = dict(st.get("scene") or {"time": "", "location": "", "condition": ""})
    hdr_m = re.search(r"<summary>\s*SYSTEM TERMINAL\s*</summary>\s*([^\n]+)", txt, re.IGNORECASE)
    if hdr_m:
        hdr_line = hdr_m.group(1).strip().strip("{}").strip()
        if "|" in hdr_line:
            t_part, loc_part = [p.strip() for p in hdr_line.split("|", 1)]
            if _clean_md_value(t_part):
                scene["time"] = _clean_md_value(t_part)
            if _clean_md_value(loc_part):
                scene["location"] = _clean_md_value(loc_part)

    stage_val = ""
    restraint_val = ""
    if panel_sec:
        m_stage = re.search(r"\*{0,2}(?:当前阶段|Current Phase)[：:]\*{0,2}\s*([^\n]+)", panel_sec, re.IGNORECASE)
        if m_stage:
            stage_val = _clean_md_value(m_stage.group(1))
        m_time = re.search(r"\*{0,2}(?:时间|Time)[：:]\*{0,2}\s*([^\n]+)", panel_sec, re.IGNORECASE)
        if m_time and _clean_md_value(m_time.group(1)):
            scene["time"] = _clean_md_value(m_time.group(1))
        m_rest = re.search(r"\*{0,2}(?:当前暴露/拘束状态|Exposure / Restraint Status)[：:]\*{0,2}\s*([^\n]+)", panel_sec, re.IGNORECASE)
        if m_rest:
            restraint_val = _clean_md_value(m_rest.group(1))
    cond_parts = [p for p in (stage_val, restraint_val) if p]
    if cond_parts:
        scene["condition"] = " · ".join(cond_parts)
    st["scene"] = scene

    # 2. Resources (HP / Corruption / Sanity)
    res_map: Dict[str, Dict[str, Any]] = {}
    res_order: List[str] = []
    for r in st.get("resources") or []:
        if isinstance(r, dict) and (r.get("key") or r.get("label")):
            rk = str(r.get("key") or r.get("label"))
            res_map[rk] = dict(r)
            res_order.append(rk)

    def _upsert_res(key: str, label: str, cur: int, mx: int) -> None:
        if key not in res_map:
            res_order.append(key)
        res_map[key] = {"key": key, "label": label, "current": cur, "max": mx}

    if protag_sec:
        m_hp = re.search(r"HP[：:]\*{0,2}\s*(\d+)\s*/\s*(\d+)", protag_sec, re.IGNORECASE)
        if m_hp:
            hp_lbl = "HP" if "Protagonist" in txt else "健康值"
            _upsert_res("hp", hp_lbl, int(m_hp.group(1)), int(m_hp.group(2)))

    if panel_sec:
        m_corr = re.search(r"(?:恶堕/屈服度|恶堕值?|Corruption(?:\s*/\s*Submission)?)[：:\s]*(\d+)\s*/\s*(\d+)", panel_sec, re.IGNORECASE)
        if m_corr:
            c_lbl = "Corruption" if "Corruption" in panel_sec else "恶堕/屈服度"
            _upsert_res("corruption", c_lbl, int(m_corr.group(1)), int(m_corr.group(2)))
        m_san = re.search(r"(?:理智/抗性|理智值?|Sanity(?:\s*/\s*Resistance)?)[：:\s]*(\d+)\s*/\s*(\d+)", panel_sec, re.IGNORECASE)
        if m_san:
            s_lbl = "Sanity" if "Sanity" in panel_sec else "理智/抗性"
            _upsert_res("sanity", s_lbl, int(m_san.group(1)), int(m_san.group(2)))

        # Attributes: 力量B / 敏捷B / 智力A / 意志B or STR C / AGI A / INT A / WIL C
        m_attr = re.search(
            r"力量\s*([SABCDE][+-]?)\s*/\s*敏捷\s*([SABCDE][+-]?)\s*/\s*智力\s*([SABCDE][+-]?)\s*/\s*意志\s*([SABCDE][+-]?)",
            panel_sec,
            re.IGNORECASE,
        )
        m_attr_en = re.search(
            r"STR\s*([SABCDE][+-]?)\s*/\s*AGI\s*([SABCDE][+-]?)\s*/\s*INT\s*([SABCDE][+-]?)\s*/\s*WIL\s*([SABCDE][+-]?)",
            panel_sec,
            re.IGNORECASE,
        )
        if m_attr:
            st["attributes"] = {
                "力量": m_attr.group(1).upper(),
                "敏捷": m_attr.group(2).upper(),
                "智力": m_attr.group(3).upper(),
                "意志": m_attr.group(4).upper(),
            }
        elif m_attr_en:
            st["attributes"] = {
                "STR": m_attr_en.group(1).upper(),
                "AGI": m_attr_en.group(2).upper(),
                "INT": m_attr_en.group(3).upper(),
                "WIL": m_attr_en.group(4).upper(),
            }

        # Quests: - [✓] / - [ ] / - [!]
        quests: List[Dict[str, str]] = []
        is_en_panel = "Objectives" in panel_sec or "Current Phase" in panel_sec
        for qm in re.finditer(r"^\s*>?\s*[-*]\s*\[(✓|√|x|X|\s|!)\]\s*(.+)$", panel_sec, re.MULTILINE):
            mark = qm.group(1).strip()
            raw_q = re.sub(r"~~", "", qm.group(2)).strip()
            raw_q = re.sub(r"^\*{0,2}(?:【可接取/新触发】|\[Triggered\])\*{0,2}\s*", "", raw_q, flags=re.IGNORECASE).strip()
            clean_q = _clean_md_value(raw_q)
            if not clean_q:
                continue
            if is_en_panel:
                status = "Done" if mark in ("✓", "√", "x", "X") else ("Urgent" if mark == "!" else "Active")
            else:
                status = "已完成" if mark in ("✓", "√", "x", "X") else ("可接取" if mark == "!" else "进行中")
            quests.append({"title": clean_q, "status": status, "progress": status})
        if quests:
            st["quests"] = quests

    if res_order:
        st["resources"] = [res_map[k] for k in res_order]

    # 3. Equipment & Inventory from 主角信息 / Protagonist Info
    if protag_sec:
        equip: Dict[str, Any] = {}
        slots = (
            "主武器", "副武器", "头部", "面部", "上身", "下身", "身体", "内衣", "手部", "脚部", "其他",
            "Primary Weapon", "Secondary Weapon", "Head", "Face", "Upper Body", "Lower Body", "Armor", "Underwear", "Hands", "Boots", "Accessories",
        )
        for slot in slots:
            em = re.search(rf"^\s*\*\*{re.escape(slot)}[：:]\*\*\s*(.+)$", protag_sec, re.MULTILINE | re.IGNORECASE)
            if em:
                val = _clean_md_value(em.group(1))
                if val and val not in ("无", "暂无", "空", "None", "N/A", "-"):
                    equip[slot] = {"name": val, "desc": ""}
        if equip:
            st["equipment"] = equip

        im = re.search(r"^\s*\*\*(?:随身物品|Carried Items)[：:]\*\*\s*(.+)$", protag_sec, re.MULTILINE | re.IGNORECASE)
        if im:
            inv_raw = _clean_md_value(im.group(1))
            if inv_raw and inv_raw not in ("无", "暂无", "空", "None", "N/A", "-"):
                items = [x.strip() for x in re.split(r"[、,，;；]+", inv_raw) if x.strip()]
                parsed_inv: List[Dict[str, Any]] = []
                for it in items:
                    qm = re.match(r"^(.+?)\s*[x×]\s*(\d+)$", it, re.I)
                    if qm:
                        parsed_inv.append({"name": qm.group(1).strip(), "qty": int(qm.group(2)), "desc": ""})
                    else:
                        parsed_inv.append({"name": it, "qty": 1, "desc": ""})
                if parsed_inv:
                    st["inventory"] = parsed_inv

    # 4. NPCs from NPC信息 / NPC Info
    if npc_sec:
        clean_npc_sec = re.sub(r"<!--[\s\S]*?-->", "", npc_sec).strip()
        blocks = [b.strip() for b in re.split(r"\n\s*-{3,}\s*\n", clean_npc_sec) if b.strip()]
        npcs: List[Dict[str, Any]] = []
        for blk in blocks:
            nm_m = re.search(r"\*{0,2}(?:姓名|Name)[：:]\*{0,2}\s*([^\n]+)", blk, re.IGNORECASE)
            if not nm_m:
                continue
            name = _clean_md_value(nm_m.group(1))
            if not name:
                continue
            id_m = re.search(r"\*{0,2}(?:身份|Affiliation)[：:]\*{0,2}\s*([^\n]+)", blk, re.IGNORECASE)
            rel_m = re.search(r"\*{0,2}(?:关系概述|Relation)[：:]\*{0,2}\s*([^\n]+)", blk, re.IGNORECASE)
            st_m = re.search(r"\*{0,2}(?:状态|Condition)[：:]\*{0,2}\s*([^\n]+)", blk, re.IGNORECASE)
            hp_m = re.search(r"HP[：:]\*{0,2}\s*([^\n]+)", blk, re.IGNORECASE)
            relation = _clean_md_value(rel_m.group(1)) if rel_m else (_clean_md_value(id_m.group(1)) if id_m else "Present")
            status_parts = [_clean_md_value(st_m.group(1)) if st_m else "", f"HP {_clean_md_value(hp_m.group(1))}" if hp_m and _clean_md_value(hp_m.group(1)) else ""]
            npcs.append(
                {
                    "name": name,
                    "affinity": 20 if any(k in relation.lower() for k in ("敌", "反派", "劫匪", "头目", "hostile", "enemy", "villain", "boss")) else 50,
                    "relation": relation or "Unknown",
                    "status": " · ".join(p for p in status_parts if p),
                    "mood": "",
                }
            )
        if npcs:
            st["npcs"] = npcs

    return st


def apply_ai_output_to_state(prev_state: Optional[GameState], ai_text: str) -> Tuple[GameState, Optional[Dict[str, Any]]]:
    patch = extract_state_patch_json(ai_text)
    if patch is not None:
        return apply_state_patch(prev_state, patch), patch
    legacy = parse_legacy_status_into_state(prev_state, ai_text)
    if legacy is not None:
        return legacy, None
    terminal = parse_terminal_details_into_state(prev_state, ai_text)
    if terminal is not None:
        return terminal, None
    return empty_game_state(prev_state), None


def format_compact_state_for_prompt(state: Optional[GameState], lang: str = "zh-CN") -> str:
    if not state:
        return ""
    is_en = str(lang or "").lower().startswith("en")
    lines: List[str] = []
    res = [f"{r.get('label', r.get('key'))}: {r.get('current')}/{r.get('max')}" for r in (state.get("resources") or []) if isinstance(r, dict)]
    if res:
        lines.append(("Resources: " if is_en else "数值: ") + " | ".join(res))
    attrs = state.get("attributes") or {}
    if attrs:
        lines.append(("Attributes: " if is_en else "属性: ") + " | ".join(f"{k}={v}" for k, v in list(attrs.items())[:8]))
    clocks = [f"{c.get('name')} {c.get('current')}/{c.get('max')}" for c in (state.get("clocks") or []) if isinstance(c, dict)]
    if clocks:
        lines.append(("Clocks: " if is_en else "进度时钟: ") + " | ".join(clocks))
    equip = state.get("equipment") or {}
    if equip:
        eq_s = ", ".join(f"{k}:{(v.get('name') if isinstance(v, dict) else v)}" for k, v in equip.items())
        lines.append(("Equipment: " if is_en else "装备: ") + eq_s)
    inv = state.get("inventory") or []
    if inv:
        inv_s = ", ".join(f"{it.get('name')}x{it.get('qty', 1)}" for it in inv if isinstance(it, dict))
        lines.append(("Inventory: " if is_en else "物品: ") + inv_s)
    npcs = state.get("npcs") or []
    if npcs:
        aff_lbl = "Affinity " if is_en else "好感"
        npc_s = "; ".join(f"{n.get('name')}({n.get('relation', '')}, {aff_lbl}{n.get('affinity', 50)})" for n in npcs[:6] if isinstance(n, dict))
        lines.append(("NPCs: " if is_en else "关系: ") + npc_s)
    scene = state.get("scene") or {}
    sc_parts = [str(scene.get(k) or "") for k in ("time", "location", "condition") if scene.get(k)]
    if sc_parts:
        lines.append(("Scene: " if is_en else "现场: ") + " / ".join(sc_parts))
    if not lines:
        return ""
    hdr = "[Current Deterministic State Snapshot (Engine-Managed)]" if is_en else "【当前确定性状态快照（由引擎维护）】"
    return f"{hdr}\n" + "\n".join(lines)
