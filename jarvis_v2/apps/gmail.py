"""Gmail controller using IMAP/SMTP with Gmail App Password."""

from __future__ import annotations

import email
import imaplib
import smtplib
from email.header import decode_header
from email.message import EmailMessage
from typing import Any, Callable, Dict, List, Optional

IMAP_HOST = "imap.gmail.com"
SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 465


def _decode_str(value: Any) -> str:
    if not value:
        return ""
    parts = decode_header(str(value))
    out = []
    for chunk, enc in parts:
        if isinstance(chunk, bytes):
            out.append(chunk.decode(enc or "utf-8", errors="replace"))
        else:
            out.append(str(chunk))
    return "".join(out)


def _extract_body(msg: email.message.Message) -> str:
    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            disp = str(part.get("Content-Disposition") or "")
            if ctype == "text/plain" and "attachment" not in disp:
                payload = part.get_payload(decode=True)
                if payload:
                    return payload.decode(part.get_content_charset() or "utf-8", errors="replace")
    payload = msg.get_payload(decode=True)
    if payload:
        return payload.decode(msg.get_content_charset() or "utf-8", errors="replace")
    return ""


class GmailController:
    """Reads, searches, sends, and replies to Gmail via App Password."""

    def __init__(
        self,
        email_address: str = "",
        app_password: str = "",
        safe_mode: bool = True,
        confirm_callback: Optional[Callable[[str], bool]] = None,
    ) -> None:
        self.email_address = email_address.strip()
        self.app_password = app_password.replace(" ", "").strip()
        self.safe_mode = safe_mode
        self.confirm_callback = confirm_callback

    def update_credentials(self, email_address: str, app_password: str) -> None:
        self.email_address = email_address.strip()
        self.app_password = app_password.replace(" ", "").strip()

    def _require_creds(self) -> Optional[Dict[str, Any]]:
        if not self.email_address or not self.app_password:
            return {
                "ok": False,
                "error": (
                    "Gmail credentials not configured. Go to 'API Keys & Accounts' tab and enter "
                    "your Gmail address and 16-character Google App Password "
                    "(Google Account -> Security -> 2-Step Verification -> App passwords)."
                ),
            }
        return None

    def _imap_login(self) -> imaplib.IMAP4_SSL:
        conn = imaplib.IMAP4_SSL(IMAP_HOST)
        conn.login(self.email_address, self.app_password)
        return conn

    def list_emails(
        self,
        folder: str = "INBOX",
        limit: int = 10,
        unread_only: bool = False,
    ) -> Dict[str, Any]:
        err = self._require_creds()
        if err:
            return err
        try:
            with self._imap_login() as imap:
                imap.select(folder, readonly=True)
                criteria = "UNSEEN" if unread_only else "ALL"
                status, data = imap.search(None, criteria)
                if status != "OK":
                    return {"ok": False, "error": f"IMAP search failed: {status}"}
                ids = data[0].split()
                selected = ids[-limit:][::-1]
                items: List[Dict[str, Any]] = []
                for eid in selected:
                    st, msg_data = imap.fetch(eid, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
                    if st != "OK" or not msg_data or not isinstance(msg_data[0], tuple):
                        continue
                    hdr = email.message_from_bytes(msg_data[0][1])
                    items.append(
                        {
                            "id": eid.decode(),
                            "from": _decode_str(hdr.get("From")),
                            "subject": _decode_str(hdr.get("Subject")),
                            "date": _decode_str(hdr.get("Date")),
                        }
                    )
                return {"ok": True, "count": len(items), "emails": items}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def search_emails(self, query: str, limit: int = 10) -> Dict[str, Any]:
        err = self._require_creds()
        if err:
            return err
        try:
            with self._imap_login() as imap:
                imap.select("INBOX", readonly=True)
                safe_q = query.replace('"', "")
                status, data = imap.search(None, f'(OR SUBJECT "{safe_q}" FROM "{safe_q}")')
                if status != "OK":
                    return {"ok": False, "error": f"IMAP search failed: {status}"}
                ids = data[0].split()[-limit:][::-1]
                items: List[Dict[str, Any]] = []
                for eid in ids:
                    st, msg_data = imap.fetch(eid, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
                    if st != "OK" or not msg_data or not isinstance(msg_data[0], tuple):
                        continue
                    hdr = email.message_from_bytes(msg_data[0][1])
                    items.append(
                        {
                            "id": eid.decode(),
                            "from": _decode_str(hdr.get("From")),
                            "subject": _decode_str(hdr.get("Subject")),
                            "date": _decode_str(hdr.get("Date")),
                        }
                    )
                return {"ok": True, "count": len(items), "emails": items}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def read_email(self, email_id: str) -> Dict[str, Any]:
        err = self._require_creds()
        if err:
            return err
        try:
            with self._imap_login() as imap:
                imap.select("INBOX", readonly=True)
                st, msg_data = imap.fetch(email_id.encode(), "(RFC822)")
                if st != "OK" or not msg_data or not isinstance(msg_data[0], tuple):
                    return {"ok": False, "error": f"Email ID {email_id} not found."}
                msg = email.message_from_bytes(msg_data[0][1])
                return {
                    "ok": True,
                    "id": email_id,
                    "from": _decode_str(msg.get("From")),
                    "to": _decode_str(msg.get("To")),
                    "subject": _decode_str(msg.get("Subject")),
                    "date": _decode_str(msg.get("Date")),
                    "body": _extract_body(msg)[:6000],
                }
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def send_email(self, to: str, subject: str, body: str) -> Dict[str, Any]:
        err = self._require_creds()
        if err:
            return err
        if self.safe_mode and self.confirm_callback is not None:
            approved = self.confirm_callback(
                f"Send Gmail?\nTo: {to}\nSubject: {subject}\n\n{body[:400]}"
            )
            if not approved:
                return {"ok": False, "blocked": True, "error": "User cancelled sending email."}

        msg = EmailMessage()
        msg["From"] = self.email_address
        msg["To"] = to.strip()
        msg["Subject"] = subject.strip()
        msg.set_content(body)
        try:
            with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=20) as smtp:
                smtp.login(self.email_address, self.app_password)
                smtp.send_message(msg)
            return {"ok": True, "to": to, "subject": subject}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def reply_email(self, email_id: str, body: str) -> Dict[str, Any]:
        orig = self.read_email(email_id)
        if not orig.get("ok"):
            return orig
        to = orig.get("from", "")
        subj = orig.get("subject", "")
        if not subj.lower().startswith("re:"):
            subj = f"Re: {subj}"
        return self.send_email(to=to, subject=subj, body=body)
