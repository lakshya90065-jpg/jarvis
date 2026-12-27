"""Unit tests for JARVIS core modules."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from jarvis.agent import JarvisAgent
from jarvis.apis.public_apis import PublicAPICatalog
from jarvis.config import JarvisConfig
from jarvis.control.computer import ComputerController
from jarvis.llm.router import LLMResponse, LLMRouter, ToolCall
from jarvis.memory.store import MemoryStore


class TestJarvis(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["JARVIS_HOME"] = self._tmp.name

    def tearDown(self) -> None:
        os.environ.pop("JARVIS_HOME", None)
        self._tmp.cleanup()

    def test_public_apis_catalog_parses_bundled_readme(self) -> None:
        cat = PublicAPICatalog()
        self.assertGreater(len(cat.entries), 500)
        weather = cat.search("weather", no_auth_only=True, limit=5)
        self.assertTrue(len(weather) > 0)
        for item in weather:
            self.assertIn(item["auth"].lower(), ("no", "none", ""))

    def test_memory_store_learn_teach_and_recall(self) -> None:
        mem = MemoryStore(Path(self._tmp.name) / "mem.db")
        mem.learn_fact("work_dir", "/home/user/projects", category="paths")
        mem.teach_skill("morning_check", "Check weather and news", "1. Search weather API 2. Summarize")
        mem.log_activity(
            goal="Check weather in London",
            tools_used=["search_public_apis", "call_http_api"],
            outcome="15C cloudy",
            success=True,
            lesson="Open-Meteo works without API key",
        )
        ctx = mem.build_context_prompt("weather morning_check work_dir")
        self.assertIn("work_dir", ctx)
        self.assertIn("morning_check", ctx)
        self.assertIn("Open-Meteo works without API key", ctx)

    def test_computer_controller_files_and_safety(self) -> None:
        ctrl = ComputerController(safe_mode=True)
        target = Path(self._tmp.name) / "hello.txt"
        res_w = ctrl.write_file(str(target), "Hello JARVIS")
        self.assertTrue(res_w["ok"])
        res_r = ctrl.read_file(str(target))
        self.assertEqual(res_r["content"], "Hello JARVIS")

        blocked = ctrl.run_shell("rm -rf /")
        self.assertFalse(blocked["ok"])
        self.assertTrue(blocked.get("blocked"))

        ok_shell = ctrl.run_shell("echo jarvis_ok")
        self.assertTrue(ok_shell["ok"])
        self.assertIn("jarvis_ok", ok_shell["stdout"])

    def test_llm_router_fallback(self) -> None:
        cfg = JarvisConfig(
            active_provider="openai",
            api_keys={"openai": "sk-bad", "groq": "gsk-good", "grok": "", "gemini": ""},
            auto_fallback=True,
        )
        router = LLMRouter(cfg)

        def fake_call(provider, model, messages, tools, temperature):
            if provider == "openai":
                raise RuntimeError("401 Unauthorized")
            return LLMResponse(content="Fallback worked", provider=provider, model=model)

        with patch.object(router, "_call_provider", side_effect=fake_call):
            resp = router.chat([{"role": "user", "content": "hi"}])
        self.assertEqual(resp.provider, "groq")
        self.assertEqual(resp.content, "Fallback worked")

    def test_agent_teach_shortcut_and_tool_loop(self) -> None:
        cfg = JarvisConfig(
            active_provider="gemini",
            api_keys={"gemini": "gm-test", "openai": "", "grok": "", "groq": ""},
            voice_enabled=False,
        )
        agent = JarvisAgent(config=cfg)
        out = agent.run("/teach greet: Say hello and check weather", speak_reply=False)
        self.assertIn("greet", out)
        skills = agent.memory.list_skills()
        self.assertEqual(skills[0]["name"], "greet")

        # Mock a 2-step tool loop: search_public_apis -> final answer
        responses = [
            LLMResponse(
                content="",
                provider="gemini",
                model="gemini-2.5-flash",
                tool_calls=[
                    ToolCall(
                        id="c1",
                        name="search_public_apis",
                        arguments={"query": "weather", "limit": 2},
                    )
                ],
            ),
            LLMResponse(
                content="Found free weather APIs for you.",
                provider="gemini",
                model="gemini-2.5-flash",
            ),
        ]
        with patch.object(agent.router, "chat", side_effect=responses):
            reply = agent.run("Find me a weather API", speak_reply=False)
        self.assertEqual(reply, "Found free weather APIs for you.")
        acts = agent.memory.list_activities(limit=1)
        self.assertEqual(acts[0]["tools_used"], ["search_public_apis"])

    def test_key_sanitization_and_mismatch_hint(self) -> None:
        from jarvis.llm.router import detect_key_mismatch

        cfg = JarvisConfig(
            api_keys={"openai": '  "Bearer sk-abc123"  ', "grok": "gsk_wrong_box", "gemini": "", "groq": ""}
        )
        self.assertEqual(cfg.get_key("openai"), "sk-abc123")
        hint = detect_key_mismatch("grok", cfg.get_key("grok"))
        self.assertIsNotNone(hint)
        self.assertIn("groq", hint.lower())

        router = LLMRouter(cfg)
        with patch.object(router, "_call_provider", side_effect=RuntimeError("HTTP 400 invalid key")):
            with self.assertRaises(RuntimeError) as ctx:
                router.chat([{"role": "user", "content": "hi"}])
        msg = str(ctx.exception)
        self.assertIn("Move it to 'groq'", msg)

    def test_voice_listener_uses_sounddevice_without_pyaudio(self) -> None:
        from jarvis.voice.tts import VoiceListener

        listener = VoiceListener(groq_key="gsk_test")
        with (
            patch.object(VoiceListener, "_record_wav_sounddevice", return_value=b"RIFFfakewav"),
            patch.object(VoiceListener, "_transcribe_whisper", return_value="hello jarvis") as mock_tr,
        ):
            text = listener.listen_once()
        self.assertEqual(text, "hello jarvis")
        mock_tr.assert_called_once()


    def test_deprecated_model_migration(self) -> None:
        cfg_path = JarvisConfig.config_path()
        cfg_path.write_text(
            '{"models": {"gemini": "gemini-2.5-flash", "groq": "llama-3.3-70b-versatile"}, '
            '"vision_models": {"gemini": "gemini-2.5-flash", "groq": "meta-llama/llama-4-scout-17b-16e-instruct"}}',
            encoding="utf-8",
        )
        loaded = JarvisConfig.load()
        self.assertEqual(loaded.models["gemini"], "gemini-3.5-flash-lite")
        self.assertEqual(loaded.models["groq"], "openai/gpt-oss-120b")
        self.assertEqual(loaded.vision_models["gemini"], "gemini-3.5-flash-lite")
        self.assertEqual(loaded.vision_models["groq"], "qwen/qwen3.8-27b")


if __name__ == "__main__":
    unittest.main()
