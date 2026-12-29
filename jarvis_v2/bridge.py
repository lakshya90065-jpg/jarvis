"""Lightweight PC <-> Phone Bridge HTTP server for JARVIS v2."""

from __future__ import annotations

import json
import platform
import secrets
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import TYPE_CHECKING, Any, Callable, Dict, Optional

from jarvis.control import ScreenCapture

if TYPE_CHECKING:
    from jarvis_v2.agent import JarvisV2Agent


def generate_bridge_token() -> str:
    return secrets.token_hex(8)


def get_local_ip() -> str:
    """Best-effort detection of the PC's LAN IPv4 address."""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(0.5)
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]
        sock.close()
        return ip
    except Exception:
        return "127.0.0.1"


class PcBridgeServer:
    """Authenticated local Wi-Fi HTTP bridge allowing JARVIS-v2.apk to control this PC."""

    def __init__(
        self,
        agent: "JarvisV2Agent",
        host: str = "0.0.0.0",
        port: int = 8765,
        token: str = "",
        log_callback: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.agent = agent
        self.host = host
        self.port = int(port)
        self.token = token or generate_bridge_token()
        self.log_callback = log_callback
        self._server: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None

    def _log(self, msg: str) -> None:
        if self.log_callback:
            try:
                self.log_callback(msg)
            except Exception:
                pass

    @property
    def is_running(self) -> bool:
        return self._server is not None and self._thread is not None and self._thread.is_alive()

    def get_connect_url(self) -> str:
        return f"http://{get_local_ip()}:{self.port}"

    def start(self) -> Dict[str, Any]:
        if self.is_running:
            return {"ok": True, "url": self.get_connect_url(), "already_running": True}

        bridge = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                # Suppress noisy stdout logging
                return

            def _send_json(self, status: int, data: Dict[str, Any]) -> None:
                body = json.dumps(data).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _check_auth(self) -> bool:
                provided = (self.headers.get("X-Jarvis-Token") or "").strip()
                if not provided or not secrets.compare_digest(provided, bridge.token):
                    self._send_json(401, {"ok": False, "error": "Invalid or missing X-Jarvis-Token."})
                    return False
                return True

            def _read_json(self) -> Dict[str, Any]:
                length = int(self.headers.get("Content-Length") or "0")
                if length <= 0:
                    return {}
                raw = self.rfile.read(length).decode("utf-8", errors="replace")
                return json.loads(raw) if raw.strip() else {}

            def do_GET(self) -> None:
                if self.path == "/health":
                    self._send_json(
                        200,
                        {"ok": True, "app": "JARVIS v2", "port": bridge.port},
                    )
                    return

                if not self._check_auth():
                    return

                if self.path == "/api/status":
                    bridge._log(f"Phone checked status ({self.client_address[0]})")
                    self._send_json(
                        200,
                        {
                            "ok": True,
                            "os": f"{platform.system()} {platform.release()}",
                            "providers": bridge.agent.config.configured_providers(),
                            "skills_count": len(bridge.agent.memory.list_skills()),
                            "facts_count": len(bridge.agent.memory.list_facts()),
                        },
                    )
                    return

                if self.path == "/api/screen":
                    bridge._log(f"Phone requested PC screen ({self.client_address[0]})")
                    try:
                        frame = ScreenCapture.capture(max_width=1024, quality=70)
                        self._send_json(
                            200,
                            {
                                "ok": True,
                                "width": frame.width,
                                "height": frame.height,
                                "active_window": frame.active_window,
                                "image_base64": frame.base64_jpeg,
                            },
                        )
                    except Exception as exc:
                        self._send_json(500, {"ok": False, "error": str(exc)})
                    return

                self._send_json(404, {"ok": False, "error": f"Unknown path: {self.path}"})

            def do_POST(self) -> None:
                if not self._check_auth():
                    return

                try:
                    payload = self._read_json()
                except Exception as exc:
                    self._send_json(400, {"ok": False, "error": f"Invalid JSON: {exc}"})
                    return

                if self.path == "/api/chat":
                    msg = str(payload.get("message") or "").strip()
                    inc_scr = bool(payload.get("include_screen", False))
                    if not msg:
                        self._send_json(400, {"ok": False, "error": "Missing 'message'."})
                        return
                    bridge._log(f"Phone command: {msg[:80]}")
                    reply = bridge.agent.run(msg, include_screen=inc_scr, speak_reply=False)
                    self._send_json(200, {"ok": True, "reply": reply})
                    return

                if self.path == "/api/autofix":
                    cmd = str(payload.get("command") or "").strip()
                    fpath = str(payload.get("file_path") or "").strip() or None
                    if not cmd:
                        self._send_json(400, {"ok": False, "error": "Missing 'command'."})
                        return
                    bridge._log(f"Phone Auto-Fix: {cmd[:80]}")
                    res = bridge.agent.fixer.run_and_fix(
                        cmd,
                        file_path=fpath,
                        max_attempts=bridge.agent.v2_config.auto_fix_max_attempts,
                    )
                    self._send_json(200, res)
                    return

                if self.path == "/api/sync":
                    bridge._log(f"Phone synced memory ({self.client_address[0]})")
                    for s in payload.get("skills") or []:
                        name = str(s.get("name") or "").strip()
                        inst = str(s.get("instructions") or "").strip()
                        if name and inst:
                            bridge.agent.memory.teach_skill(name, name, inst)
                    for f in payload.get("facts") or []:
                        key = str(f.get("key") or "").strip()
                        val = str(f.get("value") or "").strip()
                        if key and val:
                            bridge.agent.memory.learn_fact(key, val, category="phone_sync")

                    self._send_json(
                        200,
                        {
                            "ok": True,
                            "skills": [
                                {"name": s["name"], "instructions": s["instructions"]}
                                for s in bridge.agent.memory.list_skills()
                            ],
                            "facts": [
                                {"key": f["key"], "value": f["value"]}
                                for f in bridge.agent.memory.list_facts()
                            ],
                        },
                    )
                    return

                self._send_json(404, {"ok": False, "error": f"Unknown path: {self.path}"})

        try:
            self._server = ThreadingHTTPServer((self.host, self.port), Handler)
        except Exception as exc:
            self._server = None
            return {"ok": False, "error": str(exc)}

        self.port = self._server.server_address[1]
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        self._log(f"Bridge started at {self.get_connect_url()}")
        return {"ok": True, "url": self.get_connect_url(), "port": self.port}

    def stop(self) -> None:
        if self._server is not None:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception:
                pass
            self._server = None
            self._thread = None
            self._log("Bridge stopped.")
