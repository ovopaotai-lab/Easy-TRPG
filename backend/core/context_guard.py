# -*- coding: utf-8 -*-
"""Effective context-window anti-overflow guard and background auto-summarization trigger rules."""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, Optional

from backend.config import DEFAULT_SUMMARIZE_PROMPT, DEFAULT_SUMMARIZE_PROMPT_EN, ENGINE_LOGS_DIR, safe_float, safe_int
from backend.engines.hardware import get_hardware_snapshot_sync

logger = logging.getLogger("easy_trpg.context_guard")


def _extract_strata_cfg_ctx(model_id: str) -> int:
    """Read `--max-context` from the newest matching Strata launch config if present."""
    try:
        if not ENGINE_LOGS_DIR.is_dir():
            return 0
        cfgs = sorted(
            ENGINE_LOGS_DIR.glob("strata-cfg-*.json"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        if not cfgs:
            return 0
        raw_mid = str(model_id or "").strip().lower()
        clean_mid = raw_mid.split("/", 1)[-1]
        for cfg_path in cfgs[:5]:
            try:
                data = json.loads(cfg_path.read_text(encoding="utf-8", errors="ignore"))
            except Exception:
                continue
            mname = str(data.get("model_name") or "").strip().lower()
            if clean_mid and mname and (mname not in clean_mid and clean_mid not in mname):
                continue
            args = data.get("args") or []
            if isinstance(args, list):
                for idx, tok in enumerate(args):
                    if str(tok) == "--max-context" and idx + 1 < len(args):
                        val = safe_int(args[idx + 1], 0)
                        if val >= 4096:
                            return val
    except Exception as exc:
        logger.debug("Failed reading strata-cfg max-context: %s", exc)
    return 0


def resolve_local_engine_ctx_limit(
    model_id: str,
    settings: Dict[str, Any],
    endpoint: Optional[Dict[str, Any]] = None,
) -> int:
    """
    Return the effective token context cap of the active/target local engine,
    or 0 for remote/Ollama endpoints that have no local hardware clamp here.
    """
    eff_model = str(model_id or (settings or {}).get("model") or "").strip()
    low_model = eff_model.lower()

    meta: Dict[str, Any] = {}
    if isinstance(endpoint, dict):
        if not endpoint.get("is_local", False):
            return 0
        meta = dict(endpoint.get("local_meta") or {})
        engine = str(endpoint.get("engine") or meta.get("engine") or "").strip().lower()
    else:
        from backend.engines.supervisor import get_discovered_models_snapshot

        snap = get_discovered_models_snapshot()
        meta = dict(snap.get(eff_model) or {})
        is_local = low_model.startswith("local/") or bool(meta)
        if not is_local:
            return 0
        engine = str(meta.get("engine") or "").strip().lower()

    if not engine:
        if "flash-next" in low_model or "strata" in low_model:
            engine = "strata"
        else:
            engine = "llama"

    if engine == "ollama":
        return 0

    low_spec_mode = str((settings or {}).get("low_spec_mode") or "auto").lower()

    if engine == "strata":
        from backend.engines import strata_manager

        active_ctx = safe_int(getattr(strata_manager, "ACTIVE_STRATA_CTX", 0), 0)
        if active_ctx >= 4096:
            return active_ctx

        cfg_ctx = _extract_strata_cfg_ctx(eff_model)
        if cfg_ctx >= 4096:
            return cfg_ctx

        if low_spec_mode == "on":
            return 16384

        hw = get_hardware_snapshot_sync(use_cache=True)
        v_tot = int(hw.get("vram_total_mib") or 0)
        v_free = int(hw.get("vram_free_mib") or 0)
        # If VRAM is already occupied by the resident engine, use 90% of total VRAM as effective ceiling
        eff_vram = max(v_free, int(v_tot * 0.90)) if v_tot > 0 else 0
        if eff_vram >= 28000:
            return 98304
        if eff_vram >= 18000:
            return 65536
        if eff_vram >= 12000:
            return 32768
        return 16384

    # llama.cpp local server
    from backend.engines import llama_manager

    active_llama_ctx = safe_int(getattr(llama_manager, "ACTIVE_LLAMA_CTX", 0), 0)
    if active_llama_ctx >= 4096:
        par = max(1, safe_int(getattr(llama_manager, "ACTIVE_LLAMA_PARALLEL", 1), 1))
        return max(4096, active_llama_ctx // par)

    hw = get_hardware_snapshot_sync(use_cache=True)
    vram_mib = int(hw.get("vram_total_mib") or 0)
    ram_gib = int(hw.get("ram_total_gib") or 0)
    has_gpu = bool(hw.get("has_nvidia") or hw.get("has_vulkan"))
    is_low_spec = (low_spec_mode == "on") or (
        low_spec_mode == "auto" and (not has_gpu or vram_mib <= 10240 or ram_gib <= 16)
    )
    if is_low_spec or (hw.get("has_nvidia") and vram_mib <= 6500):
        return 8192
    if hw.get("has_nvidia") and vram_mib <= 10500:
        return 16384
    if hw.get("has_nvidia") and vram_mib <= 14500:
        return 32768
    if hw.get("has_nvidia") and vram_mib <= 18500:
        return 65536
    return 98304


def compute_effective_context_window(
    settings: Dict[str, Any],
    project_data: Optional[Dict[str, Any]] = None,
    *,
    model_id: str = "",
    endpoint: Optional[Dict[str, Any]] = None,
    completion_params: Optional[Dict[str, Any]] = None,
    engine_max_tokens_override: int = 0,
    chat_params: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Compute effective prompt/output/auto-summarize token budgets clamped to local engine caps."""
    proj = project_data or {}
    cfg_settings = settings or {}
    proj_comp = proj.get("completion_params") or {}
    use_global = bool(proj.get("use_global_params", True))
    c_params = chat_params if isinstance(chat_params, dict) else {}

    chat_ctx_k = safe_int(c_params.get("max_context_k"), 0) if c_params.get("max_context_k") is not None else 0
    if chat_ctx_k > 0:
        configured_k = chat_ctx_k
    elif use_global:
        configured_k = safe_int(
            cfg_settings.get("max_context_k"),
            safe_int(proj_comp.get("max_context_k"), 96),
        )
    else:
        configured_k = safe_int(
            proj_comp.get("max_context_k"),
            safe_int(cfg_settings.get("max_context_k"), 96),
        )
    configured_k = max(4, configured_k)
    configured_max_tokens = configured_k * 1024

    eff_model = str(model_id or cfg_settings.get("model") or "").strip()
    engine_max_tokens = (
        int(engine_max_tokens_override)
        if engine_max_tokens_override > 0
        else resolve_local_engine_ctx_limit(eff_model, cfg_settings, endpoint=endpoint)
    )
    if engine_max_tokens > 0:
        effective_max_tokens = max(4096, min(configured_max_tokens, engine_max_tokens))
    else:
        effective_max_tokens = configured_max_tokens
    clamped_by_engine = bool(engine_max_tokens > 0 and engine_max_tokens < configured_max_tokens)

    req_out_raw = (
        c_params.get("max_tokens")
        if c_params.get("max_tokens") is not None
        else (
            (completion_params or {}).get("max_tokens")
            if (completion_params or {}).get("max_tokens") is not None
            else (
                proj_comp.get("max_tokens")
                if (not use_global and proj_comp.get("max_tokens") is not None)
                else cfg_settings.get("max_tokens")
            )
        )
    )
    max_output_tokens = max(512, safe_int(req_out_raw, 4096))
    output_reserve_tokens = min(
        max(1024, max_output_tokens),
        max(1024, int(effective_max_tokens * 0.25)),
    )
    prompt_budget_tokens = max(2048, effective_max_tokens - output_reserve_tokens)
    sum_ratio = resolve_auto_summarize_ratio(cfg_settings, proj, chat_params=c_params)
    auto_summarize_threshold_tokens = max(2048, int(prompt_budget_tokens * sum_ratio))

    return {
        "configured_max_tokens": configured_max_tokens,
        "engine_max_tokens": engine_max_tokens,
        "effective_max_tokens": effective_max_tokens,
        "clamped_by_engine": clamped_by_engine,
        "output_reserve_tokens": output_reserve_tokens,
        "prompt_budget_tokens": prompt_budget_tokens,
        "auto_summarize_ratio": round(sum_ratio, 2),
        "auto_summarize_threshold_tokens": auto_summarize_threshold_tokens,
    }


def resolve_auto_summarize_ratio(
    settings: Optional[Dict[str, Any]] = None,
    project_data: Optional[Dict[str, Any]] = None,
    chat_params: Optional[Dict[str, Any]] = None,
) -> float:
    """Resolve effective auto-summarize trigger ratio in [0.45, 0.95] (chat > project > global)."""
    proj = project_data or {}
    cfg = settings or {}
    c_params = chat_params if isinstance(chat_params, dict) else {}
    c_ratio = safe_float(c_params.get("auto_summarize_ratio"), 0.0)
    if c_ratio > 0.0:
        return max(0.45, min(0.95, c_ratio))
    p_ratio = safe_float(proj.get("auto_summarize_ratio"), 0.0)
    if p_ratio > 0.0:
        return max(0.45, min(0.95, p_ratio))
    s_ratio = safe_float(cfg.get("auto_summarize_ratio"), 0.75)
    if s_ratio <= 0.0:
        s_ratio = 0.75
    return max(0.45, min(0.95, s_ratio))


def build_summarize_prompt(
    base_summary: str,
    transcript: str,
    settings: Optional[Dict[str, Any]] = None,
    project_data: Optional[Dict[str, Any]] = None,
) -> str:
    """Build summarization prompt allowing project > global > default override."""
    proj = project_data or {}
    cfg = settings or {}
    is_en = str(cfg.get("language") or "zh-CN").lower().startswith("en")
    custom = str(proj.get("summarize_prompt") or "").strip() or str(cfg.get("summarize_prompt") or "").strip()
    clean_base = str(base_summary or "").strip()

    if custom:
        if "{{transcript}}" in custom or "{{existing_summary}}" in custom:
            out = custom.replace("{{existing_summary}}", clean_base or ("(None)" if is_en else "（无）"))
            if "{{transcript}}" in out:
                return out.replace("{{transcript}}", transcript)
            return f"{out.rstrip()}\n\n{transcript}"
        if clean_base:
            lbl_sum = "[Existing Summary]" if is_en else "【已有前情摘要】"
            lbl_seg = "[New Story Segment]" if is_en else "【新增剧情片段】"
            return (
                f"{custom}\n\n"
                f"{lbl_sum}\n{clean_base}\n\n{lbl_seg}\n{transcript}"
            )
        return f"{custom}\n\n{transcript}"

    if is_en:
        if clean_base:
            return (
                f"{DEFAULT_SUMMARIZE_PROMPT_EN}\n\n"
                f"[Existing Summary]\n{clean_base}\n\n[New Story Segment]\n{transcript}"
            )
        return (
            "Compress the following story transcript into a concise recap under 350 words. "
            "Preserve key events, character stats/injuries, inventory changes, NPC bonds, and unresolved hooks:\n\n"
            f"{transcript}"
        )

    if clean_base:
        return (
            f"{DEFAULT_SUMMARIZE_PROMPT}\n\n"
            f"【已有前情摘要】\n{clean_base}\n\n【新增剧情片段】\n{transcript}"
        )
    return (
        "请将以下剧情压缩为 400 字以内的紧凑前情纪要，"
        "保留关键事件、角色状态、道具变化、NPC 关系与未解伏笔：\n\n"
        f"{transcript}"
    )


def clamp_output_max_tokens(
    requested_max_tokens: int,
    estimated_prompt_tokens: int,
    effective_max_tokens: int,
    *,
    is_local: bool,
) -> int:
    """Prevent local inference engines from rejecting requests when prompt + max_tokens > n_ctx."""
    req = max(256, safe_int(requested_max_tokens, 4096))
    if not is_local or effective_max_tokens <= 0:
        return req
    headroom = max(512, effective_max_tokens - max(0, int(estimated_prompt_tokens)) - 256)
    return max(512, min(req, headroom))


def is_auto_summarize_enabled(
    settings: Dict[str, Any],
    project_data: Optional[Dict[str, Any]] = None,
    request_override: Optional[bool] = None,
    chat_params: Optional[Dict[str, Any]] = None,
) -> bool:
    if request_override is not None:
        return bool(request_override)
    c_params = chat_params if isinstance(chat_params, dict) else {}
    if c_params.get("auto_summarize") is not None:
        return bool(c_params.get("auto_summarize"))
    proj = project_data or {}
    if proj.get("use_global_params", True) is False and "auto_summarize" in proj:
        return bool(proj.get("auto_summarize"))
    return bool((settings or {}).get("auto_summarize", True))


def should_auto_summarize(
    *,
    total_messages: int,
    summarized_count: int,
    estimated_tokens: int,
    context_window: Dict[str, Any],
    context_mode: str = "tokens",
    max_turns: int = 96,
    keep_recent_messages: int = 6,
    enabled: bool = True,
) -> bool:
    """Trigger silent incremental summarization at 75% prompt budget (or near turns limit)."""
    if not enabled:
        return False
    unsummarized = max(0, int(total_messages) - max(0, int(summarized_count)))
    min_msgs = max(10, int(keep_recent_messages) + 4)
    if unsummarized < min_msgs:
        return False
    threshold = safe_int((context_window or {}).get("auto_summarize_threshold_tokens"), 2048)
    if int(estimated_tokens) >= threshold:
        return True
    if str(context_mode or "tokens").lower() == "turns" and unsummarized >= max(10, int(max_turns) * 2 - 2):
        return True
    return False
