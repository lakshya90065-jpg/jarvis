"""Unit tests for JARVIS v2 (AutoCodeFixer, Gmail, WhatsApp, Instagram, and JarvisV2Agent)."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jarvis.llm.router import LLMResponse, LLMRouter
from jarvis_v2.agent import JarvisV2Agent
from jarvis_v2.apps.gmail import GmailController
from jarvis_v2.apps.social import SocialAppController, normalize_phone
from jarvis_v2.coder.autofix import AutoCodeFixer
from jarvis_v2.config import JarvisV2Config


class TestJarvisV2(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["JARVIS_HOME"] = self._tmp.name

    def tearDown(self) -> None:
        os.environ.pop("JARVIS_HOME", None)
        self._tmp.cleanup()

    def test_autofix_heals_broken_python_file_with_backup(self) -> None:
        script = Path(self._tmp.name) / "buggy.py"
        script.write_text("print(1 / 0)\n", encoding="utf-8")

        cfg = JarvisV2Config(api_keys={"groq": "gsk_test", "openai": "", "grok": "", "gemini": ""})
        router = LLMRouter(cfg)
        fixer = AutoCodeFixer(router=router, auto_install_packages=False)

        llm_reply = json.dumps(
            {
                "explanation": "Fixed ZeroDivisionError",
                "fixes": [{"path": str(script), "content": "print('fixed_ok')\n"}],
                "install_command": "",
            }
        )
        with patch.object(
            router,
            "chat",
            return_value=LLMResponse(content=llm_reply, provider="groq", model="openai/gpt-oss-120b"),
        ):
            res = fixer.run_and_fix(f"{sys.executable} {script}", file_path=str(script), max_attempts=3)

        self.assertTrue(res["ok"])
        self.assertEqual(res["attempts"], 2)
        self.assertIn("fixed_ok", res["stdout"])
        self.assertTrue(Path(str(script) + ".jarvis.bak").exists())

    def test_detect_missing_package(self) -> None:
        py_cmd = AutoCodeFixer.detect_missing_package("ModuleNotFoundError: No module named 'flask'")
        self.assertIn("pip install flask", py_cmd or "")
        js_cmd = AutoCodeFixer.detect_missing_package("Error: Cannot find module 'express'")
        self.assertEqual(js_cmd, "npm install express")

    def test_phone_normalization_and_social_controller(self) -> None:
        self.assertEqual(normalize_phone("9876543210", "+91"), "919876543210")
        self.assertEqual(normalize_phone("+1 555-234-5678", "+91"), "15552345678")

        social = SocialAppController(default_country_code="+91", safe_mode=False)
        with patch("webbrowser.open") as mock_open:
            wa = social.whatsapp_send_message("9876543210", "Hello from JARVIS!", auto_send=False)
            self.assertTrue(wa["ok"])
            self.assertEqual(wa["phone"], "+919876543210")
            self.assertIn("web.whatsapp.com/send?phone=919876543210", mock_open.call_args[0][0])

            ig = social.instagram_open_profile("@openai")
            self.assertTrue(ig["ok"])
            self.assertEqual(ig["username"], "openai")

            app = social.open_social_app("telegram")
            self.assertTrue(app["ok"])

    def test_gmail_requires_credentials_and_blocks_send_when_cancelled(self) -> None:
        gm = GmailController()
        res = gm.list_emails()
        self.assertFalse(res["ok"])
        self.assertIn("App Password", res["error"])

        gm2 = GmailController(
            email_address="me@gmail.com",
            app_password="abcd efgh ijkl mnop",
            safe_mode=True,
            confirm_callback=lambda _msg: False,
        )
        blocked = gm2.send_email("you@gmail.com", "Hi", "Test")
        self.assertFalse(blocked["ok"])
        self.assertTrue(blocked.get("blocked"))

    def test_v2_agent_dispatches_social_tool(self) -> None:
        cfg = JarvisV2Config(voice_enabled=False)
        agent = JarvisV2Agent(config=cfg)
        with patch("webbrowser.open"):
            res, _img = agent._execute_tool("instagram_open", {"section": "direct"})
        self.assertTrue(res["ok"])
        self.assertIn("direct/inbox", res["url"])

    def test_youtube_controller_auth_and_studio(self) -> None:
        from jarvis_v2.apps.youtube import YouTubeController

        yt = YouTubeController()
        info = yt.get_channel_info()
        self.assertFalse(info["ok"])
        self.assertIn("YouTube Data API", info["error"])

        post = yt.post_comment("vid123", "Nice!")
        self.assertFalse(post["ok"])
        self.assertIn("OAuth Access Token", post["error"])

        yt2 = YouTubeController(channel_id="UC12345")
        with patch("webbrowser.open") as mock_open:
            st = yt2.open_studio("analytics")
        self.assertTrue(st["ok"])
        self.assertIn("channel/UC12345/analytics", mock_open.call_args[0][0])

        cfg = JarvisV2Config(voice_enabled=False, youtube_channel_id="UC12345")
        agent = JarvisV2Agent(config=cfg)
        with patch("webbrowser.open"):
            res, _ = agent._execute_tool("youtube_open_studio", {"section": "videos"})
        self.assertTrue(res["ok"])
        self.assertIn("UC12345/videos", res["url"])

    def test_pc_bridge_server_auth_and_sync(self) -> None:
        import httpx

        from jarvis_v2.bridge import PcBridgeServer

        cfg = JarvisV2Config(voice_enabled=False, bridge_token="secret123")
        agent = JarvisV2Agent(config=cfg)
        agent.memory.teach_skill("pc_skill", "PC Skill", "Run pytest")
        bridge = PcBridgeServer(agent=agent, host="127.0.0.1", port=0, token="secret123")
        info = bridge.start()
        self.assertTrue(info["ok"])
        base = f"http://127.0.0.1:{bridge.port}"
        try:
            # /health works without token
            r_health = httpx.get(f"{base}/health", timeout=5)
            self.assertEqual(r_health.status_code, 200)

            # /api/status rejects missing token
            r_unauth = httpx.get(f"{base}/api/status", timeout=5)
            self.assertEqual(r_unauth.status_code, 401)

            headers = {"X-Jarvis-Token": "secret123"}
            r_status = httpx.get(f"{base}/api/status", headers=headers, timeout=5)
            self.assertEqual(r_status.status_code, 200)
            self.assertEqual(r_status.json()["skills_count"], 1)

            # /api/sync merges phone skill into PC and returns combined list
            r_sync = httpx.post(
                f"{base}/api/sync",
                headers=headers,
                json={
                    "skills": [{"name": "phone_skill", "instructions": "Say hi"}],
                    "facts": [{"key": "city", "value": "Mumbai"}],
                },
                timeout=5,
            )
            self.assertEqual(r_sync.status_code, 200)
            names = {s["name"] for s in r_sync.json()["skills"]}
            self.assertEqual(names, {"pc_skill", "phone_skill"})
            self.assertEqual(r_sync.json()["facts"][0]["value"], "Mumbai")

            # /api/chat forwards command to PC agent
            with patch.object(agent, "run", return_value="Done on PC"):
                r_chat = httpx.post(
                    f"{base}/api/chat",
                    headers=headers,
                    json={"message": "open notepad"},
                    timeout=5,
                )
            self.assertEqual(r_chat.status_code, 200)
            self.assertEqual(r_chat.json()["reply"], "Done on PC")
        finally:
            bridge.stop()


if __name__ == "__main__":
    unittest.main()
