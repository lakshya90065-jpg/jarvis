"""Computer control: mouse, keyboard, shell, files, apps, and clipboard."""

from __future__ import annotations

import os
import platform
import re
import subprocess
import webbrowser
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

DANGEROUS_PATTERNS = [
    r"\brm\s+-rf\s+/(\s|$)",
    r"\bformat\s+[a-zA-Z]:",
    r"\bmkfs\b",
    r"\bdel\s+/[sqf]+.*\\\*",
    r"\bshutdown\b",
    r"\brestart-computer\b",
    r"\breg\s+delete\b",
]


class ComputerController:
    """Executes OS-level, GUI, file, and shell actions on the user's computer."""

    def __init__(
        self,
        safe_mode: bool = True,
        confirm_callback: Optional[Callable[[str], bool]] = None,
    ) -> None:
        self.safe_mode = safe_mode
        self.confirm_callback = confirm_callback

    def _pyautogui(self):
        import pyautogui

        pyautogui.FAILSAFE = True
        pyautogui.PAUSE = 0.08
        return pyautogui

    def _is_dangerous(self, command: str) -> bool:
        low = command.lower()
        return any(re.search(pat, low) for pat in DANGEROUS_PATTERNS)

    def run_shell(self, command: str, timeout: int = 30) -> Dict[str, Any]:
        """Run a shell command (PowerShell on Windows, bash on Linux/macOS)."""
        if self.safe_mode and self._is_dangerous(command):
            if self.confirm_callback is None or not self.confirm_callback(
                f"Potentially destructive command:\n{command}\nAllow execution?"
            ):
                return {
                    "ok": False,
                    "blocked": True,
                    "error": "Blocked by safe_mode. Disable safe_mode or approve to run.",
                }

        system = platform.system()
        if system == "Windows":
            cmd = ["powershell", "-NoProfile", "-Command", command]
        else:
            cmd = ["bash", "-lc", command]

        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            return {
                "ok": proc.returncode == 0,
                "returncode": proc.returncode,
                "stdout": proc.stdout[-6000:],
                "stderr": proc.stderr[-3000:],
            }
        except subprocess.TimeoutExpired:
            return {"ok": False, "error": f"Command timed out after {timeout}s"}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def mouse_move(self, x: int, y: int, duration: float = 0.2) -> Dict[str, Any]:
        pg = self._pyautogui()
        pg.moveTo(x, y, duration=duration)
        return {"ok": True, "x": x, "y": y}

    def mouse_click(
        self,
        x: Optional[int] = None,
        y: Optional[int] = None,
        button: str = "left",
        clicks: int = 1,
    ) -> Dict[str, Any]:
        pg = self._pyautogui()
        pg.click(x=x, y=y, button=button, clicks=clicks)
        pos = pg.position()
        return {"ok": True, "x": pos.x, "y": pos.y, "button": button, "clicks": clicks}

    def mouse_scroll(self, clicks: int, x: Optional[int] = None, y: Optional[int] = None) -> Dict[str, Any]:
        pg = self._pyautogui()
        pg.scroll(clicks, x=x, y=y)
        return {"ok": True, "clicks": clicks}

    def keyboard_type(self, text: str, interval: float = 0.01) -> Dict[str, Any]:
        pg = self._pyautogui()
        pg.write(text, interval=interval)
        return {"ok": True, "typed_length": len(text)}

    def keyboard_hotkey(self, keys: List[str]) -> Dict[str, Any]:
        pg = self._pyautogui()
        pg.hotkey(*keys)
        return {"ok": True, "keys": keys}

    def keyboard_press(self, key: str) -> Dict[str, Any]:
        pg = self._pyautogui()
        pg.press(key)
        return {"ok": True, "key": key}

    def open_url(self, url: str) -> Dict[str, Any]:
        webbrowser.open(url)
        return {"ok": True, "url": url}

    def open_application(self, target: str) -> Dict[str, Any]:
        """Launch an application or file using OS native launcher."""
        system = platform.system()
        try:
            if system == "Windows":
                os.startfile(target)  # type: ignore[attr-defined]
            elif system == "Darwin":
                subprocess.Popen(["open", target])
            else:
                subprocess.Popen(["xdg-open", target])
            return {"ok": True, "launched": target}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def read_file(self, path: str, max_chars: int = 12000) -> Dict[str, Any]:
        p = Path(path).expanduser()
        if not p.exists():
            return {"ok": False, "error": f"File not found: {p}"}
        try:
            content = p.read_text(encoding="utf-8", errors="replace")
            return {
                "ok": True,
                "path": str(p),
                "content": content[:max_chars],
                "truncated": len(content) > max_chars,
            }
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def write_file(self, path: str, content: str, append: bool = False) -> Dict[str, Any]:
        p = Path(path).expanduser()
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            if append:
                with p.open("a", encoding="utf-8") as f:
                    f.write(content)
            else:
                p.write_text(content, encoding="utf-8")
            return {"ok": True, "path": str(p), "bytes": len(content.encode("utf-8"))}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def list_dir(self, path: str = ".") -> Dict[str, Any]:
        p = Path(path).expanduser()
        if not p.exists() or not p.is_dir():
            return {"ok": False, "error": f"Directory not found: {p}"}
        items = []
        for entry in sorted(p.iterdir(), key=lambda e: (not e.is_dir(), e.name.lower()))[:200]:
            items.append(
                {
                    "name": entry.name,
                    "type": "dir" if entry.is_dir() else "file",
                    "size": entry.stat().st_size if entry.is_file() else 0,
                }
            )
        return {"ok": True, "path": str(p.resolve()), "items": items}

    def clipboard_get(self) -> Dict[str, Any]:
        import pyperclip

        return {"ok": True, "text": pyperclip.paste()}

    def clipboard_set(self, text: str) -> Dict[str, Any]:
        import pyperclip

        pyperclip.copy(text)
        return {"ok": True, "length": len(text)}
