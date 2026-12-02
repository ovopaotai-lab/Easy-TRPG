# -*- coding: utf-8 -*-
"""Three-tier memory system: Deterministic State + Frozen Chapters + FTS5 Episodic Recall."""
from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional

from backend.storage.db import UserDatabase
from backend.trpg.stream_parser import strip_thinking_blocks

logger = logging.getLogger("easy_trpg.memory")

_RECALL_NOISE_TAG_RE = re.compile(
    r"</?(?:details|summary|status|state_patch|memory)(?:\s+[^>]*)?>|＜/?status＞",
    re.IGNORECASE,
)


def build_frozen_chapters_block(chapters: List[Dict[str, Any]], lang: str = "zh-CN") -> str:
    """Tier 2: Immutable archived chapter summaries (placed in Layer 0 prefix)."""
    if not chapters:
        return ""
    is_en = str(lang or "").lower().startswith("en")
    lines = ["[Archived Chapter Summaries (Immutable Long-Term Memory)]" if is_en else "【已归档章节纪要（不可变长期记忆）】"]
    for ch in chapters:
        num = ch.get("chapter_num", 1)
        title = ch.get("title") or (f"Chapter {num}" if is_en else f"第 {num} 章")
        summ = str(ch.get("summary") or "").strip()
        if summ:
            lines.append(f"- {title}: {summ}" if is_en else f"- {title}：{summ}")
    return "\n".join(lines) if len(lines) > 1 else ""


def _sanitize_recalled_snippet(raw_snip: str) -> str:
    """Remove raw <think> fragments and markup tags before injecting recalled snippets into prompts."""
    txt = str(raw_snip or "").strip()
    if not txt:
        return ""
    txt = strip_thinking_blocks(txt)
    txt = re.sub(r"<think(?:ing)?>[\s\S]*$", "", txt, flags=re.IGNORECASE)
    txt = _RECALL_NOISE_TAG_RE.sub(" ", txt)
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt[:220]


def recall_episodic_snippets(
    db: UserDatabase,
    chat_id: str,
    query_text: str,
    *,
    excluded_node_ids: set[str],
    allowed_node_ids: Optional[set[str]] = None,
    limit: int = 3,
) -> List[Dict[str, Any]]:
    """Tier 3: Search older conversation turns outside the active window via FTS5."""
    clean = re.sub(r"[<>\[\]{}()\"'`,.。！？、：；\n]+", " ", query_text or "").strip()
    keywords = [w for w in clean.split() if len(w) >= 2][:6]
    if not keywords:
        return []
    q_str = " ".join(keywords)
    res = db.search_fts(q_str, scope="messages", chat_id=chat_id, limit=limit * 3)
    hits: List[Dict[str, Any]] = []
    for item in res.get("messages") or []:
        nid = str(item.get("node_id") or "")
        if not nid or nid in excluded_node_ids:
            continue
        if allowed_node_ids is not None and nid not in allowed_node_ids:
            continue
        snip = _sanitize_recalled_snippet(str(item.get("snippet") or ""))
        if len(snip) >= 12:
            hits.append({"node_id": nid, "role": item.get("role", ""), "snippet": snip})
        if len(hits) >= limit:
            break
    return hits


def format_episodic_recall_block(snippets: List[Dict[str, Any]], lang: str = "zh-CN") -> str:
    if not snippets:
        return ""
    is_en = str(lang or "").lower().startswith("en")
    lines = ["[Episodic Memory Recall]" if is_en else "【远期伏笔与历史回忆召回】"]
    for s in snippets:
        role_lbl = ("Player" if is_en else "玩家") if s.get("role") == "user" else ("Story" if is_en else "剧情")
        lines.append(f"- [{role_lbl}] {s['snippet']}")
    return "\n".join(lines)
