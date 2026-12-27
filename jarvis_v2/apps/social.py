"""WhatsApp, Instagram, and generic social/web app automation controller."""

from __future__ import annotations

import re
import time
import urllib.parse
import webbrowser
from typing import Any, Callable, Dict, Optional

APP_URLS: Dict[str, str] = {
    "gmail": "https://mail.google.com/",
    "whatsapp": "https://web.whatsapp.com/",
    "instagram": "https://www.instagram.com/",
    "instagram_dm": "https://www.instagram.com/direct/inbox/",
    "telegram": "https://web.telegram.org/",
    "discord": "https://discord.com/app",
    "twitter": "https://x.com/",
    "x": "https://x.com/",
    "linkedin": "https://www.linkedin.com/",
    "youtube": "https://www.youtube.com/",
    "github": "https://github.com/",
}


def normalize_phone(phone: str, default_country_code: str = "+91") -> str:
    """Normalize a phone number to international digits-only format for WhatsApp URLs."""
    raw = phone.strip()
    digits = re.sub(r"[^\d]", "", raw)
    if not digits:
        return ""
    if raw.startswith("+"):
        return digits
    cc_digits = re.sub(r"[^\d]", "", default_country_code)
    if len(digits) == 10 and cc_digits:
        return f"{cc_digits}{digits}"
    return digits


class SocialAppController:
    """Controls WhatsApp, Instagram, Telegram, Discord, X, YouTube, and other web apps."""

    def __init__(
        self,
        default_country_code: str = "+91",
        safe_mode: bool = True,
        confirm_callback: Optional[Callable[[str], bool]] = None,
    ) -> None:
        self.default_country_code = default_country_code
        self.safe_mode = safe_mode
        self.confirm_callback = confirm_callback

    def whatsapp_send_message(
        self,
        phone: str,
        message: str,
        auto_send: bool = False,
        wait_seconds: int = 8,
    ) -> Dict[str, Any]:
        """Open WhatsApp Web with a pre-filled message, and optionally press Enter to send."""
        norm = normalize_phone(phone, self.default_country_code)
        if not norm:
            return {"ok": False, "error": "Provide a valid phone number with country code (e.g. +919876543210)."}

        if auto_send and self.safe_mode and self.confirm_callback is not None:
            if not self.confirm_callback(f"Send WhatsApp message to +{norm}?\n\n{message}"):
                return {"ok": False, "blocked": True, "error": "User cancelled WhatsApp send."}

        encoded = urllib.parse.quote(message)
        url = f"https://web.whatsapp.com/send?phone={norm}&text={encoded}"
        webbrowser.open(url)

        if auto_send:
            try:
                import pyautogui

                time.sleep(max(3, min(wait_seconds, 20)))
                pyautogui.press("enter")
                return {"ok": True, "phone": f"+{norm}", "sent": True, "url": url}
            except Exception as exc:
                return {
                    "ok": True,
                    "phone": f"+{norm}",
                    "sent": False,
                    "note": f"Opened chat with pre-filled text, auto-send failed: {exc}",
                }

        return {
            "ok": True,
            "phone": f"+{norm}",
            "sent": False,
            "url": url,
            "note": "Opened WhatsApp Web with your message pre-filled. Press Enter to send (or call with auto_send=true).",
        }

    def whatsapp_open_chat(self) -> Dict[str, Any]:
        webbrowser.open(APP_URLS["whatsapp"])
        return {"ok": True, "url": APP_URLS["whatsapp"]}

    def instagram_open(self, section: str = "direct") -> Dict[str, Any]:
        s = section.lower().strip()
        if s in ("dm", "direct", "inbox", "messages"):
            url = APP_URLS["instagram_dm"]
        elif s in ("notifications", "activity"):
            url = "https://www.instagram.com/accounts/activity/"
        elif s in ("reels",):
            url = "https://www.instagram.com/reels/"
        else:
            url = APP_URLS["instagram"]
        webbrowser.open(url)
        return {"ok": True, "section": s, "url": url}

    def instagram_open_profile(self, username: str) -> Dict[str, Any]:
        clean = username.strip().lstrip("@").strip("/")
        if not clean:
            return {"ok": False, "error": "Provide a valid Instagram username."}
        url = f"https://www.instagram.com/{clean}/"
        webbrowser.open(url)
        return {"ok": True, "username": clean, "url": url}

    def instagram_prepare_dm(self, username: str, message: str) -> Dict[str, Any]:
        """Copy the DM text to clipboard and open Instagram Direct inbox so the user or screen agent can send it."""
        clean = username.strip().lstrip("@")
        try:
            import pyperclip

            pyperclip.copy(message)
            copied = True
        except Exception:
            copied = False
        webbrowser.open(APP_URLS["instagram_dm"])
        return {
            "ok": True,
            "username": clean,
            "clipboard_copied": copied,
            "url": APP_URLS["instagram_dm"],
            "note": (
                f"Opened Instagram Direct inbox and {'copied' if copied else 'prepared'} message for @{clean}. "
                "Use see_screen + mouse/keyboard tools or paste (Ctrl+V) to send."
            ),
        }

    def open_social_app(self, app_name: str, custom_url: str = "") -> Dict[str, Any]:
        key = app_name.lower().strip()
        url = custom_url.strip() if custom_url else APP_URLS.get(key, "")
        if not url:
            if "." in key:
                url = key if key.startswith("http") else f"https://{key}"
            else:
                return {
                    "ok": False,
                    "error": f"Unknown app '{app_name}'. Known apps: {', '.join(sorted(APP_URLS))}",
                }
        webbrowser.open(url)
        return {"ok": True, "app": app_name, "url": url}
