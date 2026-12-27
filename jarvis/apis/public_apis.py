"""Parser, search engine, and HTTP caller for github.com/public-apis/public-apis."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

from jarvis.config import get_app_dir, get_resource_path

PUBLIC_APIS_RAW_URL = (
    "https://raw.githubusercontent.com/public-apis/public-apis/master/README.md"
)

LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")


@dataclass
class PublicAPIEntry:
    category: str
    name: str
    url: str
    description: str
    auth: str
    https_or_transport: str
    cors_or_install: str


class PublicAPICatalog:
    """Loads, searches, refreshes, and invokes APIs from public-apis/public-apis."""

    def __init__(self) -> None:
        self.entries: List[PublicAPIEntry] = []
        self._load()

    @staticmethod
    def _cache_path() -> Path:
        return get_app_dir() / "public_apis_cache.json"

    @staticmethod
    def _bundled_readme_path() -> Path:
        return get_resource_path("data/public_apis_README.md")

    def _load(self) -> None:
        cache = self._cache_path()
        if cache.exists():
            try:
                raw = json.loads(cache.read_text(encoding="utf-8"))
                self.entries = [PublicAPIEntry(**item) for item in raw]
                if self.entries:
                    return
            except Exception:
                pass

        bundled = self._bundled_readme_path()
        if bundled.exists():
            self.entries = self.parse_markdown(bundled.read_text(encoding="utf-8"))
            self._save_cache()

    def _save_cache(self) -> None:
        cache = self._cache_path()
        cache.write_text(
            json.dumps([asdict(e) for e in self.entries], indent=2),
            encoding="utf-8",
        )

    @staticmethod
    def parse_markdown(md_text: str) -> List[PublicAPIEntry]:
        entries: List[PublicAPIEntry] = []
        current_category = "General"

        for line in md_text.splitlines():
            stripped = line.strip()
            if stripped.startswith("### "):
                current_category = stripped[4:].strip()
                continue

            if not stripped.startswith("|"):
                continue

            # Skip header and separator rows
            if stripped.startswith("|:") or stripped.startswith("|---") or "| API |" in stripped or "| Name |" in stripped:
                continue

            parts = [p.strip() for p in stripped.strip("|").split("|")]
            if len(parts) < 4:
                continue

            col0 = parts[0]
            m = LINK_RE.search(col0)
            if not m:
                continue
            name, url = m.group(1).strip(), m.group(2).strip()
            desc = parts[1]
            auth = parts[2].replace("`", "").strip()
            col3 = parts[3].replace("`", "").strip() if len(parts) > 3 else ""
            col4 = parts[4].replace("`", "").strip() if len(parts) > 4 else ""

            entries.append(
                PublicAPIEntry(
                    category=current_category,
                    name=name,
                    url=url,
                    description=desc,
                    auth=auth,
                    https_or_transport=col3,
                    cors_or_install=col4,
                )
            )
        return entries

    def refresh_from_github(self) -> Dict[str, Any]:
        """Download latest README.md from public-apis/public-apis on GitHub."""
        with httpx.Client(timeout=30.0) as client:
            resp = client.get(PUBLIC_APIS_RAW_URL)
            resp.raise_for_status()
            md = resp.text
        self.entries = self.parse_markdown(md)
        self._save_cache()
        return {"ok": True, "count": len(self.entries), "categories": len(self.list_categories())}

    def list_categories(self) -> List[str]:
        seen = []
        for e in self.entries:
            if e.category not in seen:
                seen.append(e.category)
        return seen

    def search(
        self,
        query: str,
        category: Optional[str] = None,
        no_auth_only: bool = False,
        limit: int = 15,
    ) -> List[Dict[str, Any]]:
        terms = [t.lower() for t in query.split() if t.strip()]
        scored: List[tuple[int, PublicAPIEntry]] = []

        for e in self.entries:
            if category and category.lower() not in e.category.lower():
                continue
            if no_auth_only and e.auth.lower() not in ("no", "none", ""):
                continue

            hay_name = e.name.lower()
            hay_desc = e.description.lower()
            hay_cat = e.category.lower()

            if not terms:
                scored.append((1, e))
                continue

            score = 0
            for t in terms:
                if t in hay_name:
                    score += 5
                if t in hay_cat:
                    score += 3
                if t in hay_desc:
                    score += 2
            if score > 0:
                scored.append((score, e))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [asdict(item[1]) for item in scored[:limit]]

    @staticmethod
    def call_api(
        url: str,
        method: str = "GET",
        params: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        json_body: Optional[Dict[str, Any]] = None,
        timeout: float = 20.0,
    ) -> Dict[str, Any]:
        """Make an HTTP request to a public API endpoint."""
        try:
            with httpx.Client(timeout=timeout, follow_redirects=True) as client:
                resp = client.request(
                    method=method.upper(),
                    url=url,
                    params=params,
                    headers=headers,
                    json=json_body,
                )
            content_type = resp.headers.get("content-type", "")
            body: Any
            if "application/json" in content_type:
                try:
                    body = resp.json()
                except Exception:
                    body = resp.text[:4000]
            else:
                body = resp.text[:4000]
            return {
                "ok": resp.status_code < 400,
                "status_code": resp.status_code,
                "url": str(resp.url),
                "body": body,
            }
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
