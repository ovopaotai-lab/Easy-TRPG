# -*- coding: utf-8 -*-
"""OpenAI-compatible, LlamaCpp native, Strata, and Ollama streaming adapter."""
from __future__ import annotations

import hashlib
import json
import logging
from typing import Any, AsyncIterator, Dict, List

import httpx

from backend.providers.base import StreamDelta

logger = logging.getLogger("easy_trpg.providers.openai")

_LOCAL_STOP_SEQUENCES = ["<|im_end|>", "<|endoftext|>", "<|eot_id|>"]


def _content_to_plain_text(content: Any) -> str:
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        return "\n".join(
            str(p.get("text") or "").strip()
            for p in content
            if isinstance(p, dict) and p.get("type") == "text" and str(p.get("text") or "").strip()
        ).strip()
    return str(content or "").strip()


def _merge_text_into_content(content: Any, extra: str, *, prepend: bool) -> Any:
    chunk = str(extra or "").strip()
    if not chunk:
        return content
    if isinstance(content, list):
        parts = [dict(p) if isinstance(p, dict) else p for p in content]
        text_indices = [i for i, p in enumerate(parts) if isinstance(p, dict) and p.get("type") == "text"]
        if text_indices:
            target_idx = text_indices[0] if prepend else text_indices[-1]
            cur_t = str(parts[target_idx].get("text") or "").strip()
            parts[target_idx]["text"] = (
                f"{chunk}\n\n{cur_t}" if (prepend and cur_t) else (f"{cur_t}\n\n{chunk}" if cur_t else chunk)
            )
            return parts
        new_part = {"type": "text", "text": chunk}
        if prepend:
            parts.insert(0, new_part)
        else:
            parts.append(new_part)
        return parts
    cur = str(content or "").strip()
    if not cur:
        return chunk
    return f"{chunk}\n\n{cur}" if prepend else f"{cur}\n\n{chunk}"


def normalize_messages_for_strict_jinja(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Merge consecutive leading system prompts at index 0 and fold any subsequent
    mid-conversation or trailing system injections into adjacent user messages,
    avoiding `System message must be at the beginning` Jinja errors in llama-server.
    """
    raw = list(messages or [])
    if not raw:
        return []

    leading_sys: List[str] = []
    idx = 0
    while idx < len(raw) and str(raw[idx].get("role") or "").lower() == "system":
        txt = _content_to_plain_text(raw[idx].get("content"))
        if txt:
            leading_sys.append(txt)
        idx += 1

    out: List[Dict[str, Any]] = []
    if leading_sys:
        out.append({"role": "system", "content": "\n\n".join(leading_sys)})

    pending_sys: List[str] = []
    for m in raw[idx:]:
        role = str(m.get("role") or "user").lower()
        if role == "system":
            txt = _content_to_plain_text(m.get("content"))
            if txt:
                pending_sys.append(txt)
            continue

        msg_copy = dict(m)
        if role == "user" and pending_sys:
            msg_copy["content"] = _merge_text_into_content(
                msg_copy.get("content"), "\n\n".join(pending_sys), prepend=True
            )
            pending_sys.clear()
        elif isinstance(msg_copy.get("content"), list):
            msg_copy["content"] = [dict(p) if isinstance(p, dict) else p for p in msg_copy["content"]]
        out.append(msg_copy)

    if pending_sys:
        merged_tail = "\n\n".join(pending_sys)
        last_user_idx = max((i for i, m in enumerate(out) if str(m.get("role") or "").lower() == "user"), default=-1)
        if last_user_idx >= 0:
            out[last_user_idx]["content"] = _merge_text_into_content(
                out[last_user_idx].get("content"), merged_tail, prepend=False
            )
        else:
            out.append({"role": "user", "content": merged_tail})

    return out


def build_openai_payload(
    *,
    model: str,
    messages: List[Dict[str, Any]],
    endpoint: Dict[str, Any],
    params: Dict[str, Any],
    think_enabled: bool = True,
    thinking_budget: int = 1024,
    chat_id: str = "",
) -> Dict[str, Any]:
    engine = str(endpoint.get("engine") or "openai").lower()
    is_local = bool(endpoint.get("is_local", False))
    max_tok = int(params.get("max_tokens") or 8192)
    temp = float(params.get("temperature") if params.get("temperature") is not None else 0.7)
    top_p = float(params.get("top_p") if params.get("top_p") is not None else 0.95)
    top_k = int(params.get("top_k") if params.get("top_k") is not None else 40)
    min_p = float(params.get("min_p") if params.get("min_p") is not None else 0.05)
    rep_pen = float(params.get("repetition_penalty") if params.get("repetition_penalty") is not None else 1.0)
    freq_pen = float(params.get("frequency_penalty") if params.get("frequency_penalty") is not None else 0.0)
    pres_pen = float(params.get("presence_penalty") if params.get("presence_penalty") is not None else 0.0)

    eff_messages = normalize_messages_for_strict_jinja(messages) if (is_local and engine == "llama") else messages
    body: Dict[str, Any] = {
        "model": model,
        "messages": eff_messages,
        "temperature": temp,
        "top_p": top_p,
        "max_tokens": max_tok,
        "stream": True,
    }
    if is_local or pres_pen != 0:
        body["presence_penalty"] = pres_pen
    if is_local or freq_pen != 0:
        body["frequency_penalty"] = freq_pen

    if is_local:
        body["stop"] = list(_LOCAL_STOP_SEQUENCES)
        safe_think = min(max(256, thinking_budget), 1536, max(0, max_tok - 512)) if (think_enabled and max_tok >= 768) else 0
        if engine == "llama":
            body["cache_prompt"] = True
            if chat_id:
                body["id_slot"] = int(hashlib.md5(chat_id.encode("utf-8")).hexdigest()[:6], 16) % 4
            body["repeat_penalty"] = rep_pen
            body["repeat_last_n"] = 64
            body["top_k"] = top_k
            body["min_p"] = min_p
            body["dry_multiplier"] = 0.0
            body["reasoning_budget"] = safe_think
            body["chat_template_kwargs"] = {"enable_thinking": bool(safe_think > 0)}
        elif engine == "strata":
            body["repetition_penalty"] = rep_pen
            body["penalty_last_n"] = 64
            body["top_k"] = top_k
            body["min_p"] = min_p
            if safe_think > 0:
                body["reasoning_effort"] = "low" if safe_think <= 1024 else "medium"
                body["reasoning_budget_tokens"] = safe_think
            else:
                body["reasoning_effort"] = "none"
                body["reasoning_budget_tokens"] = 0
                body["chat_template_kwargs"] = {"enable_thinking": False}
        elif engine == "ollama":
            body["think"] = bool(safe_think > 0)
            body["repeat_penalty"] = rep_pen
            body["top_k"] = top_k
            body["min_p"] = min_p
            body["options"] = {
                "repeat_penalty": rep_pen,
                "repeat_last_n": 64,
                "top_k": top_k,
                "min_p": min_p,
                "presence_penalty": pres_pen,
                "frequency_penalty": freq_pen,
                "num_predict": max_tok,
            }

    return body


async def stream_openai_chat(
    client: httpx.AsyncClient,
    *,
    base_url: str,
    headers: Dict[str, str],
    body: Dict[str, Any],
) -> AsyncIterator[StreamDelta]:
    url = f"{base_url.rstrip('/')}/chat/completions"
    async with client.stream("POST", url, headers=headers, json=body) as resp:
        if resp.status_code != 200:
            err_b = await resp.aread()
            raise httpx.HTTPStatusError(
                f"API Error {resp.status_code}: {err_b.decode('utf-8', errors='ignore')[:500]}",
                request=resp.request,
                response=resp,
            )

        ctype = (resp.headers.get("content-type") or "").lower()
        if "text/event-stream" not in ctype and "application/json" in ctype:
            raw = await resp.aread()
            data = json.loads(raw.decode("utf-8", errors="ignore"))
            if data.get("error") and not data.get("choices"):
                raise RuntimeError(f"API Error: {data['error']}")
            msg = ((data.get("choices") or [{}])[0].get("message") or {})
            usage = data.get("usage") or {}
            pd = usage.get("prompt_tokens_details") or {}
            yield StreamDelta(
                text=str(msg.get("content") or ""),
                thinking=str(msg.get("reasoning_content") or msg.get("reasoning") or ""),
                prompt_tokens=int(usage.get("prompt_tokens") or 0),
                completion_tokens=int(usage.get("completion_tokens") or 0),
                cache_read_tokens=int(pd.get("cached_tokens") or usage.get("prompt_cache_hit_tokens") or 0),
                finish_reason="stop",
            )
            return

        async for line in resp.aiter_lines():
            ln = line.strip()
            if not ln or not ln.startswith("data:"):
                continue
            payload = ln[5:].lstrip()
            if payload == "[DONE]":
                break
            try:
                chunk = json.loads(payload)
            except json.JSONDecodeError:
                continue
            if chunk.get("error") and not chunk.get("choices"):
                raise RuntimeError(f"API Stream Error: {chunk['error']}")

            usage = chunk.get("usage") or {}
            timings = chunk.get("timings") or {}
            pd = usage.get("prompt_tokens_details") or {}
            cached_tok = int(
                pd.get("cached_tokens")
                or usage.get("prompt_cache_hit_tokens")
                or timings.get("cache_n")
                or 0
            )
            choices = chunk.get("choices") or []
            c0 = choices[0] if choices and isinstance(choices[0], dict) else {}
            delta = c0.get("delta") or c0.get("message") or {}
            yield StreamDelta(
                text=str(delta.get("content") or ""),
                thinking=str(delta.get("reasoning_content") or delta.get("reasoning") or ""),
                cache_read_tokens=cached_tok,
                prompt_tokens=int(usage.get("prompt_tokens") or timings.get("prompt_n") or 0),
                completion_tokens=int(usage.get("completion_tokens") or timings.get("predicted_n") or 0),
                finish_reason=str(c0.get("finish_reason") or ""),
                raw=chunk,
            )
