"""Screen capture and visual inspection utilities for JARVIS."""

from __future__ import annotations

import base64
import io
import platform
from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass
class ScreenFrame:
    width: int
    height: int
    base64_jpeg: str
    active_window: str = ""


class ScreenCapture:
    """Captures screenshots across Windows, macOS, and Linux."""

    @staticmethod
    def get_active_window_title() -> str:
        system = platform.system()
        try:
            if system == "Windows":
                import ctypes

                hwnd = ctypes.windll.user32.GetForegroundWindow()
                length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
                buf = ctypes.create_unicode_buffer(length + 1)
                ctypes.windll.user32.GetWindowTextW(hwnd, buf, length + 1)
                return buf.value
        except Exception:
            pass
        return ""

    @classmethod
    def capture(
        cls,
        monitor_index: int = 1,
        max_width: int = 1280,
        quality: int = 80,
        region: Optional[Tuple[int, int, int, int]] = None,
    ) -> ScreenFrame:
        """Capture the screen and return a resized base64 JPEG frame."""
        from PIL import Image

        img = None
        try:
            import mss

            with mss.mss() as sct:
                if region:
                    left, top, width, height = region
                    mon = {"left": left, "top": top, "width": width, "height": height}
                else:
                    monitors = sct.monitors
                    idx = monitor_index if monitor_index < len(monitors) else 0
                    mon = monitors[idx]
                shot = sct.grab(mon)
                img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
        except Exception:
            from PIL import ImageGrab

            img = ImageGrab.grab(bbox=region)

        orig_w, orig_h = img.size
        if max_width and orig_w > max_width:
            ratio = max_width / float(orig_w)
            new_h = max(1, int(orig_h * ratio))
            img = img.resize((max_width, new_h), Image.Resampling.LANCZOS)

        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=quality)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")

        return ScreenFrame(
            width=orig_w,
            height=orig_h,
            base64_jpeg=b64,
            active_window=cls.get_active_window_title(),
        )
