# -*- coding: utf-8 -*-
"""Tests for low-spec hardware tiering, Strata PCIe/driver translation, and preflight diagnostics."""
from __future__ import annotations

import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
from fastapi.testclient import TestClient

import backend.engines.llama_manager as llama_manager
import backend.engines.process_guard as process_guard
import backend.engines.strata_manager as strata_manager
import backend.engines.supervisor as supervisor
from backend.app import create_app
from backend.engines.hardware import classify_hardware_tier, run_preflight_checks_sync
from backend.engines.strata_manager import _build_strata_config_sync, ensure_strata_ready, translate_strata_crash
from backend.providers.router import stream_via_endpoint


class EngineResilienceTests(unittest.TestCase):
    def test_hardware_tier_classification(self) -> None:
        t_s = classify_hardware_tier(vram_mib=32607, ram_gib=64, has_nvidia=True)
        self.assertEqual(t_s["tier"], "S")
        self.assertFalse(t_s["low_spec_recommended"])
        self.assertTrue(t_s["supports_flash_next_strata"])

        t_b = classify_hardware_tier(vram_mib=8192, ram_gib=16, has_nvidia=True)
        self.assertEqual(t_b["tier"], "B")
        self.assertTrue(t_b["low_spec_recommended"])
        self.assertEqual(t_b["recommended_preset_id"], "qwen3_8b_q4_k_m")

        t_c = classify_hardware_tier(vram_mib=4096, ram_gib=16, has_nvidia=True)
        self.assertEqual(t_c["tier"], "C")
        self.assertEqual(t_c["recommended_preset_id"], "qwen3_4b_q4_k_m")

        t_cpu = classify_hardware_tier(vram_mib=0, ram_gib=8, has_nvidia=False)
        self.assertEqual(t_cpu["tier"], "CPU")
        self.assertFalse(t_cpu["supports_flash_next_strata"])

    def test_strata_pcie_probe_error_translation(self) -> None:
        hw = {"driver_version": "572.16", "vram_total_mib": 12288, "ram_total_gib": 32}
        diag = translate_strata_crash(
            1,
            "strata generate: PCIe probe failed -> pcie_frac default 0.55",
            hw,
        )
        self.assertEqual(diag["code"], "STRATA_PCIE_PROBE_FAILED")
        self.assertEqual(diag["engine"], "strata")
        self.assertIn("PCIe", diag["message"])
        self.assertTrue(any(a["action"] == "open_engine_downloads" for a in diag["actions"]))
        self.assertTrue(any(a["action"] == "open_api_setup" for a in diag["actions"]))

    def test_preflight_checks_structure(self) -> None:
        pre = run_preflight_checks_sync()
        self.assertIn("hardware", pre)
        self.assertIn("checks", pre)
        ids = {c["id"]: c for c in pre["checks"]}
        self.assertIn("llama_engine", ids)
        self.assertTrue(ids["llama_engine"]["ok"])

    def test_strata_reuses_running_model_without_kill(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            gguf = root / "models" / "Dongfangshuo-Qwen3.8-Flash-Next-NSFW-IQ3_XXS-00001-of-00002.gguf"
            gguf.parent.mkdir(parents=True, exist_ok=True)
            gguf.write_bytes(b"GGUF_TEST_HDR")
            strata_root = root / "engine" / "strata"
            (strata_root / "serve").mkdir(parents=True, exist_ok=True)
            (strata_root / "serve" / "server.py").write_text("# stub", encoding="utf-8")

            gguf_key = f"{gguf.resolve()}::{gguf.stat().st_size}"
            meta = {"id": "local/Dongfangshuo", "upstream_model": "Dongfangshuo", "gguf_path": str(gguf)}

            class _FakeClient:
                def __init__(self, *args, **kwargs) -> None:
                    pass

                async def __aenter__(self):
                    return self

                async def __aexit__(self, *args) -> None:
                    pass

                async def get(self, url: str):
                    return SimpleNamespace(status_code=200, url=url)

            hw = {"has_nvidia": True, "driver_num": 610.88, "ram_total_gib": 62, "vram_total_mib": 32607, "vram_free_mib": 28000}
            with patch.object(strata_manager, "BASE_DIR", root), \
                 patch.object(strata_manager, "ACTIVE_STRATA_MODEL", gguf_key), \
                 patch.object(strata_manager, "ACTIVE_STRATA_PORT", 8083), \
                 patch.object(strata_manager, "ACTIVE_STRATA_PROC", None), \
                 patch.object(strata_manager, "get_hardware_snapshot_sync", return_value=hw), \
                 patch.object(strata_manager, "kill_strata_server") as mock_kill, \
                 patch("backend.engines.strata_manager.httpx.AsyncClient", _FakeClient):
                res = asyncio.run(ensure_strata_ready("local/Dongfangshuo", meta))

            self.assertIsNone(res)
            self.assertEqual(meta["base_url"], "http://127.0.0.1:8083/v1")
            mock_kill.assert_not_called()

    def test_strata_config_includes_vision_model_and_ram_budget(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            gguf = root / "model.gguf"
            gguf.write_bytes(b"GGUF")
            mmproj = root / "mmproj.gguf"
            mmproj.write_bytes(b"MMPROJ")
            eng_dir = root / "strata" / "engine"
            eng_dir.mkdir(parents=True, exist_ok=True)
            vis_exe = eng_dir / ("strata-vision.exe" if strata_manager.os.name == "nt" else "strata-vision")
            vis_exe.write_bytes(b"EXE")
            strata_root = root / "strata"
            pack_dir = strata_root / "data" / "packs" / "dongfangshuo-iq3_xxs"
            (pack_dir / "tokenizer").mkdir(parents=True, exist_ok=True)
            (pack_dir / "index.txt").write_text("idx", encoding="utf-8")
            (pack_dir / "native_experts.txt").write_text("model.gguf", encoding="utf-8")
            (pack_dir / "dense.bin").write_bytes(b"1")
            (pack_dir / "tokenizer" / "vocab.json").write_text("{}", encoding="utf-8")

            hw = {"has_nvidia": True, "driver_num": 610.88, "ram_total_gib": 62, "vram_total_mib": 32607, "vram_free_mib": 27000}
            meta = {"id": "local/Flash", "upstream_model": "Flash", "gguf_path": str(gguf), "mmproj_path": str(mmproj)}
            with patch.object(strata_manager, "ENGINE_LOGS_DIR", root / "logs"), \
                 patch.object(strata_manager, "get_hardware_snapshot_sync", return_value=hw), \
                 patch.object(strata_manager, "detect_free_ram_gib", return_value=30.0):
                cfg_path, err, _ = _build_strata_config_sync(
                    local_meta=meta,
                    strata_root=strata_root,
                    engine_dir=eng_dir,
                    port=8080,
                    safe_fallback=False,
                )
            self.assertIsNone(err)
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            self.assertIn("--kv-grow", cfg["args"])
            self.assertIn("--resident-budget-gib", cfg["args"])
            self.assertNotIn("--resident-experts", cfg["args"])
            self.assertEqual(cfg["vision"]["model"], str(gguf.resolve()))
            self.assertEqual(cfg["vision"]["mmproj"], str(mmproj.resolve()))

    def test_stream_via_endpoint_uses_fresh_local_meta_base_url(self) -> None:
        captured: dict = {}

        async def _fake_stream(client, *, base_url, headers, body):
            captured["base_url"] = base_url
            if False:
                yield None

        ep = {
            "is_local": True,
            "native_protocol": "openai",
            "upstream_model": "Flash",
            "base_url": "http://127.0.0.1:8080/v1",
            "local_meta": {"base_url": "http://127.0.0.1:8081/v1"},
            "headers": {"Content-Type": "application/json"},
        }

        async def _run() -> None:
            async for _ in stream_via_endpoint(endpoint=ep, messages=[{"role": "user", "content": "hi"}], params={}):
                pass

        with patch("backend.providers.router.stream_openai_chat", _fake_stream):
            asyncio.run(_run())

        self.assertEqual(captured["base_url"], "http://127.0.0.1:8081/v1")
        self.assertEqual(ep["base_url"], "http://127.0.0.1:8081/v1")

    def test_shutdown_local_engines_sync_never_runs_global_image_kill(self) -> None:
        with process_guard._PROCS_LOCK:
            saved_procs = list(process_guard._SPAWNED_PROCS)
            process_guard._SPAWNED_PROCS.clear()
        try:
            with patch.object(process_guard, "kill_processes_by_image_name") as mock_im_kill, \
                 patch.object(process_guard.subprocess, "run") as mock_run:
                process_guard.shutdown_local_engines_sync()
            mock_im_kill.assert_not_called()
            mock_run.assert_not_called()
        finally:
            with process_guard._PROCS_LOCK:
                process_guard._SPAWNED_PROCS[:] = saved_procs

    def test_app_lifespan_shutdown_never_kills_external_engines(self) -> None:
        with patch("backend.app.ensure_user_workspace"), \
             patch.object(strata_manager, "ACTIVE_STRATA_PROC", None), \
             patch.object(strata_manager, "ACTIVE_STRATA_MODEL", ""), \
             patch.object(llama_manager, "ACTIVE_LLAMA_PROC", None), \
             patch.object(llama_manager, "ACTIVE_LLAMA_MODEL", ""), \
             patch.object(process_guard, "kill_processes_by_image_name") as mock_im_kill, \
             patch.object(strata_manager, "terminate_listener_on_port_sync") as mock_strata_port_kill, \
             patch.object(llama_manager, "terminate_listener_on_port_sync") as mock_llama_port_kill, \
             patch.object(strata_manager, "terminate_process_tree_sync") as mock_strata_proc_kill, \
             patch.object(llama_manager, "terminate_process_tree_sync") as mock_llama_proc_kill:
            with TestClient(create_app()):
                pass

        mock_im_kill.assert_not_called()
        mock_strata_port_kill.assert_not_called()
        mock_llama_port_kill.assert_not_called()
        mock_strata_proc_kill.assert_not_called()
        mock_llama_proc_kill.assert_not_called()

    def test_strata_reuses_busy_alive_proc_on_probe_timeout(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            gguf = root / "models" / "Dongfangshuo-Qwen3.8-Flash-Next-NSFW-IQ3_XXS-00001-of-00002.gguf"
            gguf.parent.mkdir(parents=True, exist_ok=True)
            gguf.write_bytes(b"GGUF_TEST_HDR")
            strata_root = root / "engine" / "strata"
            (strata_root / "serve").mkdir(parents=True, exist_ok=True)
            (strata_root / "serve" / "server.py").write_text("# stub", encoding="utf-8")

            gguf_key = f"{gguf.resolve()}::{gguf.stat().st_size}"
            meta = {"id": "local/Dongfangshuo", "upstream_model": "Dongfangshuo", "gguf_path": str(gguf)}
            alive_proc = SimpleNamespace(poll=lambda: None, pid=99999)

            class _TimeoutClient:
                def __init__(self, *args, **kwargs) -> None:
                    pass

                async def __aenter__(self):
                    return self

                async def __aexit__(self, *args) -> None:
                    pass

                async def get(self, url: str):
                    raise httpx.ReadTimeout("busy prefill")

            hw = {"has_nvidia": True, "driver_num": 610.88, "ram_total_gib": 62, "vram_total_mib": 32607, "vram_free_mib": 28000}
            with patch.object(strata_manager, "BASE_DIR", root), \
                 patch.object(strata_manager, "ACTIVE_STRATA_MODEL", gguf_key), \
                 patch.object(strata_manager, "ACTIVE_STRATA_PORT", 8084), \
                 patch.object(strata_manager, "ACTIVE_STRATA_PROC", alive_proc), \
                 patch.object(strata_manager, "get_hardware_snapshot_sync", return_value=hw), \
                 patch.object(strata_manager, "kill_strata_server") as mock_kill, \
                 patch("backend.engines.strata_manager.httpx.AsyncClient", _TimeoutClient):
                res = asyncio.run(ensure_strata_ready("local/Dongfangshuo", meta))

            self.assertIsNone(res)
            self.assertEqual(meta["base_url"], "http://127.0.0.1:8084/v1")
            mock_kill.assert_not_called()

    def test_supervisor_strata_turn_skips_llama_kill_when_idle(self) -> None:
        meta = {"id": "local/Flash", "engine": "strata", "gguf_path": "unused.gguf"}
        with patch.object(supervisor, "has_active_llama_engine", return_value=False), \
             patch.object(supervisor, "kill_llama_server") as mock_kill_llama, \
             patch.object(supervisor, "ensure_strata_ready", new=AsyncMock(return_value=None)) as mock_ensure_strata:
            res = asyncio.run(supervisor.ensure_local_engine_ready("local/Flash", meta))

        self.assertIsNone(res)
        mock_kill_llama.assert_not_called()
        mock_ensure_strata.assert_awaited_once()

    def test_compute_gguf_total_bytes_sums_all_shards_and_single_file(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            single = root / "single.gguf"
            single.write_bytes(b"a" * 123)
            self.assertEqual(supervisor._compute_gguf_total_bytes(single), 123)

            sh1 = root / "Flash-Next-IQ3_XXS-00001-of-00002.gguf"
            sh2 = root / "Flash-Next-IQ3_XXS-00002-of-00002.gguf"
            sh1.write_bytes(b"x" * 300)
            sh2.write_bytes(b"y" * 250)
            self.assertEqual(supervisor._compute_gguf_total_bytes(sh1), 550)

    def test_llama_backend_probes_cuda_when_nvidia_smi_missing_and_never_caches_cpu(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            llama_dir = root / "AI跑团工作台_Windows纯净版_alpha2.0" / "engine" / "llama"
            (llama_dir / "cuda_v13").mkdir(parents=True, exist_ok=True)
            (llama_dir / "cuda_v12").mkdir(parents=True, exist_ok=True)
            (llama_dir / "vulkan").mkdir(parents=True, exist_ok=True)
            llama_exe = llama_dir / "llama-server.exe"
            llama_exe.write_bytes(b"EXE")
            c13 = llama_dir / "cuda_v13" / "ggml-cuda.dll"
            c12 = llama_dir / "cuda_v12" / "ggml-cuda.dll"
            vulk = llama_dir / "vulkan" / "ggml-vulkan.dll"
            c13.write_bytes(b"DLL")
            c12.write_bytes(b"DLL")
            vulk.write_bytes(b"DLL")

            saved_cache = llama_manager._CACHED_BACKEND
            llama_manager._CACHED_BACKEND = None
            seen_probes: list[tuple[str, float, str | None]] = []
            rel_c12 = str(Path("cuda_v12") / "ggml-cuda.dll")

            def _fake_fail_probe(cmd, env=None, timeout=0, **kwargs):
                dll = str((env or {}).get("GGML_BACKEND_PATH") or "")
                seen_probes.append((dll, float(timeout), kwargs.get("cwd")))
                if dll == rel_c12:
                    raise llama_manager.subprocess.TimeoutExpired(cmd=cmd, timeout=timeout)
                return SimpleNamespace(returncode=1, stdout="", stderr="no device")

            try:
                with patch.object(llama_manager, "probe_nvidia_gpu_sync", return_value={"has_nvidia": False, "driver_num": 0.0, "vram_total_mib": 0}), \
                     patch.object(llama_manager.subprocess, "run", side_effect=_fake_fail_probe):
                    res_cpu = llama_manager.select_adaptive_llama_backend_sync(llama_exe)

                self.assertEqual(res_cpu["backend"], "cpu")
                # CPU fallback must NEVER poison global cache
                self.assertIsNone(llama_manager._CACHED_BACKEND)
                # CUDA 12 was attempted first with ASCII relative path, cwd=engine/llama, and >= 30s timeout
                self.assertEqual(seen_probes[0][0], rel_c12)
                self.assertTrue(seen_probes[0][0].isascii())
                self.assertGreaterEqual(seen_probes[0][1], 30.0)
                self.assertEqual(seen_probes[0][2], str(llama_dir))
                self.assertIn("timeout", res_cpu["probe_summary"])

                # Next call must re-probe rather than sticking to CPU, and cache GPU success
                def _fake_cuda_ok(cmd, env=None, timeout=0, **kwargs):
                    return SimpleNamespace(
                        returncode=0,
                        stdout="Available devices:\n  CUDA0: NVIDIA GeForce RTX 4060 (8188 MiB, 7800 MiB free)\n",
                        stderr="",
                    )

                with patch.object(llama_manager, "probe_nvidia_gpu_sync", return_value={"has_nvidia": False, "driver_num": 0.0, "vram_total_mib": 0}), \
                     patch.object(llama_manager.subprocess, "run", side_effect=_fake_cuda_ok):
                    res_gpu = llama_manager.select_adaptive_llama_backend_sync(llama_exe)

                self.assertEqual(res_gpu["backend"], "cuda")
                self.assertEqual(res_gpu["backend_dll_env"], rel_c12)
                self.assertEqual(res_gpu["vram_mib"], "8188")
                self.assertIsNotNone(llama_manager._CACHED_BACKEND)
                self.assertEqual(llama_manager._CACHED_BACKEND["backend"], "cuda")
            finally:
                llama_manager._CACHED_BACKEND = saved_cache

    def test_llama_vulkan_picks_discrete_gpu_over_igpu_and_tight_vram_uses_q4_kv(self) -> None:
        devs = llama_manager._parse_llama_devices_output(
            "Available devices:\n"
            "  Vulkan0: Intel(R) UHD Graphics 770 (16200 MiB, 15000 MiB free)\n"
            "  Vulkan1: NVIDIA GeForce RTX 4080 (16376 MiB, 15500 MiB free)\n",
            "vulkan",
        )
        best = llama_manager._pick_best_gpu_device(devs)
        self.assertIsNotNone(best)
        self.assertEqual(best["id"], "Vulkan1")

        # Even if AMD iGPU reports 48 GB shared RAM, discrete RTX must still win
        devs2 = llama_manager._parse_llama_devices_output(
            "  Vulkan0: AMD Radeon(TM) Graphics (48756 MiB, 46319 MiB free)\n"
            "  Vulkan1: NVIDIA GeForce RTX 4070 (12282 MiB, 11800 MiB free)\n",
            "vulkan",
        )
        self.assertEqual(llama_manager._pick_best_gpu_device(devs2)["id"], "Vulkan1")

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            llama_exe = root / "engine" / "llama" / "llama-server.exe"
            llama_exe.parent.mkdir(parents=True, exist_ok=True)
            llama_exe.write_bytes(b"EXE")
            gguf = root / "models" / "Big27B-Q4_K_M.gguf"
            gguf.parent.mkdir(parents=True, exist_ok=True)
            gguf.write_bytes(b"GGUF")

            fake_bk = {
                "exe": str(llama_exe),
                "backend": "vulkan",
                "backend_dll": str(llama_exe.parent / "vulkan" / "ggml-vulkan.dll"),
                "extra_bin_dir": str(llama_exe.parent / "vulkan"),
                "device": "Vulkan1",
                "device_name": "NVIDIA GeForce RTX 4080",
                "vram_mib": "16376",
                "probe_summary": "vulkan/ggml-vulkan.dll=ok",
            }
            fake_hw = {"has_nvidia": False, "driver_num": 0.0, "vram_total_mib": 0, "vram_free_mib": 0, "ram_total_gib": 32}
            with patch.object(llama_manager, "select_adaptive_llama_backend_sync", return_value=fake_bk), \
                 patch.object(llama_manager, "get_hardware_snapshot_sync", return_value=fake_hw), \
                 patch.object(llama_manager, "probe_nvidia_gpu_sync", return_value=fake_hw), \
                 patch.object(llama_manager, "_estimate_gguf_total_mib", return_value=15400):
                cmd, env, meta = llama_manager.build_adaptive_llama_launch_plan(
                    llama_exe, gguf, "local/Big27B", 11435, low_spec_mode="auto"
                )

            self.assertEqual(env["GGML_BACKEND_PATH"], str(Path("vulkan") / "ggml-vulkan.dll"))
            self.assertTrue(env["GGML_BACKEND_PATH"].isascii())
            self.assertEqual(meta["vram_mib"], 16376)
            self.assertEqual(meta["kv_type"], "q4_0")
            self.assertLessEqual(meta["total_ctx"], 16384)
            self.assertIn("--device", cmd)
            dev_arg_idx = cmd.index("--device")
            self.assertEqual(cmd[dev_arg_idx + 1], "Vulkan1")


if __name__ == "__main__":
    unittest.main()
