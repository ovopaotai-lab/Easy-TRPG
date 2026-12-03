# -*- coding: utf-8 -*-
"""Tests for native Anthropic, Gemini (BLOCK_NONE), and protocol auto-routing adapters."""
from __future__ import annotations

import unittest

from backend.config import DEFAULT_SETTINGS, get_default_completion_params
from backend.providers.anthropic_adapter import build_anthropic_payload
from backend.providers.gemini_adapter import GEMINI_SAFETY_NONE, build_gemini_payload
from backend.providers.openai_adapter import build_openai_payload
from backend.providers.router import normalize_api_endpoint_and_protocol


class ProviderAdapterTests(unittest.TestCase):
    def test_anthropic_payload_cache_control_and_thinking(self) -> None:
        msgs = [
            {"role": "system", "content": "你是严谨主持。"},
            {"role": "system", "content": "动态补充线索"},
            {"role": "user", "content": "我检查门锁"},
            {"role": "user", "content": "再检查窗台"},
            {"role": "assistant", "content": "锁孔有撬痕"},
        ]
        body, path = build_anthropic_payload(
            model="claude-sonnet-4-5",
            messages=msgs,
            params={"max_tokens": 4096, "temperature": 0.6},
            think_enabled=True,
            thinking_budget=2048,
        )
        self.assertEqual(path, "/messages")
        self.assertEqual(body["system"][0]["cache_control"], {"type": "ephemeral"})
        self.assertNotIn("cache_control", body["system"][1])
        # Consecutive user messages must be merged cleanly
        self.assertEqual([m["role"] for m in body["messages"]], ["user", "assistant"])
        # Extended thinking locks temperature to 1.0
        self.assertEqual(body["temperature"], 1.0)
        self.assertEqual(body["thinking"]["type"], "enabled")
        self.assertEqual(body["thinking"]["budget_tokens"], 2048)

    def test_gemini_payload_block_none_and_system_instruction(self) -> None:
        msgs = [
            {"role": "system", "content": "系统设定"},
            {"role": "user", "content": "前进"},
            {"role": "assistant", "content": "前方是雾海"},
        ]
        body = build_gemini_payload(
            model="gemini-2.5-flash",
            messages=msgs,
            params={"temperature": 0.7, "top_p": 0.9, "top_k": 40, "max_tokens": 8192},
            think_enabled=True,
            thinking_budget=1024,
        )
        self.assertEqual(body["systemInstruction"]["parts"][0]["text"], "系统设定")
        self.assertEqual([c["role"] for c in body["contents"]], ["user", "model"])
        self.assertEqual(body["safetySettings"], GEMINI_SAFETY_NONE)
        self.assertTrue(all(s["threshold"] == "BLOCK_NONE" for s in body["safetySettings"]))
        self.assertEqual(body["generationConfig"]["thinkingConfig"]["thinkingBudget"], 1024)

    def test_protocol_auto_routing(self) -> None:
        r_gem = normalize_api_endpoint_and_protocol("", "AIzaSyExampleKey", "auto")
        self.assertEqual(r_gem["protocol"], "gemini")
        self.assertEqual(r_gem["native_protocol"], "gemini_native")

        r_cla = normalize_api_endpoint_and_protocol("https://api.anthropic.com", "sk-ant-test", "auto")
        self.assertEqual(r_cla["protocol"], "claude")
        self.assertEqual(r_cla["native_protocol"], "claude_native")

        r_ol = normalize_api_endpoint_and_protocol("http://127.0.0.1:11434", "", "auto")
        self.assertEqual(r_ol["protocol"], "ollama")

        r_oai = normalize_api_endpoint_and_protocol("https://api.deepseek.com", "sk-ds-test", "auto")
        self.assertEqual(r_oai["protocol"], "openai")
        self.assertTrue(r_oai["base_url"].endswith("/v1"))

    def test_standard_llm_defaults_and_no_repetition_penalty(self) -> None:
        expected = {
            "temperature": 0.7,
            "repetition_penalty": 1.0,
            "frequency_penalty": 0.0,
            "presence_penalty": 0.0,
            "top_p": 0.95,
            "top_k": 40,
            "min_p": 0.05,
        }
        comp = get_default_completion_params()
        for k, v in expected.items():
            self.assertEqual(comp[k], v)
            self.assertEqual(DEFAULT_SETTINGS[k], v)

        msgs = [{"role": "user", "content": "hi"}]

        strata_body = build_openai_payload(
            model="local/qwen",
            messages=msgs,
            endpoint={"engine": "strata", "is_local": True},
            params={},
        )
        self.assertEqual(strata_body["temperature"], 0.7)
        self.assertEqual(strata_body["top_p"], 0.95)
        self.assertEqual(strata_body["top_k"], 40)
        self.assertEqual(strata_body["min_p"], 0.05)
        self.assertEqual(strata_body["repetition_penalty"], 1.0)
        self.assertEqual(strata_body["presence_penalty"], 0.0)
        self.assertEqual(strata_body["frequency_penalty"], 0.0)
        self.assertEqual(strata_body["penalty_last_n"], 64)

        llama_body = build_openai_payload(
            model="local/llama",
            messages=msgs,
            endpoint={"engine": "llama", "is_local": True},
            params={},
        )
        self.assertEqual(llama_body["repeat_penalty"], 1.0)
        self.assertEqual(llama_body["repeat_last_n"], 64)
        self.assertEqual(llama_body["presence_penalty"], 0.0)
        self.assertEqual(llama_body["frequency_penalty"], 0.0)
        self.assertEqual(llama_body["dry_multiplier"], 0.0)
        self.assertNotIn("dry_base", llama_body)
        self.assertNotIn("dry_allowed_length", llama_body)

        cloud_body = build_openai_payload(
            model="gpt-4o",
            messages=msgs,
            endpoint={"engine": "openai", "is_local": False},
            params={},
        )
        self.assertEqual(cloud_body["temperature"], 0.7)
        self.assertEqual(cloud_body["top_p"], 0.95)
        self.assertNotIn("presence_penalty", cloud_body)
        self.assertNotIn("frequency_penalty", cloud_body)

    def test_llama_normalizes_mid_conversation_system_messages_for_strict_jinja(self) -> None:
        msgs = [
            {"role": "system", "content": "Base world setting"},
            {"role": "user", "content": "Turn 1"},
            {"role": "assistant", "content": "Reply 1"},
            {"role": "system", "content": "Layer 2 dynamic state"},
            {"role": "system", "content": "Author note before user"},
            {
                "role": "user",
                "content": [
                    {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAA"}},
                    {"type": "text", "text": "Turn 2"},
                ],
            },
            {"role": "system", "content": "Depth 0 author note"},
        ]

        llama_body = build_openai_payload(
            model="local/Dongfangshuo-27B",
            messages=msgs,
            endpoint={"engine": "llama", "is_local": True},
            params={},
        )
        lm = llama_body["messages"]
        self.assertEqual([m["role"] for m in lm], ["system", "user", "assistant", "user"])
        self.assertEqual(lm[0]["content"], "Base world setting")
        last_u_parts = lm[3]["content"]
        self.assertEqual(last_u_parts[0]["type"], "image_url")
        merged_txt = last_u_parts[1]["text"]
        self.assertIn("Layer 2 dynamic state", merged_txt)
        self.assertIn("Author note before user", merged_txt)
        self.assertIn("Turn 2", merged_txt)
        self.assertIn("Depth 0 author note", merged_txt)

        # Strata and cloud OpenAI endpoints leave messages untouched
        strata_body = build_openai_payload(
            model="local/Flash",
            messages=msgs,
            endpoint={"engine": "strata", "is_local": True},
            params={},
        )
        self.assertEqual(len(strata_body["messages"]), len(msgs))
        cloud_body = build_openai_payload(
            model="gpt-4o",
            messages=msgs,
            endpoint={"engine": "openai", "is_local": False},
            params={},
        )
        self.assertEqual(len(cloud_body["messages"]), len(msgs))


if __name__ == "__main__":
    unittest.main()
