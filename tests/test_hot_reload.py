# -*- coding: utf-8 -*-
"""Tests for zero-downtime Python module hot-reload in server.py."""
from __future__ import annotations

import sys
import unittest

import server
import backend.api.chats as chats_mod
import backend.api.system as system_mod
import backend.core.prompt_builder as prompt_builder_mod  # noqa: F401
import backend.core.security as security_mod
import backend.engines.strata_manager as strata_manager_mod


class HotReloadTests(unittest.TestCase):
    def test_hot_reload_reloads_backend_modules_and_preserves_state(self) -> None:
        old_boot_id = system_mod.SERVER_BOOT_ID
        old_port = security_mod.get_active_web_server_port()
        strata_sentinel = object()
        strata_manager_mod._HOT_RELOAD_TEST_SENTINEL = strata_sentinel  # type: ignore[attr-defined]
        chats_mod.ACTIVE_PARTIAL_TEXT["__hr_test__"] = "partial-payload"
        chats_mod.GEN_SEQ["__hr_test__"] = 42

        try:
            res = server._perform_hot_reload(["backend/api/chats.py", "backend/core/prompt_builder.py"])
            self.assertTrue(res["hot_updated"], res)
            self.assertIn("backend.api.chats", res["reloaded_modules"])
            self.assertIn("backend.core.prompt_builder", res["reloaded_modules"])
            self.assertIn("backend.app", res["reloaded_modules"])
            self.assertNotIn("backend.engines.strata_manager", res["reloaded_modules"])
            self.assertFalse(res["restart_recommended"])

            reloaded_chats = sys.modules["backend.api.chats"]
            reloaded_system = sys.modules["backend.api.system"]
            reloaded_security = sys.modules["backend.core.security"]
            self.assertEqual(reloaded_chats.ACTIVE_PARTIAL_TEXT.get("__hr_test__"), "partial-payload")
            self.assertEqual(reloaded_chats.GEN_SEQ.get("__hr_test__"), 42)
            self.assertEqual(reloaded_system.SERVER_BOOT_ID, old_boot_id)
            self.assertIs(reloaded_system._HOT_RELOAD_CALLBACK, server._perform_hot_reload)
            self.assertEqual(reloaded_security.get_active_web_server_port(), old_port)
            self.assertIs(
                getattr(sys.modules["backend.engines.strata_manager"], "_HOT_RELOAD_TEST_SENTINEL", None),
                strata_sentinel,
            )
        finally:
            sys.modules["backend.api.chats"].ACTIVE_PARTIAL_TEXT.pop("__hr_test__", None)
            sys.modules["backend.api.chats"].GEN_SEQ.pop("__hr_test__", None)
            if hasattr(strata_manager_mod, "_HOT_RELOAD_TEST_SENTINEL"):
                delattr(strata_manager_mod, "_HOT_RELOAD_TEST_SENTINEL")

    def test_hot_reload_static_only_skips_module_reload(self) -> None:
        res = server._perform_hot_reload(["static/index.html"])
        self.assertTrue(res["hot_updated"], res)
        self.assertEqual(res["reloaded_modules"], [])
        self.assertFalse(res["restart_recommended"])

    def test_hot_reload_flags_restart_for_server_or_engine(self) -> None:
        res_srv = server._perform_hot_reload(["server.py"])
        self.assertTrue(res_srv["hot_updated"], res_srv)
        self.assertTrue(res_srv["restart_recommended"])

        res_eng = server._perform_hot_reload(["backend/engines/llama_manager.py"])
        self.assertTrue(res_eng["hot_updated"], res_eng)
        self.assertTrue(res_eng["restart_recommended"])


if __name__ == "__main__":
    unittest.main()
