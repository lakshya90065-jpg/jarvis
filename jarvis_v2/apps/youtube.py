"""YouTube channel controller via YouTube Data API v3 + Studio shortcuts."""

from __future__ import annotations

import json
import mimetypes
import webbrowser
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import httpx

YT_API_BASE = "https://www.googleapis.com/youtube/v3"
YT_UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"

STUDIO_URLS: Dict[str, str] = {
    "studio": "https://studio.youtube.com/",
    "dashboard": "https://studio.youtube.com/",
    "content": "https://studio.youtube.com/channel/UC/videos",
    "videos": "https://studio.youtube.com/channel/UC/videos",
    "analytics": "https://studio.youtube.com/channel/UC/analytics",
    "comments": "https://studio.youtube.com/channel/UC/comments",
    "upload": "https://www.youtube.com/upload",
    "home": "https://www.youtube.com/",
}


class YouTubeController:
    """Controls a YouTube channel: stats, videos, comments, metadata updates, and uploads."""

    def __init__(
        self,
        api_key: str = "",
        channel_id: str = "",
        access_token: str = "",
        safe_mode: bool = True,
        confirm_callback: Optional[Callable[[str], bool]] = None,
    ) -> None:
        self.api_key = api_key.strip()
        self.channel_id = channel_id.strip()
        self.access_token = access_token.strip()
        self.safe_mode = safe_mode
        self.confirm_callback = confirm_callback

    def update_credentials(
        self,
        api_key: str = "",
        channel_id: str = "",
        access_token: str = "",
    ) -> None:
        self.api_key = api_key.strip()
        self.channel_id = channel_id.strip()
        self.access_token = access_token.strip()

    def _auth_headers(self) -> Dict[str, str]:
        if self.access_token:
            return {"Authorization": f"Bearer {self.access_token}"}
        return {}

    def _require_read_auth(self) -> Optional[Dict[str, Any]]:
        if not self.api_key and not self.access_token:
            return {
                "ok": False,
                "error": (
                    "YouTube credentials not configured. Add a YouTube Data API v3 Key "
                    "(or OAuth Access Token) in 'API Keys & Accounts'."
                ),
            }
        return None

    def _require_oauth(self) -> Optional[Dict[str, Any]]:
        if not self.access_token:
            return {
                "ok": False,
                "error": (
                    "This action modifies your YouTube channel and requires a YouTube OAuth "
                    "Access Token in 'API Keys & Accounts' (scope: youtube.force-ssl or youtube)."
                ),
            }
        return None

    def _get_json(self, path: str, params: Dict[str, Any]) -> Dict[str, Any]:
        req_params = dict(params)
        if not self.access_token and self.api_key:
            req_params["key"] = self.api_key
        with httpx.Client(timeout=20.0) as client:
            resp = client.get(f"{YT_API_BASE}/{path}", params=req_params, headers=self._auth_headers())
            if resp.status_code >= 400:
                return {"ok": False, "status_code": resp.status_code, "error": resp.text[:500]}
            return {"ok": True, "data": resp.json()}

    def get_channel_info(self, channel_id_or_handle: str = "") -> Dict[str, Any]:
        err = self._require_read_auth()
        if err:
            return err

        target = (channel_id_or_handle or self.channel_id).strip()
        params: Dict[str, Any] = {"part": "snippet,statistics,contentDetails"}
        if target.startswith("@"):
            params["forHandle"] = target
        elif target:
            params["id"] = target
        elif self.access_token:
            params["mine"] = "true"
        else:
            return {
                "ok": False,
                "error": "Provide a YouTube Channel ID (UC...) or @handle in Settings or the query.",
            }

        res = self._get_json("channels", params)
        if not res.get("ok"):
            return res

        items = res["data"].get("items") or []
        if not items:
            return {"ok": False, "error": f"No YouTube channel found for '{target or 'mine'}'."}

        ch = items[0]
        snip = ch.get("snippet", {})
        stats = ch.get("statistics", {})
        uploads_pl = ch.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads", "")
        return {
            "ok": True,
            "channel_id": ch.get("id", ""),
            "title": snip.get("title", ""),
            "handle": snip.get("customUrl", ""),
            "description": snip.get("description", "")[:500],
            "subscribers": stats.get("subscriberCount", "0"),
            "views": stats.get("viewCount", "0"),
            "videos": stats.get("videoCount", "0"),
            "uploads_playlist_id": uploads_pl,
        }

    def list_videos(self, max_results: int = 10, channel_id_or_handle: str = "") -> Dict[str, Any]:
        ch = self.get_channel_info(channel_id_or_handle)
        if not ch.get("ok"):
            return ch

        uploads_pl = ch.get("uploads_playlist_id", "")
        if not uploads_pl:
            return {"ok": False, "error": "Could not locate uploads playlist for this channel."}

        pl_res = self._get_json(
            "playlistItems",
            {
                "part": "snippet,contentDetails",
                "playlistId": uploads_pl,
                "maxResults": max(1, min(int(max_results), 25)),
            },
        )
        if not pl_res.get("ok"):
            return pl_res

        video_ids: List[str] = []
        basic_map: Dict[str, Dict[str, Any]] = {}
        for item in pl_res["data"].get("items") or []:
            vid = item.get("contentDetails", {}).get("videoId", "")
            snip = item.get("snippet", {})
            if vid:
                video_ids.append(vid)
                basic_map[vid] = {
                    "video_id": vid,
                    "title": snip.get("title", ""),
                    "published_at": snip.get("publishedAt", ""),
                    "url": f"https://www.youtube.com/watch?v={vid}",
                }

        if not video_ids:
            return {"ok": True, "channel": ch["title"], "videos": []}

        v_res = self._get_json(
            "videos",
            {"part": "snippet,statistics,status", "id": ",".join(video_ids)},
        )
        if v_res.get("ok"):
            for v in v_res["data"].get("items") or []:
                vid = v.get("id", "")
                if vid in basic_map:
                    stats = v.get("statistics", {})
                    basic_map[vid]["views"] = stats.get("viewCount", "0")
                    basic_map[vid]["likes"] = stats.get("likeCount", "0")
                    basic_map[vid]["comments"] = stats.get("commentCount", "0")
                    basic_map[vid]["privacy"] = v.get("status", {}).get("privacyStatus", "")

        return {
            "ok": True,
            "channel": ch["title"],
            "count": len(video_ids),
            "videos": [basic_map[v] for v in video_ids],
        }

    def list_comments(self, video_id: str, max_results: int = 15) -> Dict[str, Any]:
        err = self._require_read_auth()
        if err:
            return err

        res = self._get_json(
            "commentThreads",
            {
                "part": "snippet",
                "videoId": video_id.strip(),
                "maxResults": max(1, min(int(max_results), 50)),
                "order": "time",
            },
        )
        if not res.get("ok"):
            return res

        comments = []
        for item in res["data"].get("items") or []:
            top = item.get("snippet", {}).get("topLevelComment", {})
            snip = top.get("snippet", {})
            comments.append(
                {
                    "comment_id": top.get("id", ""),
                    "author": snip.get("authorDisplayName", ""),
                    "text": snip.get("textOriginal", ""),
                    "likes": snip.get("likeCount", 0),
                    "published_at": snip.get("publishedAt", ""),
                }
            )
        return {"ok": True, "video_id": video_id, "count": len(comments), "comments": comments}

    def post_comment(self, video_id: str, text: str) -> Dict[str, Any]:
        err = self._require_oauth()
        if err:
            return err

        if self.safe_mode and self.confirm_callback is not None:
            if not self.confirm_callback(f"Post comment on YouTube video {video_id}?\n\n{text}"):
                return {"ok": False, "blocked": True, "error": "User cancelled posting comment."}

        payload = {
            "snippet": {
                "videoId": video_id.strip(),
                "topLevelComment": {"snippet": {"textOriginal": text.strip()}},
            }
        }
        headers = {**self._auth_headers(), "Content-Type": "application/json"}
        with httpx.Client(timeout=20.0) as client:
            resp = client.post(
                f"{YT_API_BASE}/commentThreads",
                params={"part": "snippet"},
                headers=headers,
                json=payload,
            )
            if resp.status_code >= 400:
                return {"ok": False, "status_code": resp.status_code, "error": resp.text[:500]}
            data = resp.json()
        return {"ok": True, "comment_id": data.get("id", ""), "video_id": video_id}

    def reply_to_comment(self, parent_comment_id: str, text: str) -> Dict[str, Any]:
        err = self._require_oauth()
        if err:
            return err

        if self.safe_mode and self.confirm_callback is not None:
            if not self.confirm_callback(f"Reply to YouTube comment {parent_comment_id}?\n\n{text}"):
                return {"ok": False, "blocked": True, "error": "User cancelled reply."}

        payload = {"snippet": {"parentId": parent_comment_id.strip(), "textOriginal": text.strip()}}
        headers = {**self._auth_headers(), "Content-Type": "application/json"}
        with httpx.Client(timeout=20.0) as client:
            resp = client.post(
                f"{YT_API_BASE}/comments",
                params={"part": "snippet"},
                headers=headers,
                json=payload,
            )
            if resp.status_code >= 400:
                return {"ok": False, "status_code": resp.status_code, "error": resp.text[:500]}
            data = resp.json()
        return {"ok": True, "reply_id": data.get("id", "")}

    def update_video(
        self,
        video_id: str,
        title: Optional[str] = None,
        description: Optional[str] = None,
        tags: Optional[List[str]] = None,
        privacy_status: Optional[str] = None,
    ) -> Dict[str, Any]:
        err = self._require_oauth()
        if err:
            return err

        cur = self._get_json("videos", {"part": "snippet,status", "id": video_id.strip()})
        if not cur.get("ok"):
            return cur
        items = cur["data"].get("items") or []
        if not items:
            return {"ok": False, "error": f"Video {video_id} not found."}

        existing_snip = items[0].get("snippet", {})
        existing_status = items[0].get("status", {})

        new_snip = {
            "title": (title if title is not None else existing_snip.get("title", "")).strip(),
            "description": description if description is not None else existing_snip.get("description", ""),
            "categoryId": existing_snip.get("categoryId", "22"),
            "tags": tags if tags is not None else existing_snip.get("tags", []),
        }
        new_status = {
            "privacyStatus": privacy_status or existing_status.get("privacyStatus", "private")
        }

        if self.safe_mode and self.confirm_callback is not None:
            if not self.confirm_callback(
                f"Update YouTube video {video_id}?\nTitle: {new_snip['title']}\nPrivacy: {new_status['privacyStatus']}"
            ):
                return {"ok": False, "blocked": True, "error": "User cancelled video update."}

        payload = {"id": video_id.strip(), "snippet": new_snip, "status": new_status}
        headers = {**self._auth_headers(), "Content-Type": "application/json"}
        with httpx.Client(timeout=20.0) as client:
            resp = client.put(
                f"{YT_API_BASE}/videos",
                params={"part": "snippet,status"},
                headers=headers,
                json=payload,
            )
            if resp.status_code >= 400:
                return {"ok": False, "status_code": resp.status_code, "error": resp.text[:500]}
        return {"ok": True, "video_id": video_id, "title": new_snip["title"], "privacy": new_status["privacyStatus"]}

    def upload_video(
        self,
        file_path: str,
        title: str,
        description: str = "",
        tags: Optional[List[str]] = None,
        privacy_status: str = "private",
    ) -> Dict[str, Any]:
        err = self._require_oauth()
        if err:
            return err

        p = Path(file_path).expanduser()
        if not p.exists() or not p.is_file():
            return {"ok": False, "error": f"Video file not found: {p}"}

        if self.safe_mode and self.confirm_callback is not None:
            if not self.confirm_callback(
                f"Upload video to YouTube?\nFile: {p.name}\nTitle: {title}\nPrivacy: {privacy_status}"
            ):
                return {"ok": False, "blocked": True, "error": "User cancelled video upload."}

        mime = mimetypes.guess_type(str(p))[0] or "video/mp4"
        metadata = {
            "snippet": {
                "title": title.strip(),
                "description": description,
                "tags": tags or [],
                "categoryId": "22",
            },
            "status": {"privacyStatus": privacy_status},
        }
        try:
            with httpx.Client(timeout=300.0) as client:
                init_resp = client.post(
                    YT_UPLOAD_URL,
                    params={"uploadType": "resumable", "part": "snippet,status"},
                    headers={
                        **self._auth_headers(),
                        "Content-Type": "application/json; charset=UTF-8",
                        "X-Upload-Content-Type": mime,
                        "X-Upload-Content-Length": str(p.stat().st_size),
                    },
                    content=json.dumps(metadata),
                )
                if init_resp.status_code >= 400:
                    return {"ok": False, "status_code": init_resp.status_code, "error": init_resp.text[:500]}

                upload_url = init_resp.headers.get("Location")
                if not upload_url:
                    return {"ok": False, "error": "YouTube did not return a resumable upload URL."}

                with p.open("rb") as f:
                    up_resp = client.put(
                        upload_url,
                        headers={"Content-Type": mime},
                        content=f.read(),
                    )
                if up_resp.status_code >= 400:
                    return {"ok": False, "status_code": up_resp.status_code, "error": up_resp.text[:500]}
                data = up_resp.json()
                vid = data.get("id", "")
                return {
                    "ok": True,
                    "video_id": vid,
                    "url": f"https://www.youtube.com/watch?v={vid}" if vid else "",
                    "privacy": privacy_status,
                }
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def open_studio(self, section: str = "studio") -> Dict[str, Any]:
        key = section.lower().strip()
        url = STUDIO_URLS.get(key, STUDIO_URLS["studio"])
        if self.channel_id.startswith("UC") and "/channel/UC/" in url:
            url = url.replace("/channel/UC/", f"/channel/{self.channel_id}/")
        elif self.channel_id.startswith("@") and key == "channel":
            url = f"https://www.youtube.com/{self.channel_id}"
        webbrowser.open(url)
        return {"ok": True, "section": key, "url": url}
