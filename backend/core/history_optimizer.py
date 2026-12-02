# -*- coding: utf-8 -*-
"""Universal history auto-optimizer for formatted TRPG / SillyTavern game cards.

Strips redundant status bars, HTML/CSS code blocks, nested <details> panels,
variable/MVU XML blocks, and trailing choices from OLDER assistant turns when
assembling prompts (or summarizing), while preserving 100% of:
  - story narrative prose across all history turns
  - archived summaries & chapters
  - the FULL latest assistant turn (prose + latest status bar + code template)

Database message records and chat UI rendering are NEVER modified.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from backend.config import is_free_chat_project
from backend.core.tokenizer import estimate_tokens
from backend.trpg.state_engine import strip_state_patch_tags
from backend.trpg.stream_parser import strip_distilled_artifact_tags, strip_thinking_blocks

# Tags whose contents represent structured status/panel/variable metadata rather than story prose
_XML_PANEL_TAGS: Tuple[str, ...] = (
    "status",
    "statusbar",
    "status_bar",
    "status-bar",
    "state_patch",
    "state",
    "hud",
    "panel",
    "ui",
    "variables",
    "updatevariable",
    "variableupdate",
    "update_variable",
    "var",
    "vars",
    "memory",
    "memories",
    "options",
    "choices",
    "actions",
    "character_state",
    "player_state",
    "npc_state",
    "inventory",
    "equipment",
    "quests",
    "stats",
    "system_panel",
    "状态栏",
    "状态",
    "系统面板",
    "面板",
    "变量",
    "变量更新",
    "记忆",
    "记忆区",
    "行动选项",
    "选项",
)

_XML_TAG_ALT = "|".join(re.escape(t) for t in _XML_PANEL_TAGS)
_BALANCED_XML_PANEL_RE = re.compile(
    rf"<({_XML_TAG_ALT})(?:\s+[^>]*)?>[\s\S]*?</\1\s*>",
    re.IGNORECASE,
)
_UNCLOSED_XML_PANEL_RE = re.compile(
    rf"<({_XML_TAG_ALT})(?:\s+[^>]*)?>[\s\S]*$",
    re.IGNORECASE,
)
_FULLWIDTH_STATUS_RE = re.compile(r"＜status＞[\s\S]*?＜/status＞", re.IGNORECASE)

_CODE_ASSET_RE = re.compile(
    r"<style\b[^>]*>[\s\S]*?</style\s*>|"
    r"<script\b[^>]*>[\s\S]*?</script\s*>|"
    r"<svg\b[^>]*>[\s\S]*?</svg\s*>|"
    r"<!--[\s\S]*?-->",
    re.IGNORECASE,
)

_FENCED_CODE_RE = re.compile(r"```([a-zA-Z0-9_-]*)[ \t]*\r?\n([\s\S]*?)```", re.MULTILINE)
_UNCLOSED_FENCED_CODE_RE = re.compile(
    r"```(?:html?|css|scss|js|javascript|ts|typescript|jsonc?|ya?ml|xml|svg|status|hud|panel|ini|toml)\b[\s\S]*$",
    re.IGNORECASE,
)
_CODE_FENCE_LANGS = {
    "html", "htm", "css", "scss", "js", "javascript", "ts", "typescript",
    "json", "jsonc", "yaml", "yml", "xml", "svg", "status", "hud", "panel", "ini", "toml",
}

_PANEL_SUMMARY_RE = re.compile(
    r"主角信息|角色信息|角色状态|主角状态|npc|系统面板|状态栏|状态面板|"
    r"记忆区|短期记忆|长期记忆|行动推荐|行动选项|行动建议|选项|"
    r"装备|物品|背包|任务|情报|战利品|属性|数值|日志|"
    r"status|hud|panel|inventory|equipment|memory|choices|options|stats|quests|summary|update|variable|debug|meta",
    re.IGNORECASE,
)
_STAT_BODY_CUE_RE = re.compile(
    r"(?:HP|MP|SAN|STR|AGI|INT|WIL|生命值?|健康值|恶堕值?|理智|抗性|防御|攻击|主武器|副武器|随身物品|装备|当前阶段)\s*[：:=]",
    re.IGNORECASE,
)

_HTML_CONTAINER_TAGS = ("div", "table", "section", "aside", "article", "fieldset", "dl")
_HTML_STATUS_CUES_RE = re.compile(
    r"style\s*=|class\s*=|<tr\b|<td\b|<th\b|<progress\b|<meter\b|<hr\b|"
    r"HP|MP|SAN|生命|健康值|恶堕|理智|装备|物品|状态|预警|面板|任务|好感|属性|数值|status|panel|hud",
    re.IGNORECASE,
)

_DETAILS_TOK_RE = re.compile(r"<details\b[^>]*>|</details\s*>", re.IGNORECASE)
_HTML_TOK_RE = re.compile(
    r"<(/?)(div|table|section|aside|article|fieldset|dl)\b[^>]*>",
    re.IGNORECASE,
)
_SUMMARY_RE = re.compile(r"<summary\b[^>]*>([\s\S]*?)</summary\s*>", re.IGNORECASE)

_CHOICE_LINE_RE = re.compile(r"^\s*(?:[*\-•]\s*)?(?:\*\*)?([1-9])(?:[\.、．\)]|\*\*[\.、．\)])\s*(.+)$")
_CHOICE_PROMPT_RE = re.compile(
    r"^\s*(?:[#>*\s]*)(?:你打算怎么做|接下来|你的选择|请选择(?:你的)?行动|可选行动|行动(?:推荐|建议|选项)|你可以选择)[：:？?！!\s\*]*$"
)
_CHOICE_CUSTOM_TAIL_RE = re.compile(
    r"^(?:[【\[\s*]*)(?:自定义行动|自定义输入|自由行动|自由输入|自动行动)|你可以无视以上建议|自行输入任何指令"
)
_BOX_TOP_RE = re.compile(r"^\s*[┌╔╭]")
_BOX_BOTTOM_RE = re.compile(r"^\s*[└╚╰]")
_BOX_BODY_RE = re.compile(r"^\s*[│║┃├╠╟└╚╰┌╔╭]")


def is_history_optimization_enabled(
    project_data: Optional[Dict[str, Any]],
    settings: Optional[Dict[str, Any]],
) -> bool:
    """Return True if old-turn panel/code stripping is enabled for this project/user."""
    proj = project_data or {}
    mode = str(proj.get("auto_optimize_history") or "inherit").strip().lower()
    if mode == "on":
        return True
    if mode == "off":
        return False
    if is_free_chat_project(proj):
        return False
    return bool((settings or {}).get("auto_optimize_game_cards", True))


def preserve_latest_assistant_turn(raw_text: str) -> str:
    """Keep full story + latest status bar + formatting code, removing only <think> & stop tokens."""
    return strip_distilled_artifact_tags(strip_thinking_blocks(raw_text or "")).strip()


def has_structured_game_panel(raw_text: str) -> bool:
    """Return True if an assistant turn contains full status/panel UI or trailing action choices."""
    baseline = preserve_latest_assistant_turn(raw_text)
    if not baseline:
        return False
    if re.search(r"<details\b[^>]*>", baseline, re.IGNORECASE) and (
        _SUMMARY_RE.search(baseline)
        or _PANEL_SUMMARY_RE.search(baseline)
        or _STAT_BODY_CUE_RE.search(baseline)
    ):
        return True
    if _FULLWIDTH_STATUS_RE.search(baseline) or _BALANCED_XML_PANEL_RE.search(baseline):
        return True
    if re.search(r"</?(?:status|state_patch)\b", baseline, re.IGNORECASE):
        return True
    if _HTML_TOK_RE.search(baseline) and _HTML_STATUS_CUES_RE.search(baseline):
        return True
    for m in _FENCED_CODE_RE.finditer(baseline):
        lang = (m.group(1) or "").strip().lower()
        body = m.group(2) or ""
        if lang in _CODE_FENCE_LANGS or (
            not lang and (re.search(r"<(?:div|table|style|span|section|svg)\b", body, re.I) or len(_STAT_BODY_CUE_RE.findall(body)) >= 2)
        ):
            return True
    if any(_BOX_TOP_RE.match(ln) for ln in baseline.splitlines()):
        return True
    if re.search(r"(?:行动推荐|行动选项|Recommended Actions)", baseline, re.IGNORECASE):
        return True
    if len(baseline) - len(_strip_trailing_choices(baseline)) >= 40:
        return True
    return False


def _looks_like_panel_summary(summary_text: str) -> bool:
    plain = re.sub(r"<[^>]+>", "", summary_text or "").strip()
    if not plain:
        return False
    return bool(_PANEL_SUMMARY_RE.search(plain))


def _looks_like_stat_wall(body_text: str) -> bool:
    plain = re.sub(r"<[^>]+>", "", body_text or "").strip()
    if not plain:
        return True
    stat_hits = len(_STAT_BODY_CUE_RE.findall(plain))
    if stat_hits >= 2 and len(plain) < 2600:
        return True
    lines = [ln.strip() for ln in plain.splitlines() if ln.strip()]
    long_narrative = [ln for ln in lines if len(ln) >= 65 and not _STAT_BODY_CUE_RE.search(ln)]
    if stat_hits >= 1 and not long_narrative and len(plain) < 500:
        return True
    return False


def _strip_or_unwrap_details(text: str) -> str:
    """Iteratively remove panel <details> blocks and unwrap narrative wrapper <details>."""
    cur = text
    # Step A: Resolve innermost balanced <details>...</details> bottom-up
    for _ in range(48):
        stack: List[int] = []
        innermost: Optional[Tuple[int, int]] = None
        for m in _DETAILS_TOK_RE.finditer(cur):
            tok = m.group(0).lower()
            if tok.startswith("</"):
                if stack:
                    start = stack.pop()
                    innermost = (start, m.end())
                    break
            else:
                stack.append(m.start())
        if not innermost:
            break
        s_idx, e_idx = innermost
        block = cur[s_idx:e_idx]
        open_m = re.match(r"<details\b[^>]*>", block, re.IGNORECASE)
        close_m = re.search(r"</details\s*>$", block, re.IGNORECASE)
        inner = block[open_m.end(): close_m.start()] if (open_m and close_m) else block
        sum_m = _SUMMARY_RE.search(inner)
        sum_label = sum_m.group(1) if sum_m else ""
        body_wo_sum = _SUMMARY_RE.sub("", inner, count=1).strip() if sum_m else inner.strip()
        body_plain = re.sub(r"<[^>]+>", "", body_wo_sum).strip()

        if _looks_like_panel_summary(sum_label) or (_looks_like_stat_wall(body_plain) and len(body_plain) < 300):
            replacement = ""
        else:
            # Outer wrapper (e.g. SYSTEM TERMINAL) or narrative inside <details>: keep prose
            replacement = body_wo_sum
        cur = (cur[:s_idx] + ("\n\n" + replacement + "\n\n" if replacement else "\n") + cur[e_idx:])

    # Step B: Handle any trailing unclosed <details> blocks safely
    while True:
        unclosed_m = re.search(r"<details\b[^>]*>", cur, re.IGNORECASE)
        if not unclosed_m:
            break
        pos = unclosed_m.start()
        open_end = unclosed_m.end()
        tail = cur[open_end:]
        sum_m = _SUMMARY_RE.search(tail)
        sum_label = sum_m.group(1) if sum_m else ""
        after_sum = tail[sum_m.end():] if sum_m else tail
        after_plain = re.sub(r"<[^>]+>", "", after_sum).strip()
        if _looks_like_panel_summary(sum_label) or (_looks_like_stat_wall(after_plain) and len(after_plain) < 350):
            cur = cur[:pos]
            break
        # Narrative wrapper without closing </details>: strip opening tag + summary only
        cur = cur[:pos] + "\n" + after_sum.lstrip()

    # Step C: Clean stray </details> or <summary>...</summary> leftovers
    cur = _SUMMARY_RE.sub("", cur)
    cur = re.sub(r"</?details\b[^>]*>", "", cur, flags=re.IGNORECASE)
    return cur


def _strip_fenced_ui_blocks(text: str) -> str:
    def _repl(m: re.Match[str]) -> str:
        lang = (m.group(1) or "").strip().lower()
        body = m.group(2) or ""
        if lang in _CODE_FENCE_LANGS:
            return "\n"
        if not lang:
            b_low = body.lower()
            if (
                re.search(r"<(?:div|table|style|span|section|svg)\b", b_low)
                or ("{" in body and "}" in body and ":" in body)
                or len(_STAT_BODY_CUE_RE.findall(body)) >= 2
            ):
                return "\n"
        return m.group(0)

    cleaned = _FENCED_CODE_RE.sub(_repl, text)
    cleaned = _UNCLOSED_FENCED_CODE_RE.sub("", cleaned)
    return cleaned


def _strip_html_status_blocks(text: str) -> str:
    """Remove HTML status containers while unwrapping containers that wrap the entire story."""
    cur = text
    for _ in range(32):
        stack: List[Tuple[str, int]] = []
        spans: List[Tuple[str, int, int]] = []
        for m in _HTML_TOK_RE.finditer(cur):
            is_close = bool(m.group(1))
            tag = m.group(2).lower()
            if not is_close:
                stack.append((tag, m.start()))
            else:
                # Pop matching tag if present on stack
                for idx in range(len(stack) - 1, -1, -1):
                    if stack[idx][0] == tag:
                        _, s_pos = stack[idx]
                        del stack[idx:]
                        if not stack:
                            spans.append((tag, s_pos, m.end()))
                        break
        if not spans:
            break

        removed_any = False
        for tag, s_pos, e_pos in reversed(spans):
            blk = cur[s_pos:e_pos]
            if not _HTML_STATUS_CUES_RE.search(blk):
                continue
            outside_plain = re.sub(r"<[^>]+>", "", cur[:s_pos] + cur[e_pos:]).strip()
            blk_plain = re.sub(r"<[^>]+>", "", blk).strip()
            if len(outside_plain) >= 60 or len(outside_plain) >= len(blk_plain) * 0.4:
                cur = cur[:s_pos] + "\n" + cur[e_pos:]
            else:
                # Container wraps most of the story -> strip tags inside, preserve prose
                inner_plain = re.sub(r"<br\s*/?>", "\n", blk, flags=re.IGNORECASE)
                inner_plain = re.sub(r"</(?:p|div|li|tr|h[1-6])>", "\n", inner_plain, flags=re.IGNORECASE)
                inner_plain = re.sub(r"<[^>]+>", "", inner_plain)
                cur = cur[:s_pos] + "\n" + inner_plain.strip() + "\n" + cur[e_pos:]
            removed_any = True
        if not removed_any:
            break

    # Handle trailing unclosed styled HTML status block (e.g., stream truncated mid-card)
    unclosed_html = re.search(
        r"<(?:div|table|section|aside)\b[^>]*(?:style|class)\s*=\s*[^>]*>[\s\S]*$",
        cur,
        re.IGNORECASE,
    )
    if unclosed_html:
        tail_blk = unclosed_html.group(0)
        if _HTML_STATUS_CUES_RE.search(tail_blk):
            outside_plain = re.sub(r"<[^>]+>", "", cur[: unclosed_html.start()]).strip()
            if len(outside_plain) >= 60:
                cur = cur[: unclosed_html.start()].rstrip()
            else:
                inner_plain = re.sub(r"<br\s*/?>", "\n", tail_blk, flags=re.IGNORECASE)
                inner_plain = re.sub(r"</(?:p|div|li|tr|h[1-6])>", "\n", inner_plain, flags=re.IGNORECASE)
                inner_plain = re.sub(r"<[^>]+>", "", inner_plain)
                cur = (cur[: unclosed_html.start()] + "\n" + inner_plain.strip()).strip()
    return cur


def _strip_box_drawing_and_trailing_tables(text: str) -> str:
    lines = text.splitlines()
    out: List[str] = []
    i = 0
    n = len(lines)
    while i < n:
        if _BOX_TOP_RE.match(lines[i]):
            j = i + 1
            while j < n and (_BOX_BODY_RE.match(lines[j]) or _BOX_BOTTOM_RE.match(lines[j])):
                closed = bool(_BOX_BOTTOM_RE.match(lines[j]))
                j += 1
                if closed:
                    break
            if j - i >= 3:
                i = j
                continue
        out.append(lines[i])
        i += 1

    # Trim trailing Markdown stat table (at bottom only)
    while out and not out[-1].strip():
        out.pop()
    tail_idx = len(out) - 1
    tbl_lines: List[str] = []
    while tail_idx >= 0 and re.match(r"^\s*\|.*\|\s*$", out[tail_idx]):
        tbl_lines.append(out[tail_idx])
        tail_idx -= 1
    if len(tbl_lines) >= 3:
        tbl_blob = "\n".join(tbl_lines)
        if re.search(r"HP|生命|健康|属性|装备|状态|好感|位置|时间|数值|等级", tbl_blob, re.IGNORECASE):
            out = out[: tail_idx + 1]

    return "\n".join(out)


def _strip_trailing_choices(text: str) -> str:
    lines = text.splitlines()
    while lines and not lines[-1].strip():
        lines.pop()

    idx = len(lines) - 1
    choice_count = 0
    saw_tail_meta = False
    while idx >= 0:
        ln = lines[idx].strip()
        if not ln:
            if choice_count > 0:
                idx -= 1
                continue
            break
        if _CHOICE_CUSTOM_TAIL_RE.search(ln):
            saw_tail_meta = True
            idx -= 1
            continue
        if _CHOICE_LINE_RE.match(lines[idx]):
            choice_count += 1
            idx -= 1
            continue
        break

    if choice_count >= 2 or (choice_count >= 1 and saw_tail_meta):
        kept = lines[: idx + 1]
        while kept and (not kept[-1].strip() or kept[-1].strip() in ("---", "***", "===")):
            kept.pop()
        if kept and _CHOICE_PROMPT_RE.match(kept[-1]):
            kept.pop()
        return "\n".join(kept)
    return "\n".join(lines)


def strip_formatted_game_card_turn(raw_text: str) -> str:
    """
    Universally strip status bars, HTML/CSS code blocks, nested <details> panels,
    XML variable tags, and trailing action choices from an OLDER assistant turn,
    leaving clean narrative prose for prompt context & summarization.
    """
    baseline = preserve_latest_assistant_turn(raw_text)
    if not baseline:
        return ""

    cur = baseline
    # 1. CSS/JS/SVG & HTML comments
    cur = _CODE_ASSET_RE.sub("\n", cur)
    # 2. Nested & unclosed <details> (unwraps story containers, drops status/NPC/memory/choice panels)
    cur = _strip_or_unwrap_details(cur)
    # 3. SillyTavern / MVU / Easy-TRPG XML panel & variable tags
    cur = _FULLWIDTH_STATUS_RE.sub("\n", cur)
    cur = strip_state_patch_tags(cur)
    for _ in range(3):
        nxt = _BALANCED_XML_PANEL_RE.sub("\n", cur)
        if nxt == cur:
            break
        cur = nxt
    cur = _UNCLOSED_XML_PANEL_RE.sub("", cur)
    # 4. Fenced HTML/CSS/JSON/YAML/status code blocks
    cur = _strip_fenced_ui_blocks(cur)
    # 5. HTML status containers (<div>, <table>, etc.)
    cur = _strip_html_status_blocks(cur)
    # 6. Unicode box-drawing ASCII frames & trailing stat Markdown tables
    cur = _strip_box_drawing_and_trailing_tables(cur)
    # 7. Trailing numbered action choice list
    cur = _strip_trailing_choices(cur)

    # 8. Tidy redundant horizontal dividers & whitespace
    cleaned_lines: List[str] = []
    for ln in cur.splitlines():
        s = ln.strip()
        if s in ("---", "***", "===") and (not cleaned_lines or not cleaned_lines[-1].strip()):
            continue
        cleaned_lines.append(ln.rstrip())
    while cleaned_lines and (not cleaned_lines[-1].strip() or cleaned_lines[-1].strip() in ("---", "***", "===")):
        cleaned_lines.pop()
    while cleaned_lines and (not cleaned_lines[0].strip() or cleaned_lines[0].strip() in ("---", "***", "===")):
        cleaned_lines.pop(0)
    cur = re.sub(r"\n{3,}", "\n\n", "\n".join(cleaned_lines)).strip()

    # 9. Safety fallback: ONLY rescue if cleanup left essentially nothing (< 10 chars)
    #    despite substantial non-panel text outside XML/code/HTML-status blocks.
    non_panel_src = _UNCLOSED_XML_PANEL_RE.sub(
        "",
        _BALANCED_XML_PANEL_RE.sub("\n", _FULLWIDTH_STATUS_RE.sub("\n", _CODE_ASSET_RE.sub("\n", baseline))),
    )
    non_panel_src = _strip_fenced_ui_blocks(non_panel_src)
    non_panel_src = _strip_box_drawing_and_trailing_tables(non_panel_src)
    non_panel_src = _strip_trailing_choices(non_panel_src)
    non_panel_plain = re.sub(r"<[^>]+>", "", non_panel_src).strip()
    if len(cur) < 10 and len(non_panel_plain) >= 60:
        salvaged = re.sub(r"<br\s*/?>", "\n", non_panel_src, flags=re.IGNORECASE)
        salvaged = re.sub(r"<[^>]+>", "", salvaged)
        salvaged = re.sub(r"\n{3,}", "\n\n", salvaged).strip()
        if len(salvaged) >= 10:
            return salvaged
        return baseline

    return cur or "[本回合仅更新状态与选项]"


def optimize_history_for_prompt(
    messages: List[Dict[str, Any]],
    *,
    enabled: bool,
    keep_full_turns: Optional[int] = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """
    Return shallow-copied messages where older assistant turns keep only narrative prose
    while recent assistant turns preserve complete status bars & formatting templates
    (adaptive 1..3 full exemplars, anchoring on intact structured turns to avoid few-shot collapse).
    """
    msgs = list(messages or [])
    asst_indices = [i for i, m in enumerate(msgs) if m.get("role") == "assistant"]
    last_asst_idx = asst_indices[-1] if asst_indices else -1

    if keep_full_turns is not None:
        target_keep = max(1, int(keep_full_turns))
    elif len(asst_indices) >= 8:
        target_keep = 3
    elif len(asst_indices) >= 4:
        target_keep = 2
    else:
        target_keep = 1

    keep_full_indices: set[int] = set()
    if enabled and asst_indices:
        keep_full_indices.add(last_asst_idx)
        panel_kept = 0
        for idx in reversed(asst_indices):
            raw_cand = str(msgs[idx].get("content") or msgs[idx].get("prompt_content") or "")
            if has_structured_game_panel(raw_cand):
                keep_full_indices.add(idx)
                panel_kept += 1
                if panel_kept >= target_keep:
                    break

    raw_tokens = 0
    opt_tokens = 0
    optimized_turns = 0
    out: List[Dict[str, Any]] = []

    for i, m in enumerate(msgs):
        copy_m = dict(m)
        role = str(copy_m.get("role") or "user")
        base_prompt = str(copy_m.get("prompt_content") or copy_m.get("content") or "")
        raw_source = str(copy_m.get("content") or copy_m.get("prompt_content") or "")
        raw_tokens += estimate_tokens(base_prompt)

        if enabled and role == "assistant":
            if i in keep_full_indices:
                effective = preserve_latest_assistant_turn(raw_source) or base_prompt
            else:
                effective = strip_formatted_game_card_turn(raw_source)
                if len(effective) < len(base_prompt):
                    optimized_turns += 1
            copy_m["prompt_content"] = effective
            opt_tokens += estimate_tokens(effective)
        else:
            opt_tokens += estimate_tokens(base_prompt)

        out.append(copy_m)

    stats = {
        "enabled": bool(enabled),
        "optimized_turns": optimized_turns,
        "raw_history_tokens": raw_tokens,
        "optimized_history_tokens": opt_tokens,
        "saved_tokens": max(0, raw_tokens - opt_tokens),
        "kept_latest_full": last_asst_idx >= 0,
        "kept_full_turns": len(keep_full_indices),
    }
    return out, stats
