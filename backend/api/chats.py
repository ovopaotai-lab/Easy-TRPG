# -*- coding: utf-8 -*-
"""Chats CRUD, branching, prompt_log, summarize, and unified SSE streaming generation."""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
import uuid
from typing import Any, Dict, List, Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from backend.config import is_free_chat_project, is_simple_trpg_project, safe_float, safe_int
from backend.content.catalog import (
    get_advanced_trpg_scenario,
    install_scenario_bundled_cards_and_group,
    normalize_lang,
    resolve_effective_project_for_chat,
)
from backend.core.auth import get_current_user
from backend.core import context_guard
from backend.core.history_optimizer import (
    is_history_optimization_enabled,
    optimize_history_for_prompt,
    strip_formatted_game_card_turn,
)
from backend.core.media import auto_save_images_to_gallery_async, optimize_images_async
from backend.core.prompt_builder import assemble_kv_friendly_prompt, strip_legacy_start_game_hint
from backend.core.regex_engine import apply_regex_scripts
from backend.core.security import sanitize_id
from backend.core.tokenizer import estimate_tokens
from backend.core.variables import interpolate_variables
from backend.core.video_processor import ensure_video_processed_async, format_video_text_summary, load_video_prompt_bundle
from backend.core.worldbook import evaluate_cg_book
from backend.engines.supervisor import discover_local_models, ensure_local_engine_ready
from backend.providers.router import resolve_model_endpoint, sanitize_messages_for_model, stream_via_endpoint
from backend.storage.db import get_user_db
from backend.trpg.dice import format_dice_for_prompt
from backend.trpg.formula_engine import (
    apply_rule_engine_stats_to_state,
    evaluate_rule_engine_roll,
    format_rule_engine_directive,
    resolve_project_rule_engine,
)
from backend.trpg.state_engine import apply_ai_output_to_state, empty_game_state
from backend.trpg.stream_parser import (
    build_prompt_frozen_content,
    detect_and_trim_stream_loop,
    detect_missing_panel_truncation,
    extract_action_choices,
    extract_thinking_block,
    strip_distilled_artifact_tags,
    strip_thinking_blocks,
)

logger = logging.getLogger("easy_trpg.chats")
router = APIRouter()

ACTIVE_BG_TASKS: Dict[str, asyncio.Task] = {}
ACTIVE_SUMMARIZE_TASKS: Dict[str, asyncio.Task] = {}
ACTIVE_PARTIAL_TEXT: Dict[str, str] = {}
ACTIVE_STATUS_TEXT: Dict[str, str] = {}
ACTIVE_LAST_ERROR: Dict[str, Dict[str, Any]] = {}
GEN_SEQ: Dict[str, int] = {}
CANCEL_REASON: Dict[str, str] = {}

STREAM_FIRST_TOKEN_TIMEOUT = 150.0
STREAM_CHUNK_IDLE_TIMEOUT = 45.0
STREAM_LOCAL_CHUNK_IDLE_TIMEOUT = 60.0


def _cancel_auto_summarize(chat_id: str) -> None:
    stask = ACTIVE_SUMMARIZE_TASKS.pop(chat_id, None)
    if stask and not stask.done():
        stask.cancel()


def _bump_gen_seq(chat_id: str) -> int:
    nxt = GEN_SEQ.get(chat_id, 0) + 1
    GEN_SEQ[chat_id] = nxt
    return nxt


class SendMessageRequest(BaseModel):
    chat_id: str
    content: Optional[str] = ""
    model: Optional[str] = None
    image_base64: Optional[str] = None
    images_base64: Optional[List[str]] = []
    video_ids: Optional[List[str]] = []
    video_frame_images: Optional[List[str]] = []
    character_cards: Optional[List[Dict[str, Any]]] = []
    regenerate: Optional[bool] = False
    target_user_msg_id: Optional[str] = None
    auto_summarize: Optional[bool] = None
    erotic_enabled: Optional[bool] = None
    violence_enabled: Optional[bool] = None
    cot_enabled: Optional[bool] = None
    dice_roll: Optional[Dict[str, Any]] = None
    parent_node_id: Optional[str] = None


_CHAT_PARAM_FLOAT_BOUNDS: Dict[str, tuple[float, float]] = {
    "temperature": (0.0, 2.5),
    "top_p": (0.01, 1.0),
    "min_p": (0.0, 1.0),
    "repetition_penalty": (0.5, 2.0),
    "frequency_penalty": (-2.0, 2.0),
    "presence_penalty": (-2.0, 2.0),
    "auto_summarize_ratio": (0.45, 0.95),
}

_CHAT_PARAM_INT_BOUNDS: Dict[str, tuple[int, int]] = {
    "top_k": (0, 500),
    "max_tokens": (256, 65536),
    "thinking_budget": (0, 32768),
    "max_context_k": (4, 512),
    "context": (1, 512),
    "keep_recent_messages": (2, 32),
    "worldbook_scan_depth": (1, 30),
}

_SAMPLING_PARAM_KEYS = (
    "temperature",
    "repetition_penalty",
    "frequency_penalty",
    "presence_penalty",
    "top_p",
    "top_k",
    "min_p",
    "max_tokens",
    "thinking_budget",
)


def _sanitize_chat_params(raw: Any) -> Dict[str, Any]:
    """Validate and clamp temporary per-chat parameter overrides; unset keys inherit downstream."""
    if not isinstance(raw, dict):
        return {}
    clean: Dict[str, Any] = {}
    for k, v in raw.items():
        if v is None or v == "":
            continue
        if k in _CHAT_PARAM_FLOAT_BOUNDS:
            lo, hi = _CHAT_PARAM_FLOAT_BOUNDS[k]
            num = safe_float(v, float("nan"))
            if num != num:  # NaN check
                continue
            if k == "auto_summarize_ratio" and num <= 0.0:
                continue
            clean[k] = round(max(lo, min(hi, num)), 4)
        elif k in _CHAT_PARAM_INT_BOUNDS:
            lo, hi = _CHAT_PARAM_INT_BOUNDS[k]
            sentinel = -999999
            num = safe_int(v, sentinel)
            if num == sentinel:
                continue
            clean[k] = max(lo, min(hi, num))
        elif k == "context_mode":
            mode_val = str(v).strip().lower()
            if mode_val in ("tokens", "turns"):
                clean[k] = mode_val
        elif k == "auto_summarize" and isinstance(v, bool):
            clean[k] = v
    return clean


def _resolve_generation_params(
    settings: Dict[str, Any],
    project_data: Dict[str, Any],
    model_id: str,
    chat_data: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Resolve generation params with strict precedence: chat_params > project (!use_global) > global/model_params."""
    comp = dict(project_data.get("completion_params") or {})
    use_global = bool(project_data.get("use_global_params", True))
    model_overrides = (settings.get("model_params") or {}).get(model_id)

    resolved: Dict[str, Any] = dict(comp)
    # Tier 3: Global settings + per-model overrides
    for k in _SAMPLING_PARAM_KEYS:
        if k in settings and settings[k] is not None:
            resolved[k] = settings[k]
    if isinstance(model_overrides, dict) and model_overrides:
        resolved.update({k: v for k, v in model_overrides.items() if v is not None})

    # Tier 2: Game Card independent completion_params
    if not use_global:
        resolved.update({k: v for k, v in comp.items() if v is not None})

    # Tier 1: Per-chat temporary overrides (always highest precedence)
    c_params = (chat_data or {}).get("chat_params") if isinstance(chat_data, dict) else None
    if isinstance(c_params, dict) and c_params:
        resolved.update({k: v for k, v in c_params.items() if v is not None})

    return resolved


@router.get("/api/chats")
def list_chats(project_id: Optional[str] = None, username: str = Depends(get_current_user)):
    db = get_user_db(username)
    return db.list_chats(project_id=sanitize_id(project_id) if project_id else None)


@router.post("/api/chats")
def create_chat(payload: Dict[str, Any], username: str = Depends(get_current_user)):
    db = get_user_db(username)
    settings = db.get_settings()
    chat_id = uuid.uuid4().hex[:8]
    proj_id = sanitize_id(payload.get("project_id") or settings.get("active_project_id", "proj_fast_trpg"))
    proj_data = db.get_project(proj_id) or {}
    chat_model = str(payload.get("model") or settings.get("model") or "")

    default_inputs = {
        str(v.get("key") or v.get("name")): v.get("default", "")
        for v in (proj_data.get("prompt_variables") or [])
        if isinstance(v, dict) and (v.get("key") or v.get("name"))
    }
    raw_in = payload.get("inputs") or payload.get("variables") or {}
    user_inputs = {**default_inputs, **(raw_in if isinstance(raw_in, dict) else {})}
    eff_lang = normalize_lang(settings.get("language"))
    is_en = eff_lang == "en-US"
    scenario_id = sanitize_id(payload.get("scenario_id") or "")
    scenario = get_advanced_trpg_scenario(scenario_id, eff_lang) if scenario_id else None
    opening_id = str(payload.get("opening_id") or "").strip()

    if scenario:
        user_inputs["_scenario_id"] = scenario_id
        user_inputs["_scenario_name"] = scenario["name"]
    eff_proj = resolve_effective_project_for_chat(proj_data, {"variables": user_inputs}, lang=eff_lang)

    rule_engine = resolve_project_rule_engine(eff_proj)
    init_state = empty_game_state(eff_proj.get("initial_state"))
    init_state, _ = apply_rule_engine_stats_to_state(init_state, rule_engine, is_init=True)

    init_messages: List[Dict[str, Any]] = []
    if scenario:
        ogs = scenario.get("opening_greetings") or []
        chosen_og = next((g for g in ogs if isinstance(g, dict) and str(g.get("id") or "") == opening_id), None)
        if chosen_og is None and ogs and isinstance(ogs[0], dict):
            chosen_og = ogs[0]
        opening = str((chosen_og or {}).get("content") or "").strip()
        if opening:
            rendered = interpolate_variables(opening, scenario.get("prompt_variables"), user_inputs)
            init_messages.append(
                {
                    "id": "msg_open_" + uuid.uuid4().hex[:6],
                    "role": "assistant",
                    "content": rendered,
                    "prompt_content": rendered,
                    "state_snapshot": init_state,
                    "is_opening": True,
                    "suggested_questions": scenario.get("suggested_questions") or [],
                    "timestamp": time.time(),
                }
            )
    else:
        has_setup_deck = bool((eff_proj.get("setup_deck") or {}).get("enabled"))
        skip_auto_opening = bool((eff_proj.get("guided_meta") or {}).get("skip_auto_opening")) or has_setup_deck
        opening = str(
            payload.get("opening_content")
            or ("" if skip_auto_opening else (eff_proj.get("opening_statement") or ""))
        ).strip()
        if not opening and payload.get("include_opening") and not skip_auto_opening:
            ogs = eff_proj.get("opening_greetings") or []
            if ogs and isinstance(ogs[0], dict):
                opening = str(ogs[0].get("content") or "").strip()
        if opening and (payload.get("opening_content") or (payload.get("include_opening") and not skip_auto_opening)):
            rendered = interpolate_variables(opening, eff_proj.get("prompt_variables"), user_inputs)
            init_messages.append(
                {
                    "id": "msg_open_" + uuid.uuid4().hex[:6],
                    "role": "assistant",
                    "content": rendered,
                    "prompt_content": rendered,
                    "state_snapshot": init_state,
                    "is_opening": True,
                    "suggested_questions": eff_proj.get("suggested_questions") or [],
                    "timestamp": time.time(),
                }
            )

    if scenario:
        group_cfg = install_scenario_bundled_cards_and_group(db, scenario)
    else:
        group_cfg = {"enabled": False, "members": [], "mode": "round_robin"}
        if (eff_proj.get("group_defaults") or {}).get("enabled") and eff_proj.get("bundled_cards"):
            cards = db.list_cards()
            by_id = {c["id"]: c["id"] for c in cards}
            by_name = {c.get("name"): c["id"] for c in cards}
            members = []
            for bc in eff_proj["bundled_cards"]:
                cid = by_id.get(bc.get("id")) or by_name.get(bc.get("name"))
                if cid:
                    members.append({"card_id": cid, "enabled": True, "talkativeness": 0.7})
            if members:
                group_cfg = {"enabled": True, "members": members, "mode": "round_robin"}

    default_title = scenario["name"] if scenario else f"{'Chat' if is_en else '对话'} {time.strftime('%m-%d %H:%M')}"
    chat_obj = db.create_chat(
        chat_id=chat_id,
        project_id=proj_id,
        title=str(payload.get("title") or default_title),
        model=chat_model,
        variables=user_inputs,
        initial_state=init_state,
        group_config=group_cfg,
        init_messages=init_messages,
    )
    return chat_obj


@router.post("/api/chats/{chat_id}/apply_scenario")
def apply_scenario_to_chat(chat_id: str, payload: Dict[str, Any], username: str = Depends(get_current_user)):
    db = get_user_db(username)
    cid = sanitize_id(chat_id)
    chat = db.get_chat_full(cid)
    if not chat:
        raise HTTPException(status_code=404, detail="对话不存在")
    if chat.get("messages"):
        raise HTTPException(status_code=400, detail="当前对话已有消息，请新建对话后再切换剧本")
    settings = db.get_settings() or {}
    eff_lang = normalize_lang(payload.get("language") or settings.get("language"))
    scenario_id = sanitize_id(payload.get("scenario_id") or "")
    scenario = get_advanced_trpg_scenario(scenario_id, eff_lang)
    if not scenario:
        raise HTTPException(status_code=404, detail="剧本不存在")

    group_cfg = install_scenario_bundled_cards_and_group(db, scenario)
    init_state = empty_game_state(scenario.get("initial_state"))
    new_vars = dict(chat.get("variables") or {})
    new_vars["_scenario_id"] = scenario_id
    new_vars["_scenario_name"] = scenario["name"]
    db.update_chat_meta(
        cid,
        {
            "title": str(payload.get("title") or scenario["name"]),
            "variables": new_vars,
            "group_config": group_cfg,
        },
    )

    opening_id = str(payload.get("opening_id") or "").strip()
    ogs = scenario.get("opening_greetings") or []
    chosen_og = next((g for g in ogs if isinstance(g, dict) and str(g.get("id") or "") == opening_id), None)
    if chosen_og is None and ogs and isinstance(ogs[0], dict):
        chosen_og = ogs[0]
    opening = str((chosen_og or {}).get("content") or "").strip()
    if opening:
        rendered = interpolate_variables(opening, scenario.get("prompt_variables"), new_vars)
        db.append_node(
            chat_id=cid,
            parent_id="",
            role="assistant",
            content=rendered,
            prompt_content=rendered,
            state_snapshot=init_state,
            is_opening=True,
            suggested_questions=scenario.get("suggested_questions") or [],
            node_id="msg_open_" + uuid.uuid4().hex[:6],
        )
    return {"status": "ok", "chat": db.get_chat_full(cid), "scenario_id": scenario_id}


@router.get("/api/chats/{chat_id}")
def get_chat(chat_id: str, username: str = Depends(get_current_user)):
    db = get_user_db(username)
    cid = sanitize_id(chat_id)
    chat = db.get_chat_full(cid)
    if not chat:
        raise HTTPException(status_code=404, detail="对话不存在")
    settings = db.get_settings()
    proj = resolve_effective_project_for_chat(
        db.get_project(chat["project_id"]) or {},
        chat,
        lang=normalize_lang(settings.get("language")),
    )
    msgs = chat.get("messages") or []
    summary_txt = str(chat.get("summary") or "").strip()
    has_compacted = bool(summary_txt or (chat.get("chapters") or []))
    raw_sum_cnt = safe_int(chat.get("summarized_count"), 0)
    eff_sum_cnt = min(max(0, raw_sum_cnt), max(0, len(msgs) - 2)) if has_compacted and len(msgs) > 2 else 0
    active_msgs = msgs[eff_sum_cnt:] if eff_sum_cnt > 0 else msgs
    opt_enabled = is_history_optimization_enabled(proj, settings)
    opt_msgs, opt_stats = optimize_history_for_prompt(active_msgs, enabled=opt_enabled)
    est_tok = (
        estimate_tokens(str(proj.get("system_prompt") or ""))
        + estimate_tokens(summary_txt)
        + sum(estimate_tokens(str(m.get("prompt_content") or m.get("content") or "")) for m in opt_msgs)
    ) if msgs else 0
    eff_model = str(chat.get("model") or settings.get("model") or "").strip()
    ctx_win = context_guard.compute_effective_context_window(
        settings,
        proj,
        model_id=eff_model,
        chat_params=chat.get("chat_params"),
    )
    chat["context_tokens_est"] = est_tok
    chat["max_context_tokens"] = ctx_win["effective_max_tokens"]
    chat["context_clamped_by_engine"] = ctx_win["clamped_by_engine"]
    chat["engine_max_context_tokens"] = ctx_win["engine_max_tokens"]
    chat["auto_summarize_threshold_tokens"] = ctx_win["auto_summarize_threshold_tokens"]
    chat["history_opt_enabled"] = opt_enabled
    chat["history_opt_saved_tokens"] = opt_stats["saved_tokens"]
    chat["history_opt_turns"] = opt_stats["optimized_turns"]
    task = ACTIVE_BG_TASKS.get(cid)
    chat["is_generating"] = bool(task and not task.done())
    if chat["is_generating"]:
        if cid in ACTIVE_PARTIAL_TEXT:
            chat["partial_text"] = ACTIVE_PARTIAL_TEXT[cid]
        if cid in ACTIVE_STATUS_TEXT:
            chat["generating_status"] = ACTIVE_STATUS_TEXT[cid]
    elif cid in ACTIVE_LAST_ERROR:
        chat["last_error"] = ACTIVE_LAST_ERROR.pop(cid)
    return chat


@router.post("/api/chats/{chat_id}/stop")
async def stop_chat_generation(chat_id: str, username: str = Depends(get_current_user)):
    cid = sanitize_id(chat_id)
    _bump_gen_seq(cid)
    _cancel_auto_summarize(cid)
    task = ACTIVE_BG_TASKS.pop(cid, None)
    partial = ACTIVE_PARTIAL_TEXT.pop(cid, "")
    ACTIVE_STATUS_TEXT.pop(cid, None)
    ACTIVE_LAST_ERROR.pop(cid, None)
    if task and not task.done():
        CANCEL_REASON[cid] = "stop"
        task.cancel()
        try:
            await asyncio.wait({task}, timeout=1.5)
        except Exception:
            pass
        CANCEL_REASON.pop(cid, None)
    return {"status": "ok", "partial_saved": bool(partial)}


@router.put("/api/chats/{chat_id}")
def update_chat(chat_id: str, payload: Dict[str, Any], username: str = Depends(get_current_user)):
    db = get_user_db(username)
    cid = sanitize_id(chat_id)
    if payload.get("clear_history"):
        existing_chat = db.get_chat_full(cid)
        db.clear_chat_messages(cid)
        if existing_chat:
            cvars = dict(existing_chat.get("variables") or {})
            if "_scenario_id" in cvars or "_scenario_name" in cvars:
                cvars.pop("_scenario_id", None)
                cvars.pop("_scenario_name", None)
                db.update_chat_meta(
                    cid,
                    {
                        "variables": cvars,
                        "group_config": {"enabled": False, "members": [], "mode": "round_robin"},
                    },
                )
        return db.get_chat_full(cid)
    clean_payload = dict(payload)
    if "chat_params" in clean_payload:
        clean_payload["chat_params"] = _sanitize_chat_params(clean_payload["chat_params"])
    updated = db.update_chat_meta(cid, clean_payload)
    if not updated:
        raise HTTPException(status_code=404, detail="对话不存在")
    return updated


@router.put("/api/chats/{chat_id}/params")
def update_chat_params(chat_id: str, payload: Dict[str, Any], username: str = Depends(get_current_user)):
    """Set or reset temporary per-chat model/context parameter overrides without touching card or global settings."""
    db = get_user_db(username)
    cid = sanitize_id(chat_id)
    raw = payload.get("chat_params") if isinstance(payload, dict) and "chat_params" in payload else payload
    clean = _sanitize_chat_params(raw)
    updated = db.update_chat_meta(cid, {"chat_params": clean})
    if not updated:
        raise HTTPException(status_code=404, detail="对话不存在")
    return {"status": "ok", "chat_params": clean, "chat": updated}


@router.delete("/api/chats/{chat_id}")
def delete_chat(chat_id: str, username: str = Depends(get_current_user)):
    db = get_user_db(username)
    db.delete_chat(sanitize_id(chat_id))
    return {"status": "ok"}


@router.put("/api/chats/{chat_id}/messages/{message_id}")
def update_message(chat_id: str, message_id: str, payload: Dict[str, Any], username: str = Depends(get_current_user)):
    db = get_user_db(username)
    cid = sanitize_id(chat_id)
    mid = sanitize_id(message_id)
    content = str(payload.get("content") or "")
    ok = db.update_active_swipe_content(cid, mid, content, build_prompt_frozen_content(content))
    if not ok:
        raise HTTPException(status_code=404, detail="消息不存在")
    return {"status": "ok", "chat": db.get_chat_full(cid)}


@router.delete("/api/chats/{chat_id}/messages/{message_id}")
def delete_message(chat_id: str, message_id: str, username: str = Depends(get_current_user)):
    db = get_user_db(username)
    cid = sanitize_id(chat_id)
    mid = sanitize_id(message_id)
    if not db.delete_node_subtree(cid, mid):
        raise HTTPException(status_code=404, detail="消息不存在")
    updated_chat = db.get_chat_full(cid)
    if updated_chat:
        rem = len(updated_chat.get("messages") or [])
        max_sum = max(0, rem - 2)
        if safe_int(updated_chat.get("summarized_count"), 0) > max_sum:
            updated_chat = db.update_chat_meta(cid, {"summarized_count": max_sum}) or updated_chat
    return {"status": "ok", "chat": updated_chat}


@router.post("/api/chats/{chat_id}/branch")
def create_chat_branch(chat_id: str, payload: Dict[str, Any], username: str = Depends(get_current_user)):
    """Create a branch either in-tree (new branch checkout) or as a legacy cloned chat."""
    db = get_user_db(username)
    cid = sanitize_id(chat_id)
    src = db.get_chat_full(cid)
    if not src:
        raise HTTPException(status_code=404, detail="源对话不存在")

    up_to = payload.get("up_to_msg_id") or payload.get("message_id") or payload.get("msg_id")
    if payload.get("in_tree"):
        if up_to and not db.checkout_node(cid, sanitize_id(up_to)):
            raise HTTPException(status_code=404, detail="目标节点不存在")
        return {"status": "ok", "chat": db.get_chat_full(cid)}

    msgs = src.get("messages") or []
    if up_to:
        idx = next((i for i, m in enumerate(msgs) if m["id"] == up_to), -1)
        if idx == -1:
            raise HTTPException(status_code=404, detail="指定节点不存在")
        msgs = msgs[: idx + 1]
    new_id = uuid.uuid4().hex[:8]
    new_chat = db.create_chat(
        chat_id=new_id,
        project_id=src["project_id"],
        title=str(payload.get("title") or f"{src['title'][:12]} (分支)"),
        model=src.get("model", ""),
        variables=src.get("variables") or {},
        chat_params=src.get("chat_params") or {},
        author_note=src.get("author_note"),
        group_config=src.get("group_config"),
        preset_id=src.get("preset_id", ""),
        parent_chat_id=cid,
        init_messages=msgs,
        summary=src.get("summary", "") if len(msgs) >= src.get("summarized_count", 0) else "",
        summarized_count=src.get("summarized_count", 0) if len(msgs) >= src.get("summarized_count", 0) else 0,
    )
    return {"status": "ok", "chat": new_chat}


@router.get("/api/chats/{chat_id}/prompt_log")
def get_prompt_log(chat_id: str, username: str = Depends(get_current_user)):
    db = get_user_db(username)
    logs = db.list_prompt_logs(sanitize_id(chat_id), limit=15)
    return {"status": "ok", "prompt_log": logs[0] if logs else {}, "logs": logs}


@router.post("/api/chats/import")
def import_chat(payload: Dict[str, Any], username: str = Depends(get_current_user)):
    db = get_user_db(username)
    raw = payload.get("chat") if isinstance(payload.get("chat"), dict) else payload
    cid = uuid.uuid4().hex[:8]
    msgs = raw.get("messages") or []
    created = db.create_chat(
        chat_id=cid,
        project_id=sanitize_id(raw.get("project_id") or "proj_default"),
        title=str(raw.get("title") or "导入对话"),
        model=str(raw.get("model") or ""),
        variables=raw.get("variables") or raw.get("inputs") or {},
        init_messages=msgs,
        summary=str(raw.get("summary") or ""),
    )
    return {"status": "ok", "chat": created}


async def run_chat_summarization(
    *,
    username: str,
    chat_id: str,
    model_id: str = "",
    archive_chapter: bool = False,
    force: bool = False,
    is_auto: bool = False,
) -> Dict[str, Any]:
    db = get_user_db(username)
    cid = sanitize_id(chat_id)
    chat = db.get_chat_full(cid)
    if not chat:
        if is_auto:
            return {"status": "ignored", "detail": "对话不存在"}
        raise HTTPException(status_code=404, detail="对话不存在")
    msgs = chat.get("messages") or []
    if len(msgs) < 4:
        return {
            "status": "ignored",
            "detail": "消息不足 4 条，无需压缩",
            "summary": chat.get("summary", ""),
            "summarized_count": safe_int(chat.get("summarized_count"), 0),
        }

    settings = db.get_settings()
    proj = resolve_effective_project_for_chat(
        db.get_project(chat["project_id"]) or {},
        chat,
        lang=normalize_lang(settings.get("language")),
    )
    c_params = chat.get("chat_params") if isinstance(chat.get("chat_params"), dict) else {}
    keep_recent = max(2, min(safe_int(settings.get("keep_recent_messages"), 6), 10))
    if not proj.get("use_global_params", True):
        cp = proj.get("completion_params") or {}
        if cp.get("keep_recent_messages") is not None:
            keep_recent = max(2, min(safe_int(cp.get("keep_recent_messages"), keep_recent), 10))
    if c_params.get("keep_recent_messages") is not None:
        keep_recent = max(2, min(safe_int(c_params.get("keep_recent_messages"), keep_recent), 10))

    raw_already = min(max(0, safe_int(chat.get("summarized_count"), 0)), max(0, len(msgs) - 2))
    unsummarized = len(msgs) - raw_already
    keep_count = min(keep_recent, max(2, unsummarized // 2))
    cutoff = len(msgs) - keep_count
    if raw_already + 1 < cutoff < len(msgs) - 2 and msgs[cutoff].get("role") == "assistant":
        cutoff = cutoff + 1 if (cutoff + 1) <= len(msgs) - 2 else cutoff - 1

    force_compress = bool(force or archive_chapter)
    if cutoff <= raw_already:
        if not force_compress:
            return {
                "status": "ignored",
                "detail": "近期消息较少，暂无新的可压缩历史",
                "summary": chat.get("summary", ""),
                "summarized_count": raw_already,
            }
        cutoff = max(raw_already, len(msgs) - 2)
        slice_start = max(0, raw_already - 2)
    else:
        slice_start = raw_already if raw_already > 0 else 0

    eff_model = str(model_id or chat.get("model") or settings.get("model") or "").strip()
    if not eff_model:
        if is_auto:
            return {"status": "ignored", "detail": "未配置模型", "summary": chat.get("summary", ""), "summarized_count": raw_already}
        raise HTTPException(status_code=400, detail="请先配置 AI 模型")

    await discover_local_models(settings)
    ep = resolve_model_endpoint(eff_model, settings)
    if not ep["is_local"] and not ep.get("base_url") and not ep.get("api_key"):
        if is_auto:
            return {"status": "ignored", "detail": "未配置在线 API", "summary": chat.get("summary", ""), "summarized_count": raw_already}
        raise HTTPException(status_code=400, detail="请先配置 AI 模型")
    if ep["is_local"]:
        err = await ensure_local_engine_ready(eff_model, ep["local_meta"], settings=settings)
        if err:
            if is_auto:
                return {"status": "ignored", "detail": err.get("message", "本地模型未就绪"), "summary": chat.get("summary", ""), "summarized_count": raw_already}
            raise HTTPException(status_code=503, detail=err.get("message", "本地模型未就绪"))
        if ep.get("local_meta", {}).get("base_url"):
            ep["base_url"] = ep["local_meta"]["base_url"]

    ctx_win = context_guard.compute_effective_context_window(
        settings,
        proj,
        model_id=eff_model,
        endpoint=ep,
        chat_params=c_params,
    )
    sum_budget = max(1800, ctx_win["effective_max_tokens"] - 1024)

    to_compress = msgs[slice_start:cutoff]
    if len(to_compress) > 24:
        to_compress = to_compress[-24:]
    opt_compress = is_history_optimization_enabled(proj, settings)
    base_summary = str(chat.get("summary") or "").strip()

    def _fmt_item(m: Dict[str, Any]) -> str:
        txt = (
            strip_formatted_game_card_turn(str(m.get("content") or m.get("prompt_content") or ""))
            if (opt_compress and m["role"] == "assistant")
            else str(m.get("prompt_content") or m.get("content") or "")
        )
        return f"{'玩家' if m['role']=='user' else '主持人'}: {txt}"

    lines = [_fmt_item(m) for m in to_compress]
    while len(lines) > 2 and estimate_tokens("\n\n".join(lines) + base_summary) > sum_budget:
        lines.pop()
        cutoff = max(slice_start + len(lines), slice_start + 2)
    transcript = "\n\n".join(lines)
    if estimate_tokens(transcript + base_summary) > sum_budget:
        max_chars = max(1200, int(sum_budget * 1.1) - len(base_summary))
        transcript = transcript[-max_chars:]

    prompt = context_guard.build_summarize_prompt(
        base_summary if (base_summary and raw_already > 0) else "",
        transcript,
        settings=settings,
        project_data=proj,
    )

    pieces: List[str] = []
    async for delta in stream_via_endpoint(
        endpoint=ep,
        messages=[{"role": "user", "content": prompt}],
        params={"temperature": 0.3, "max_tokens": 768},
        proxy_url=(settings.get("proxy") if settings.get("use_proxy") else None),
        think_enabled=False,
    ):
        if delta.text:
            pieces.append(delta.text)
    summary_txt = "".join(pieces).strip()
    if summary_txt:
        db.update_chat_meta(cid, {"summary": summary_txt, "summarized_count": cutoff})
        if archive_chapter:
            chap_num = len(chat.get("chapters") or []) + 1
            last_nid = msgs[cutoff - 1]["id"] if 0 < cutoff <= len(msgs) else msgs[-1]["id"]
            db.save_chapter(cid, chap_num, f"第 {chap_num} 章", summary_txt, last_nid)
    return {
        "status": "ok",
        "summary": summary_txt or base_summary,
        "summarized_count": cutoff if summary_txt else raw_already,
        "compressed_count": len(lines),
        "auto": is_auto,
    }


@router.post("/api/chats/{chat_id}/summarize")
async def summarize_chat_endpoint(chat_id: str, payload: Dict[str, Any] = {}, username: str = Depends(get_current_user)):
    return await run_chat_summarization(
        username=username,
        chat_id=chat_id,
        model_id=str(payload.get("model") or ""),
        archive_chapter=bool(payload.get("archive_chapter")),
        force=bool(payload.get("force")),
        is_auto=False,
    )


async def stream_trpg_generation(
    *,
    username: str,
    chat_id: str,
    user_text: str,
    model_id: str,
    raw_images: List[str],
    turn_cards: List[Dict[str, Any]],
    mode: str = "send",  # send | regenerate | swipe | group_turn
    target_node_id: Optional[str] = None,
    dice_roll: Optional[Dict[str, Any]] = None,
    speaker_card: Optional[Dict[str, Any]] = None,
    cot_override: Optional[bool] = None,
    video_ids: Optional[List[str]] = None,
    video_frame_images: Optional[List[str]] = None,
    auto_summarize_override: Optional[bool] = None,
) -> StreamingResponse:
    """Unified background-safe SSE streaming pipeline for normal turns, swipes, and group turns."""
    db = get_user_db(username)
    my_seq = _bump_gen_seq(chat_id)
    _cancel_auto_summarize(chat_id)
    prev_task = ACTIVE_BG_TASKS.pop(chat_id, None)
    if prev_task and not prev_task.done():
        CANCEL_REASON[chat_id] = "superseded"
        prev_task.cancel()
        try:
            await asyncio.wait({prev_task}, timeout=1.5)
        except Exception:
            pass
    CANCEL_REASON.pop(chat_id, None)
    ACTIVE_PARTIAL_TEXT.pop(chat_id, None)
    ACTIVE_STATUS_TEXT.pop(chat_id, None)
    ACTIVE_LAST_ERROR.pop(chat_id, None)

    chat = db.get_chat_full(chat_id)
    if not chat:
        raise HTTPException(status_code=404, detail="对话不存在")
    settings = db.get_settings()
    proj = resolve_effective_project_for_chat(
        db.get_project(chat["project_id"]) or {},
        chat,
        lang=normalize_lang(settings.get("language")),
    )
    eff_model = str(model_id or chat.get("model") or settings.get("model") or "").strip()
    if not eff_model:
        raise HTTPException(status_code=400, detail="请先选择或配置 AI 模型")

    await discover_local_models(settings)
    ep = resolve_model_endpoint(eff_model, settings)
    if not ep["is_local"] and not ep.get("base_url") and not ep.get("api_key"):
        raise HTTPException(status_code=400, detail="未配置在线 API 地址或 Key，请在左上角点击「配置模型」")

    params = _resolve_generation_params(settings, proj, eff_model, chat_data=chat)
    think_enabled = bool(cot_override) if cot_override is not None else bool(proj.get("cot_enabled", True))
    thinking_budget = safe_int(params.get("thinking_budget"), 1024)
    chat_params = chat.get("chat_params") if isinstance(chat.get("chat_params"), dict) else {}

    msgs = chat.get("messages") or []
    rule_engine = resolve_project_rule_engine(proj)
    prev_state = empty_game_state(chat.get("active_state") or proj.get("initial_state"))
    dice_telemetry = format_dice_for_prompt(dice_roll) if dice_roll else None
    auto_dice_roll: Optional[Dict[str, Any]] = None

    # Determine parent node & history slice based on mode
    def _extract_vid_ids(urls: Optional[List[str]]) -> List[str]:
        found: List[str] = []
        for u in urls or []:
            m = re.search(r"(vid_[a-zA-Z0-9._-]+)", str(u or ""))
            if m:
                vid = sanitize_id(m.group(1))
                if vid and vid not in found:
                    found.append(vid)
        return found

    user_node_id = ""
    turn_video_ids: List[str] = []
    client_fallback_video_frames: List[str] = []
    user_display_base = ""

    if mode == "swipe" and target_node_id:
        idx_t = next((i for i, m in enumerate(msgs) if m["id"] == target_node_id), -1)
        if idx_t == -1:
            raise HTTPException(status_code=404, detail="目标消息不存在")
        history_for_prompt = msgs[:idx_t]
        prev_u = next((m for m in reversed(history_for_prompt) if m["role"] == "user"), None)
        eff_user_text = str(prev_u.get("content") or "继续") if prev_u else "继续剧情"
        prev_state = empty_game_state((msgs[idx_t - 1].get("state_snapshot") if idx_t > 0 else None) or proj.get("initial_state"))
        chat_for_prompt = {**chat, "messages": history_for_prompt[:-1] if prev_u and history_for_prompt and history_for_prompt[-1]["id"] == prev_u["id"] else history_for_prompt}
        turn_imgs = list(prev_u.get("images") or []) if prev_u else []
        turn_video_ids = _extract_vid_ids(prev_u.get("videos") if prev_u else [])
    elif mode == "regenerate":
        # Re-branch from the target user node (or last user node) WITHOUT destroying old branch!
        if target_node_id:
            idx_u = next((i for i, m in enumerate(msgs) if m["id"] == target_node_id), -1)
        else:
            idx_u = max((i for i, m in enumerate(msgs) if m["role"] == "user"), default=-1)
        if idx_u == -1:
            raise HTTPException(status_code=400, detail="未找到对应玩家消息")
        target_u = msgs[idx_u]
        user_node_id = target_u["id"]
        eff_user_text = strip_legacy_start_game_hint(user_text.strip() or str(target_u.get("content") or ""))
        user_display_base = eff_user_text
        if user_text.strip() and user_text.strip() != target_u.get("content"):
            db.update_active_swipe_content(chat_id, user_node_id, eff_user_text, eff_user_text)
        prev_state = empty_game_state(target_u.get("state_snapshot") or proj.get("initial_state"))
        chat_for_prompt = {**chat, "messages": msgs[:idx_u]}
        turn_imgs = list(target_u.get("images") or [])
        turn_video_ids = _extract_vid_ids(target_u.get("videos"))
    else:
        # Normal send or group_turn
        clean_video_ids = [
            sanitize_id(v) for v in (video_ids or []) if str(v or "").strip().startswith("vid_")
        ]
        eff_user_text = strip_legacy_start_game_hint(user_text.strip())
        if not eff_user_text and turn_cards:
            eff_user_text = f"【附带角色卡：{'、'.join(str(c.get('name','角色')) for c in turn_cards)}】"
        if not eff_user_text and clean_video_ids:
            eff_user_text = "【附带视频】"
        if not eff_user_text and raw_images:
            eff_user_text = "【附带图片】"
        if not eff_user_text and mode == "group_turn" and speaker_card:
            eff_user_text = f"请「{speaker_card['name']}」结合当前局势自然接话并推动剧情。"
        if not eff_user_text:
            raise HTTPException(status_code=400, detail="消息内容不能为空")

        opt_imgs = await optimize_images_async([im for im in raw_images if im])
        client_fallback_video_frames = await optimize_images_async(
            [im for im in (video_frame_images or [])[:36] if im],
            max_dim=640,
            quality=74,
            min_bytes=45_000,
        )
        asset_ids = await auto_save_images_to_gallery_async(username, opt_imgs)
        media_asset_ids = list(dict.fromkeys(asset_ids + clean_video_ids))
        valid_ids = {m["id"] for m in msgs if isinstance(m, dict) and m.get("id")}
        cand_parent = chat.get("active_node_id") or ""
        parent_id = cand_parent if (cand_parent and cand_parent in valid_ids) else (msgs[-1]["id"] if msgs else "")
        user_display_base = eff_user_text
        if not dice_roll and rule_engine.get("enabled") and rule_engine.get("judgment_enabled", True):
            auto_dice_roll = evaluate_rule_engine_roll(
                rule_engine,
                eff_user_text,
                msgs,
                prev_state,
                chat.get("variables"),
            )
        user_node_id = db.append_node(
            chat_id=chat_id,
            parent_id=parent_id,
            role="user",
            content=eff_user_text,
            prompt_content=eff_user_text,
            state_snapshot=prev_state,
            dice_rolls=[dice_roll] if dice_roll else ([auto_dice_roll] if auto_dice_roll else []),
            media_asset_ids=media_asset_ids,
            character_cards=turn_cards,
        )
        chat_for_prompt = chat
        turn_imgs = opt_imgs
        turn_video_ids = clean_video_ids

    if mode in ("swipe", "regenerate") and not dice_roll and rule_engine.get("enabled") and rule_engine.get("judgment_enabled", True):
        auto_dice_roll = evaluate_rule_engine_roll(
            rule_engine,
            eff_user_text,
            chat_for_prompt.get("messages") or [],
            prev_state,
            chat_for_prompt.get("variables"),
        )
    hidden_system_directive = format_rule_engine_directive(auto_dice_roll, rule_engine) if auto_dice_roll else None

    event_queue: asyncio.Queue[Optional[Dict[str, Any]]] = asyncio.Queue()

    async def _worker() -> None:
        collected: List[str] = []
        thinking_buf: List[str] = []
        cache_hits = 0
        will_auto_summarize = False
        try:
            turn_video_bundles: List[Dict[str, Any]] = []
            eff_prompt_text = eff_user_text
            worker_turn_imgs = list(turn_imgs)

            if turn_video_ids:
                v_status = "正在处理视频画面与音频识别..."
                ACTIVE_STATUS_TEXT[chat_id] = v_status
                await event_queue.put({"status": v_status})
                for vid in turn_video_ids:
                    await ensure_video_processed_async(username, vid)
                    bundle = await asyncio.to_thread(load_video_prompt_bundle, username, vid)
                    if bundle and (bundle.get("frames") or bundle.get("audio_base64") or bundle.get("transcript")):
                        turn_video_bundles.append(bundle)

                if turn_video_bundles:
                    v_summaries = [format_video_text_summary(b) for b in turn_video_bundles]
                    if user_node_id and mode != "swipe":
                        frozen_u = "\n\n".join([user_display_base] + v_summaries).strip()
                        db.update_active_swipe_content(chat_id, user_node_id, user_display_base, frozen_u)
                elif client_fallback_video_frames:
                    worker_turn_imgs.extend(client_fallback_video_frames)
                    if "视频" not in eff_prompt_text:
                        eff_prompt_text = f"{eff_prompt_text}\n（附带上传视频的关键帧截图，按时间顺序）"
            elif client_fallback_video_frames:
                worker_turn_imgs.extend(client_fallback_video_frames)
                if "视频" not in eff_prompt_text:
                    eff_prompt_text = f"{eff_prompt_text}\n（附带上传视频的关键帧截图，按时间顺序）"

            api_messages, prompt_log_snap, _ = await assemble_kv_friendly_prompt(
                db=db,
                username=username,
                project_data=proj,
                chat_data=chat_for_prompt,
                settings=settings,
                user_display_text=eff_prompt_text,
                turn_images=worker_turn_imgs,
                turn_char_cards=turn_cards,
                active_state=prev_state,
                dice_telemetry=dice_telemetry,
                speaker_card=speaker_card,
                model_id=eff_model,
                turn_video_bundles=turn_video_bundles,
                completion_params=params,
                hidden_system_directive=hidden_system_directive,
                auto_dice_roll=auto_dice_roll,
                endpoint=ep,
            )
            db.save_prompt_log(chat_id, user_node_id, prompt_log_snap)
            if auto_dice_roll:
                await event_queue.put({"dice_roll": auto_dice_roll})

            if ep["is_local"]:
                async def _cb(msg: str) -> None:
                    ACTIVE_STATUS_TEXT[chat_id] = msg
                    await event_queue.put({"status": msg})

                diag = await ensure_local_engine_ready(
                    eff_model, ep["local_meta"], settings=settings, status_callback=_cb
                )
                if diag:
                    err_obj = {"error": diag.get("message") or "本地引擎未就绪", "diagnosis": diag}
                    ACTIVE_LAST_ERROR[chat_id] = err_obj
                    await event_queue.put(err_obj)
                    return
                if ep.get("local_meta", {}).get("base_url"):
                    ep["base_url"] = ep["local_meta"]["base_url"]

            live_ctx_win = context_guard.compute_effective_context_window(
                settings,
                proj,
                model_id=eff_model,
                endpoint=ep,
                completion_params=params,
                chat_params=chat_params,
            )
            if prompt_log_snap["estimated_context_tokens"] > live_ctx_win["prompt_budget_tokens"]:
                api_messages, prompt_log_snap, _ = await assemble_kv_friendly_prompt(
                    db=db,
                    username=username,
                    project_data=proj,
                    chat_data=chat_for_prompt,
                    settings=settings,
                    user_display_text=eff_prompt_text,
                    turn_images=worker_turn_imgs,
                    turn_char_cards=turn_cards,
                    active_state=prev_state,
                    dice_telemetry=dice_telemetry,
                    speaker_card=speaker_card,
                    model_id=eff_model,
                    turn_video_bundles=turn_video_bundles,
                    completion_params=params,
                    hidden_system_directive=hidden_system_directive,
                    auto_dice_roll=auto_dice_roll,
                    endpoint=ep,
                    engine_max_tokens_override=live_ctx_win["engine_max_tokens"],
                )
                db.save_prompt_log(chat_id, user_node_id, prompt_log_snap)

            req_params = dict(params)
            req_params["max_tokens"] = context_guard.clamp_output_max_tokens(
                safe_int(params.get("max_tokens"), 8192),
                safe_int(prompt_log_snap.get("estimated_context_tokens"), 0),
                safe_int(live_ctx_win.get("effective_max_tokens"), 0),
                is_local=bool(ep["is_local"]),
            )

            allow_vision = bool(ep.get("supports_vision", True))
            allow_audio = bool(ep.get("supports_audio", False))
            cur_msgs = sanitize_messages_for_model(api_messages, allow_vision, allow_audio)
            proxy = (settings.get("proxy") or "").strip() if settings.get("use_proxy") else None
            is_en_ui = str((settings or {}).get("language") or "zh-CN").lower().startswith("en")
            cur_think_enabled = think_enabled
            retried_without_think = False
            body_loop_hit = False

            for _attempt in range(3):
                try:
                    in_think_stream = False
                    think_chars = 0
                    raw_think_chars = 0
                    max_think_chars = max(16000, int(thinking_budget * 8)) if cur_think_enabled else 0
                    hard_think_chars = max(24000, int(thinking_budget * 14)) if cur_think_enabled else 0
                    has_any_token = False
                    has_body_text = False
                    last_token_at = time.monotonic()
                    think_overflow_notified = False
                    think_loop_hit = False
                    body_loop_hit = False
                    stalled_in_think = False
                    think_loop_check_next = 400

                    aiter = stream_via_endpoint(
                        endpoint=ep,
                        messages=cur_msgs,
                        params=req_params,
                        proxy_url=proxy,
                        think_enabled=cur_think_enabled,
                        thinking_budget=thinking_budget,
                        chat_id=chat_id,
                    ).__aiter__()
                    try:
                        while True:
                            wait_limit = (
                                STREAM_FIRST_TOKEN_TIMEOUT
                                if not has_any_token
                                else (STREAM_LOCAL_CHUNK_IDLE_TIMEOUT if ep.get("is_local") else STREAM_CHUNK_IDLE_TIMEOUT)
                            )
                            elapsed = time.monotonic() - last_token_at
                            if elapsed >= wait_limit:
                                if not has_body_text:
                                    stalled_in_think = True
                                break
                            rem_wait = max(0.05, wait_limit - elapsed)
                            try:
                                delta = await asyncio.wait_for(aiter.__anext__(), timeout=rem_wait)
                            except StopAsyncIteration:
                                break
                            except asyncio.TimeoutError:
                                if not has_body_text:
                                    stalled_in_think = True
                                break

                            if GEN_SEQ.get(chat_id) != my_seq:
                                return
                            if delta.cache_read_tokens:
                                cache_hits = max(cache_hits, delta.cache_read_tokens)
                            if delta.thinking or delta.text:
                                has_any_token = True
                                last_token_at = time.monotonic()
                            if delta.thinking:
                                ACTIVE_STATUS_TEXT.pop(chat_id, None)
                                thinking_buf.append(delta.thinking)
                                raw_think_chars += len(delta.thinking)
                                if cur_think_enabled and think_chars < max_think_chars:
                                    if not in_think_stream:
                                        in_think_stream = True
                                        collected.append("<think>\n")
                                        await event_queue.put({"chunk": "<think>\n"})
                                    collected.append(delta.thinking)
                                    think_chars += len(delta.thinking)
                                    ACTIVE_PARTIAL_TEXT[chat_id] = "".join(collected)
                                    await event_queue.put({"chunk": delta.thinking})
                                elif cur_think_enabled and think_chars >= max_think_chars and not think_overflow_notified:
                                    think_overflow_notified = True
                                    if in_think_stream:
                                        collected.append("\n…")
                                        ACTIVE_PARTIAL_TEXT[chat_id] = "".join(collected)
                                        await event_queue.put({"chunk": "\n…"})
                                    t_status = "Model is still reasoning..." if is_en_ui else "模型深度思考中，等待正文输出..."
                                    ACTIVE_STATUS_TEXT[chat_id] = t_status
                                    await event_queue.put({"status": t_status})
                                if not has_body_text and raw_think_chars >= think_loop_check_next:
                                    think_loop_check_next = raw_think_chars + 240
                                    _, t_looped = detect_and_trim_stream_loop("".join(thinking_buf))
                                    if t_looped or (hard_think_chars > 0 and raw_think_chars >= hard_think_chars):
                                        think_loop_hit = True
                                        break
                            if delta.text:
                                has_body_text = True
                                ACTIVE_STATUS_TEXT.pop(chat_id, None)
                                if in_think_stream:
                                    in_think_stream = False
                                    collected.append("\n</think>\n\n")
                                    await event_queue.put({"chunk": "\n</think>\n\n"})
                                collected.append(delta.text)
                                await event_queue.put({"chunk": delta.text})
                                cur_full = "".join(collected)
                                ACTIVE_PARTIAL_TEXT[chat_id] = cur_full
                                if len(cur_full) % 200 < len(delta.text):
                                    trimmed, looped = detect_and_trim_stream_loop(cur_full)
                                    if looped:
                                        body_loop_hit = True
                                        collected = [trimmed]
                                        ACTIVE_PARTIAL_TEXT[chat_id] = trimmed
                                        await event_queue.put({"replace": trimmed})
                                        break
                        if in_think_stream:
                            collected.append("\n</think>\n\n")
                            await event_queue.put({"chunk": "\n</think>\n\n"})
                    finally:
                        aclose = getattr(aiter, "aclose", None)
                        if aclose is not None:
                            try:
                                await aclose()
                            except Exception:
                                pass

                    raw_candidate = strip_distilled_artifact_tags("".join(collected)).strip()
                    visible_body = strip_thinking_blocks(raw_candidate).strip()
                    if (think_loop_hit or stalled_in_think or not visible_body) and cur_think_enabled and not retried_without_think:
                        retried_without_think = True
                        cur_think_enabled = False
                        collected.clear()
                        thinking_buf.clear()
                        ACTIVE_PARTIAL_TEXT[chat_id] = ""
                        await event_queue.put({"replace": ""})
                        retry_status = (
                            "Reasoning stalled or produced no reply, retrying in direct mode..."
                            if is_en_ui
                            else "思考过程卡住或未输出正文，正在自动切换直出模式重试..."
                        )
                        ACTIVE_STATUS_TEXT[chat_id] = retry_status
                        await event_queue.put({"status": retry_status})
                        continue
                    if stalled_in_think and not visible_body:
                        err_msg = (
                            "Model response timed out with no visible reply. Please retry or disable Thinking."
                            if is_en_ui
                            else "模型响应超时且未输出正文，请重试或关闭「思考」"
                        )
                        ACTIVE_LAST_ERROR[chat_id] = {"error": err_msg}
                        await event_queue.put({"error": err_msg})
                        return
                    break
                except httpx.HTTPStatusError as he:
                    if he.response.status_code in (400, 422) and not collected:
                        if allow_audio:
                            allow_audio = False
                            cur_msgs = sanitize_messages_for_model(api_messages, allow_vision, allow_audio)
                            msg_retry = "当前模型不支持直传音频流，已保留画面与音频文字识别重试..."
                            ACTIVE_STATUS_TEXT[chat_id] = msg_retry
                            await event_queue.put({"status": msg_retry})
                            continue
                        if allow_vision:
                            allow_vision = False
                            cur_msgs = sanitize_messages_for_model(api_messages, allow_vision, allow_audio)
                            msg_retry = "当前模型不支持图片输入，已自动切换纯文本重试..."
                            ACTIVE_STATUS_TEXT[chat_id] = msg_retry
                            await event_queue.put({"status": msg_retry})
                            continue
                    ACTIVE_LAST_ERROR[chat_id] = {"error": str(he)}
                    await event_queue.put({"error": str(he)})
                    return

            raw_final = strip_distilled_artifact_tags("".join(collected)).strip()
            visible_final = strip_thinking_blocks(raw_final).strip()
            if not raw_final:
                err_empty = "Model returned no text, please retry" if is_en_ui else "模型未返回有效文本，请重试"
                ACTIVE_LAST_ERROR[chat_id] = {"error": err_empty}
                await event_queue.put({"error": err_empty})
                return
            if not visible_final:
                err_think_only = (
                    "Model only produced reasoning without a visible reply. Please retry or disable Thinking."
                    if is_en_ui
                    else "模型仅输出了思考过程，未生成正文，请重试或关闭「思考」"
                )
                ACTIVE_LAST_ERROR[chat_id] = {"error": err_think_only}
                await event_queue.put({"error": err_think_only})
                return

            if not body_loop_hit and mode in ("send", "regenerate", "swipe", "group_turn"):
                prev_assts = [
                    str(m.get("content") or "")
                    for m in (chat_for_prompt.get("messages") or [])
                    if m.get("role") == "assistant"
                ][-4:]
                trunc_kind = detect_missing_panel_truncation(
                    visible_final,
                    prev_assistant_texts=prev_assts,
                    user_text=eff_user_text,
                    is_free_chat=is_free_chat_project(proj),
                )
                if trunc_kind:
                    cont_status = (
                        "Detected truncated panel/choices, auto-completing..."
                        if is_en_ui
                        else "检测到状态面板或行动选项截断，正在自动补全..."
                    )
                    ACTIVE_STATUS_TEXT[chat_id] = cont_status
                    await event_queue.put({"status": cont_status})

                    if trunc_kind == "missing_panel":
                        cont_prompt = (
                            "Continue immediately after your narrative above and output ALL missing structured status panels "
                            "(including all <details> sections such as Protagonist Info, NPC Info, System Panel, Memory) and Recommended Actions. "
                            "Do NOT repeat any narrative prose; start directly with the first <details> or status block."
                            if is_en_ui
                            else "请紧接上文直接补全本回合缺失的全部状态面板（包括所有 <details> 折叠区块：主角信息、NPC信息、系统面板、记忆区等）与行动推荐列表。严禁重复上文正文，直接从第一个 <details> 或状态面板开始输出。"
                        )
                    else:
                        cont_prompt = (
                            "Your output above was cut off mid-panel. Resume seamlessly from the exact cutoff point to finish the remaining panel fields, "
                            "close all </details> tags, and output Recommended Actions. Do NOT repeat previously output text."
                            if is_en_ui
                            else "上文在状态面板中途被截断。请严格从截断处无缝续写剩余未完成的面板内容、闭合所有 </details> 标签，并补全行动推荐列表。严禁重复已输出的内容。"
                        )

                    cont_msgs = list(cur_msgs) + [
                        {"role": "assistant", "content": visible_final},
                        {"role": "user", "content": cont_prompt},
                    ]
                    cont_params = dict(req_params)
                    cont_est_prompt = safe_int(prompt_log_snap.get("estimated_context_tokens"), 0) + estimate_tokens(visible_final) + 120
                    cont_params["max_tokens"] = context_guard.clamp_output_max_tokens(
                        min(safe_int(req_params.get("max_tokens"), 4096), 4096),
                        cont_est_prompt,
                        safe_int(live_ctx_win.get("effective_max_tokens"), 0),
                        is_local=bool(ep["is_local"]),
                    )

                    cont_added = False
                    try:
                        cont_aiter = stream_via_endpoint(
                            endpoint=ep,
                            messages=cont_msgs,
                            params=cont_params,
                            proxy_url=proxy,
                            think_enabled=False,
                            thinking_budget=0,
                            chat_id=chat_id,
                        ).__aiter__()
                        cont_has_tok = False
                        cont_last_at = time.monotonic()
                        try:
                            while True:
                                wait_lim = (
                                    STREAM_FIRST_TOKEN_TIMEOUT
                                    if not cont_has_tok
                                    else (STREAM_LOCAL_CHUNK_IDLE_TIMEOUT if ep.get("is_local") else STREAM_CHUNK_IDLE_TIMEOUT)
                                )
                                elapsed_c = time.monotonic() - cont_last_at
                                if elapsed_c >= wait_lim:
                                    break
                                rem_c = max(0.05, wait_lim - elapsed_c)
                                try:
                                    delta_c = await asyncio.wait_for(cont_aiter.__anext__(), timeout=rem_c)
                                except (StopAsyncIteration, asyncio.TimeoutError):
                                    break
                                if GEN_SEQ.get(chat_id) != my_seq:
                                    return
                                if delta_c.cache_read_tokens:
                                    cache_hits = max(cache_hits, delta_c.cache_read_tokens)
                                if delta_c.thinking or delta_c.text:
                                    cont_has_tok = True
                                    cont_last_at = time.monotonic()
                                if delta_c.text:
                                    if not cont_added:
                                        cont_added = True
                                        ACTIVE_STATUS_TEXT.pop(chat_id, None)
                                        cur_joined = "".join(collected)
                                        if cur_joined and not cur_joined.endswith("\n"):
                                            sep = "\n\n" if trunc_kind == "missing_panel" else "\n"
                                            collected.append(sep)
                                            await event_queue.put({"chunk": sep})
                                    collected.append(delta_c.text)
                                    await event_queue.put({"chunk": delta_c.text})
                                    cur_full_c = "".join(collected)
                                    ACTIVE_PARTIAL_TEXT[chat_id] = cur_full_c
                                    if len(cur_full_c) % 200 < len(delta_c.text):
                                        trimmed_c, looped_c = detect_and_trim_stream_loop(cur_full_c)
                                        if looped_c:
                                            collected = [trimmed_c]
                                            ACTIVE_PARTIAL_TEXT[chat_id] = trimmed_c
                                            await event_queue.put({"replace": trimmed_c})
                                            break
                        finally:
                            ACTIVE_STATUS_TEXT.pop(chat_id, None)
                            aclose_c = getattr(cont_aiter, "aclose", None)
                            if aclose_c is not None:
                                try:
                                    await aclose_c()
                                except Exception:
                                    pass
                    except asyncio.CancelledError:
                        raise
                    except Exception as cont_exc:
                        logger.warning("Panel auto-continuation failed for chat %s: %s", chat_id, cont_exc)

                    if cont_added:
                        raw_final = strip_distilled_artifact_tags("".join(collected)).strip()
                        visible_final = strip_thinking_blocks(raw_final).strip()

            final_text, _ = apply_regex_scripts(raw_final, proj.get("regex_scripts"), target_scope=1, only_persistent=True)
            think_extracted, _ = extract_thinking_block(final_text)
            new_state, state_patch = apply_ai_output_to_state(prev_state, final_text)
            new_state, _ = apply_rule_engine_stats_to_state(new_state, rule_engine, ai_text=final_text, is_init=False)
            frozen_prompt = build_prompt_frozen_content(final_text)
            choices = extract_action_choices(final_text)
            trig_wb = prompt_log_snap.get("triggered_worldbooks") or []
            trig_cgs, _ = evaluate_cg_book(proj, f"{eff_user_text}\n{final_text}", final_text)

            if mode == "swipe" and target_node_id:
                sw_idx = db.add_swipe(
                    chat_id,
                    target_node_id,
                    final_text,
                    frozen_prompt,
                    thinking=think_extracted,
                    state_snapshot=new_state,
                    state_patch=state_patch or {},
                    dice_rolls=[auto_dice_roll] if auto_dice_roll else [],
                    triggered_worldbooks=trig_wb,
                    triggered_cgs=trig_cgs,
                    suggested_questions=choices,
                    activate=True,
                )
                saved_msg_id = target_node_id
            else:
                saved_msg_id = db.append_node(
                    chat_id=chat_id,
                    parent_id=user_node_id,
                    role="assistant",
                    content=final_text,
                    prompt_content=frozen_prompt,
                    thinking=think_extracted,
                    speaker_card_id=str(speaker_card.get("id") or "") if speaker_card else "",
                    speaker_name=str(speaker_card.get("name") or "") if speaker_card else "",
                    state_snapshot=new_state,
                    state_patch=state_patch or {},
                    dice_rolls=[auto_dice_roll] if (mode == "regenerate" and auto_dice_roll) else [],
                    triggered_worldbooks=trig_wb,
                    triggered_cgs=trig_cgs,
                    suggested_questions=choices,
                )
                sw_idx = 0

            if mode in ("send", "regenerate", "group_turn") and context_guard.is_auto_summarize_enabled(
                settings, proj, auto_summarize_override, chat_params=chat_params
            ):
                post_chat = db.get_chat_full(chat_id) or {}
                post_msgs = post_chat.get("messages") or []
                post_sum_cnt = safe_int(post_chat.get("summarized_count"), 0)
                use_global_c = bool(proj.get("use_global_params", True))
                comp_c = dict(proj.get("completion_params") or {})
                post_cp = post_chat.get("chat_params") if isinstance(post_chat.get("chat_params"), dict) else chat_params
                eff_ctx_mode = str(
                    post_cp.get("context_mode")
                    or (comp_c.get("context_mode") if not use_global_c else None)
                    or settings.get("context_mode")
                    or comp_c.get("context_mode")
                    or "tokens"
                )
                eff_max_turns = max(
                    1,
                    safe_int(
                        post_cp.get("context")
                        if post_cp.get("context") is not None
                        else comp_c.get("context", proj.get("max_context_turns", 96)),
                        96,
                    ),
                )
                eff_keep_recent = max(
                    2,
                    safe_int(
                        post_cp.get("keep_recent_messages")
                        if post_cp.get("keep_recent_messages") is not None
                        else (
                            (comp_c.get("keep_recent_messages") if not use_global_c else None)
                            or settings.get("keep_recent_messages")
                            or comp_c.get("keep_recent_messages")
                        ),
                        6,
                    ),
                )
                post_est_tok = safe_int(prompt_log_snap.get("estimated_context_tokens"), 0) + estimate_tokens(
                    frozen_prompt
                )
                will_auto_summarize = context_guard.should_auto_summarize(
                    total_messages=len(post_msgs),
                    summarized_count=post_sum_cnt,
                    estimated_tokens=post_est_tok,
                    context_window=live_ctx_win,
                    context_mode=eff_ctx_mode,
                    max_turns=eff_max_turns,
                    keep_recent_messages=eff_keep_recent,
                    enabled=True,
                )

            await event_queue.put(
                {
                    "done": True,
                    "msg_id": saved_msg_id,
                    "user_msg_id": user_node_id,
                    "swipe_idx": sw_idx,
                    "state": new_state,
                    "state_patch": state_patch,
                    "choices": choices,
                    "triggered_worldbooks": trig_wb,
                    "triggered_cgs": trig_cgs,
                    "cache_read_tokens": cache_hits,
                    "immutable_prefix_tokens": prompt_log_snap.get("immutable_prefix_tokens", 0),
                    "auto_summarize_scheduled": will_auto_summarize,
                }
            )
        except asyncio.CancelledError:
            reason = CANCEL_REASON.get(chat_id, "")
            partial = "".join(collected).strip()
            if partial and mode != "swipe" and reason != "superseded":
                if "<think>" in partial and "</think>" not in partial:
                    partial = f"{partial}\n</think>"
                partial_visible = strip_thinking_blocks(partial).strip()
                if partial_visible:
                    db.append_node(
                        chat_id=chat_id,
                        parent_id=user_node_id,
                        role="assistant",
                        content=partial,
                        prompt_content=build_prompt_frozen_content(partial),
                        state_snapshot=prev_state,
                        interrupted=True,
                    )
        except Exception as exc:
            logger.exception("Generation error for chat %s: %s", chat_id, exc)
            err_msg = str(exc).strip() or type(exc).__name__
            ACTIVE_LAST_ERROR[chat_id] = {"error": err_msg}
            await event_queue.put({"error": err_msg})
        finally:
            cur_task = asyncio.current_task()
            if ACTIVE_BG_TASKS.get(chat_id) is cur_task:
                ACTIVE_BG_TASKS.pop(chat_id, None)
            if GEN_SEQ.get(chat_id) == my_seq:
                ACTIVE_PARTIAL_TEXT.pop(chat_id, None)
                ACTIVE_STATUS_TEXT.pop(chat_id, None)
                CANCEL_REASON.pop(chat_id, None)
            if will_auto_summarize and GEN_SEQ.get(chat_id) == my_seq:
                async def _bg_auto_summarize() -> None:
                    try:
                        await run_chat_summarization(
                            username=username,
                            chat_id=chat_id,
                            model_id=eff_model,
                            is_auto=True,
                        )
                    except asyncio.CancelledError:
                        pass
                    except Exception as exc:
                        logger.warning("Background auto-summarize failed for %s: %s", chat_id, exc)
                    finally:
                        cur_task = ACTIVE_SUMMARIZE_TASKS.get(chat_id)
                        if cur_task is asyncio.current_task():
                            ACTIVE_SUMMARIZE_TASKS.pop(chat_id, None)

                ACTIVE_SUMMARIZE_TASKS[chat_id] = asyncio.create_task(_bg_auto_summarize())
            await event_queue.put(None)

    ACTIVE_BG_TASKS[chat_id] = asyncio.create_task(_worker())

    async def _sse_gen():
        yield ": connected\n\n"
        while True:
            try:
                ev = await asyncio.wait_for(event_queue.get(), timeout=12.0)
            except asyncio.TimeoutError:
                yield ": ping\n\n"
                continue
            if ev is None:
                break
            yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        _sse_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/api/chat/stream")
async def chat_stream(req: SendMessageRequest, username: str = Depends(get_current_user)):
    cid = sanitize_id(req.chat_id)
    imgs = [x for x in (req.images_base64 or []) if x]
    if not imgs and req.image_base64:
        imgs = [req.image_base64]
    return await stream_trpg_generation(
        username=username,
        chat_id=cid,
        user_text=req.content or "",
        model_id=req.model or "",
        raw_images=imgs,
        turn_cards=req.character_cards or [],
        mode="regenerate" if req.regenerate else "send",
        target_node_id=sanitize_id(req.target_user_msg_id) if req.target_user_msg_id else None,
        dice_roll=req.dice_roll,
        cot_override=req.cot_enabled,
        video_ids=req.video_ids or [],
        video_frame_images=req.video_frame_images or [],
        auto_summarize_override=req.auto_summarize,
    )
