# -*- coding: utf-8 -*-
"""AI output sanitizer, thinking extractor, loop detector, and choice parser."""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from backend.trpg.state_engine import strip_state_patch_tags

_ARTIFACT_TAG_RE = re.compile(
    r"</?(?:im_end|im_start|endoftext|eot_id|start_header_id|end_header_id|pad|bos|eos)[^>]*>",
    re.IGNORECASE,
)
_THINK_RE = re.compile(r"<think(?:ing)?>([\s\S]*?)</think(?:ing)?>", re.IGNORECASE)
_MEMORY_RE = re.compile(r"<memory>[\s\S]*?</memory>", re.IGNORECASE)
_STATUS_RE = re.compile(r"<status(?:\s+[^>]*)?>[\s\S]*?</status>|＜status＞[\s\S]*?＜/status＞", re.IGNORECASE)
_CHOICE_LINE_RE = re.compile(r"^\s*([1-9])[\.、．\)]\s+(.+)$")
_DICE_HINT_RE = re.compile(r"[【\[]\s*🎲\s*([^】\]]+)[】\]]")
_META_CHOICE_RE = re.compile(
    r"^(?:[【\[\s*]*)(?:自定义行动|自由行动|自由输入|Custom Action|Free Action)|你可以无视以上建议|自行输入任何指令|ignore the suggestions above|enter your own action",
    re.IGNORECASE,
)
_CLOSING_DETAILS_RE = re.compile(r"^\s*</details>\s*$", re.IGNORECASE)
_SYSTEM_HINT_BANNER_LINE_RE = re.compile(
    r"^[ \t]*(?:>[ \t]*)?(?:\*{1,2})?[【\[](?:系统提示|系统播报|系统公告|GM提示|主持人提示|System Notice|System Prompt|GM Notice|GM Hint)\s*[：:][^\n\]】]*(?:[】\]](?:\*{1,2})?)?[ \t]*$",
    re.MULTILINE | re.IGNORECASE,
)
_SYSTEM_HINT_BANNER_INLINE_RE = re.compile(
    r"[【\[](?:系统提示|系统播报|系统公告|GM提示|主持人提示|System Notice|System Prompt|GM Notice|GM Hint)\s*[：:][^\n\]】]*[】\]]",
    re.IGNORECASE,
)


def strip_distilled_artifact_tags(text: str) -> str:
    cleaned = _ARTIFACT_TAG_RE.sub("", text or "")
    cleaned = _SYSTEM_HINT_BANNER_LINE_RE.sub("", cleaned)
    cleaned = _SYSTEM_HINT_BANNER_INLINE_RE.sub("", cleaned)
    return re.sub(r"\n{3,}", "\n\n", cleaned)


def strip_thinking_blocks(text: str) -> str:
    if not text:
        return ""
    cleaned = _THINK_RE.sub("", text)
    cleaned = re.sub(r"<think(?:ing)?>[\s\S]*$", "", cleaned, flags=re.I)
    if re.search(r"</think(?:ing)?>", cleaned, re.I) and not re.search(r"<think(?:ing)?>", cleaned, re.I):
        cleaned = re.split(r"</think(?:ing)?>", cleaned, maxsplit=1, flags=re.I)[-1]
    return cleaned.strip()


def extract_thinking_block(text: str) -> Tuple[str, str]:
    """Return (thinking_text, rest_without_thinking)."""
    if not text:
        return "", ""
    matches = _THINK_RE.findall(text)
    think = "\n".join(m.strip() for m in matches if m.strip())
    rest = strip_thinking_blocks(text)
    return think, rest


_STRUCTURAL_MARKUP_LINE_RE = re.compile(
    r"^\s*(?:</?details\b[^>]*>|---|\*\*\*|===)\s*$",
    re.IGNORECASE,
)
_USER_OPT_OUT_PANEL_RE = re.compile(
    r"不要面板|不用面板|省略面板|只写正文|无需面板|关闭面板|no panel|skip panel|omit panel",
    re.IGNORECASE,
)
_SAFETY_REFUSAL_RE = re.compile(
    r"抱歉，我无法|根据安全准则|我不能生成|我无法生成|我无法继续推进这一情节|Response was blocked|cannot generate|cannot comply with",
    re.IGNORECASE,
)


def detect_and_trim_stream_loop(text: str) -> Tuple[str, bool]:
    """Detect degenerate n-gram or line repetition loops during local model streaming."""
    if not text or len(text) < 400:
        return text, False
    raw_lines = text.splitlines(keepends=True)
    sig_lines: List[Tuple[int, str]] = []
    offset = 0
    for ln in raw_lines:
        stripped = ln.strip()
        if len(stripped) >= 16 and not _STRUCTURAL_MARKUP_LINE_RE.match(stripped):
            sig_lines.append((offset, stripped))
        offset += len(ln)

    if len(sig_lines) >= 6:
        tail = sig_lines[-1][1]
        recent = sig_lines[-6:]
        matches = [pos for pos, s in recent if s == tail]
        if len(matches) >= 4:
            keep_end = matches[0] + len(tail)
            # matches[0] is character offset in text; preserve that first line in the trailing run
            first_ln_end = text.find("\n", matches[0])
            if first_ln_end != -1:
                keep_end = first_ln_end
            if keep_end > 0:
                return text[:keep_end].rstrip(), True

    # Check repeating 80-char block strictly within a recent trailing window (avoids cross-NPC gear false positives)
    win = text[-640:]
    if len(win) >= 240:
        base = len(text) - len(win)
        tail_blk = win[-80:]
        if len(tail_blk) == 80 and win[:-80].count(tail_blk) >= 2:
            idx = win.find(tail_blk)
            return text[: base + idx + len(tail_blk)].rstrip(), True
    return text, False


def detect_missing_panel_truncation(
    visible_text: str,
    *,
    prev_assistant_texts: List[str],
    user_text: str = "",
    is_free_chat: bool = False,
) -> Optional[str]:
    """
    Detect whether a structured TRPG reply ended prematurely right after prose
    ("missing_panel") or mid-way through an unclosed <details> panel ("unclosed_details").
    """
    body = (visible_text or "").strip()
    if is_free_chat or len(body) < 120:
        return None
    if user_text and _USER_OPT_OUT_PANEL_RE.search(user_text):
        return None
    if _SAFETY_REFUSAL_RE.search(body):
        return None

    choices = extract_action_choices(body)
    open_cnt = len(re.findall(r"<details\b[^>]*>", body, re.IGNORECASE))
    close_cnt = len(re.findall(r"</details\s*>", body, re.IGNORECASE))
    if open_cnt > close_cnt and not choices:
        return "unclosed_details"

    recent_prev = [str(p or "").strip() for p in (prev_assistant_texts or []) if str(p or "").strip()][-4:]
    had_prev_panel = any(
        (re.search(r"<details\b[^>]*>", p, re.IGNORECASE) and re.search(r"<summary\b[^>]*>", p, re.IGNORECASE))
        or re.search(r"<status(?:\s+[^>]*)?>|＜status＞", p, re.IGNORECASE)
        for p in recent_prev
    )
    if had_prev_panel:
        has_any_panel = bool(
            re.search(r"<details\b[^>]*>|<status(?:\s+[^>]*)?>|＜status＞|行动推荐|Recommended Actions", body, re.IGNORECASE)
            or choices
        )
        if not has_any_panel:
            return "missing_panel"

    return None


def build_prompt_frozen_content(raw_ai_output: str) -> str:
    """
    Create the immutable prompt_content saved on write for KV-cache stability:
    strips thinking, <state_patch>, and verbose <status> walls so future turns
    NEVER need to rewrite history turn N-3!
    """
    txt = strip_distilled_artifact_tags(strip_thinking_blocks(raw_ai_output))
    txt = strip_state_patch_tags(txt)
    txt = _STATUS_RE.sub("", txt)
    txt = _MEMORY_RE.sub("", txt)
    return re.sub(r"\n{3,}", "\n\n", txt).strip()


def extract_action_choices(text: str) -> List[Dict[str, Any]]:
    """Extract numbered action choices + embedded [🎲...] dice hints."""
    clean = strip_thinking_blocks(text or "")
    lines = clean.splitlines()
    choices: List[Dict[str, Any]] = []
    for ln in reversed(lines):
        stripped = ln.strip()
        m = _CHOICE_LINE_RE.match(ln)
        if m:
            raw_opt = m.group(2).strip()
            if _META_CHOICE_RE.search(raw_opt):
                if not choices:
                    continue
                break
            dm = _DICE_HINT_RE.search(raw_opt)
            choices.append(
                {
                    "index": int(m.group(1)),
                    "text": raw_opt,
                    "dice_skill": dm.group(1).strip() if dm else "",
                }
            )
        elif not choices:
            if not stripped or _CLOSING_DETAILS_RE.match(stripped) or _META_CHOICE_RE.search(stripped):
                continue
            break
        else:
            # Stop once we pass above the contiguous trailing option block
            if stripped and not re.search(r"你打算怎么做|接下来|你的选择|what do you do|recommended actions|your next move", ln, re.IGNORECASE):
                break
    choices.reverse()
    return choices
