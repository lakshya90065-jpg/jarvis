"""JARVIS v2 Agent: extends v1 with self-healing code fixing, Gmail, WhatsApp, and Instagram tools."""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from jarvis.agent import JARVIS_TOOLS, JarvisAgent, _tool_def
from jarvis_v2.apps import GmailController, SocialAppController, YouTubeController
from jarvis_v2.coder import AutoCodeFixer
from jarvis_v2.config import JarvisV2Config

V2_EXTRA_TOOLS: List[Dict[str, Any]] = [
    _tool_def(
        "auto_fix_code",
        "Run a code file or build/test command and automatically diagnose, install missing packages, patch bugs (with .jarvis.bak backup), and retry until it passes.",
        {
            "command": {"type": "string", "description": "Command to run (e.g. 'python app.py', 'pytest', 'npm run build')."},
            "file_path": {"type": "string", "description": "Optional main source file path."},
            "cwd": {"type": "string", "description": "Optional working directory."},
            "max_attempts": {"type": "integer", "default": 5},
        },
        required=["command"],
    ),
    _tool_def(
        "diagnose_error",
        "Analyze a pasted traceback or compiler error and patch the failing file if found.",
        {
            "error_text": {"type": "string"},
            "file_path": {"type": "string"},
        },
        required=["error_text"],
    ),
    _tool_def(
        "gmail_list_emails",
        "List recent emails in the user's Gmail inbox.",
        {
            "folder": {"type": "string", "default": "INBOX"},
            "limit": {"type": "integer", "default": 10},
            "unread_only": {"type": "boolean", "default": False},
        },
    ),
    _tool_def(
        "gmail_search_emails",
        "Search Gmail inbox by sender or subject keyword.",
        {
            "query": {"type": "string"},
            "limit": {"type": "integer", "default": 10},
        },
        required=["query"],
    ),
    _tool_def(
        "gmail_read_email",
        "Read the full body of a Gmail email by ID.",
        {"email_id": {"type": "string"}},
        required=["email_id"],
    ),
    _tool_def(
        "gmail_send_email",
        "Send an email via Gmail (requires App Password in Settings).",
        {
            "to": {"type": "string"},
            "subject": {"type": "string"},
            "body": {"type": "string"},
        },
        required=["to", "subject", "body"],
    ),
    _tool_def(
        "gmail_reply_email",
        "Reply to an existing Gmail message by ID.",
        {
            "email_id": {"type": "string"},
            "body": {"type": "string"},
        },
        required=["email_id", "body"],
    ),
    _tool_def(
        "whatsapp_send_message",
        "Open WhatsApp Web with a pre-filled message to a phone number (and optionally auto-send).",
        {
            "phone": {"type": "string", "description": "Phone number with or without country code."},
            "message": {"type": "string"},
            "auto_send": {"type": "boolean", "default": False},
        },
        required=["phone", "message"],
    ),
    _tool_def(
        "instagram_open",
        "Open Instagram (direct, home, notifications, or reels).",
        {"section": {"type": "string", "default": "direct"}},
    ),
    _tool_def(
        "instagram_open_profile",
        "Open an Instagram user profile in the browser.",
        {"username": {"type": "string"}},
        required=["username"],
    ),
    _tool_def(
        "instagram_prepare_dm",
        "Copy a DM message to the clipboard and open Instagram Direct inbox for the user or screen tools to send.",
        {
            "username": {"type": "string"},
            "message": {"type": "string"},
        },
        required=["username", "message"],
    ),
    _tool_def(
        "open_social_app",
        "Open Gmail, WhatsApp, Instagram, Telegram, Discord, X/Twitter, LinkedIn, YouTube, GitHub, or any website.",
        {
            "app_name": {"type": "string"},
            "custom_url": {"type": "string", "default": ""},
        },
        required=["app_name"],
    ),
    _tool_def(
        "youtube_channel_info",
        "Get YouTube channel stats (title, handle, subscribers, total views, video count).",
        {"channel_id_or_handle": {"type": "string", "default": ""}},
    ),
    _tool_def(
        "youtube_list_videos",
        "List recent uploaded videos on your YouTube channel with views, likes, and comments.",
        {
            "max_results": {"type": "integer", "default": 10},
            "channel_id_or_handle": {"type": "string", "default": ""},
        },
    ),
    _tool_def(
        "youtube_list_comments",
        "List recent comments on a YouTube video.",
        {
            "video_id": {"type": "string"},
            "max_results": {"type": "integer", "default": 15},
        },
        required=["video_id"],
    ),
    _tool_def(
        "youtube_post_comment",
        "Post a top-level comment on a YouTube video (requires OAuth Access Token).",
        {
            "video_id": {"type": "string"},
            "text": {"type": "string"},
        },
        required=["video_id", "text"],
    ),
    _tool_def(
        "youtube_reply_comment",
        "Reply to an existing YouTube comment (requires OAuth Access Token).",
        {
            "parent_comment_id": {"type": "string"},
            "text": {"type": "string"},
        },
        required=["parent_comment_id", "text"],
    ),
    _tool_def(
        "youtube_update_video",
        "Update a YouTube video's title, description, tags, or privacy status (requires OAuth Access Token).",
        {
            "video_id": {"type": "string"},
            "title": {"type": "string"},
            "description": {"type": "string"},
            "tags": {"type": "array", "items": {"type": "string"}},
            "privacy_status": {"type": "string", "enum": ["public", "unlisted", "private"]},
        },
        required=["video_id"],
    ),
    _tool_def(
        "youtube_upload_video",
        "Upload a local video file to your YouTube channel (requires OAuth Access Token).",
        {
            "file_path": {"type": "string"},
            "title": {"type": "string"},
            "description": {"type": "string", "default": ""},
            "tags": {"type": "array", "items": {"type": "string"}},
            "privacy_status": {"type": "string", "enum": ["public", "unlisted", "private"], "default": "private"},
        },
        required=["file_path", "title"],
    ),
    _tool_def(
        "youtube_open_studio",
        "Open YouTube Studio (studio, videos, analytics, comments, upload, channel).",
        {"section": {"type": "string", "default": "studio"}},
    ),
]


class JarvisV2Agent(JarvisAgent):
    """JARVIS v2 autonomous assistant with self-healing code fixing and Gmail/WhatsApp/Instagram control."""

    def __init__(
        self,
        config: Optional[JarvisV2Config] = None,
        confirm_callback: Optional[Callable[[str], bool]] = None,
        status_callback: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.v2_config = config or JarvisV2Config.load()
        super().__init__(
            config=self.v2_config,
            confirm_callback=confirm_callback,
            status_callback=status_callback,
        )
        self.fixer = AutoCodeFixer(
            router=self.router,
            auto_install_packages=self.v2_config.auto_install_packages,
            log_callback=self._emit,
        )
        self.gmail = GmailController(
            email_address=self.v2_config.gmail_address,
            app_password=self.v2_config.gmail_app_password,
            safe_mode=self.v2_config.safe_mode,
            confirm_callback=confirm_callback,
        )
        self.social = SocialAppController(
            default_country_code=self.v2_config.default_country_code,
            safe_mode=self.v2_config.safe_mode,
            confirm_callback=confirm_callback,
        )
        self.youtube = YouTubeController(
            api_key=self.v2_config.youtube_api_key,
            channel_id=self.v2_config.youtube_channel_id,
            access_token=self.v2_config.youtube_access_token,
            safe_mode=self.v2_config.safe_mode,
            confirm_callback=confirm_callback,
        )

    def _execute_tool(self, name: str, args: Dict[str, Any]) -> tuple[Dict[str, Any], Optional[str]]:
        if name == "auto_fix_code":
            res = self.fixer.run_and_fix(
                command=args["command"],
                file_path=args.get("file_path"),
                cwd=args.get("cwd"),
                max_attempts=int(args.get("max_attempts", self.v2_config.auto_fix_max_attempts)),
            )
            return res, None
        if name == "diagnose_error":
            return self.fixer.analyze_error_text(args["error_text"], args.get("file_path")), None
        if name == "gmail_list_emails":
            return (
                self.gmail.list_emails(
                    folder=args.get("folder", "INBOX"),
                    limit=int(args.get("limit", 10)),
                    unread_only=bool(args.get("unread_only", False)),
                ),
                None,
            )
        if name == "gmail_search_emails":
            return self.gmail.search_emails(args["query"], int(args.get("limit", 10))), None
        if name == "gmail_read_email":
            return self.gmail.read_email(str(args["email_id"])), None
        if name == "gmail_send_email":
            return self.gmail.send_email(args["to"], args["subject"], args["body"]), None
        if name == "gmail_reply_email":
            return self.gmail.reply_email(str(args["email_id"]), args["body"]), None
        if name == "whatsapp_send_message":
            return (
                self.social.whatsapp_send_message(
                    phone=args["phone"],
                    message=args["message"],
                    auto_send=bool(args.get("auto_send", False)),
                ),
                None,
            )
        if name == "instagram_open":
            return self.social.instagram_open(args.get("section", "direct")), None
        if name == "instagram_open_profile":
            return self.social.instagram_open_profile(args["username"]), None
        if name == "instagram_prepare_dm":
            return self.social.instagram_prepare_dm(args["username"], args["message"]), None
        if name == "open_social_app":
            return self.social.open_social_app(args["app_name"], args.get("custom_url", "")), None
        if name == "youtube_channel_info":
            return self.youtube.get_channel_info(args.get("channel_id_or_handle", "")), None
        if name == "youtube_list_videos":
            return (
                self.youtube.list_videos(
                    max_results=int(args.get("max_results", 10)),
                    channel_id_or_handle=args.get("channel_id_or_handle", ""),
                ),
                None,
            )
        if name == "youtube_list_comments":
            return (
                self.youtube.list_comments(
                    video_id=args["video_id"],
                    max_results=int(args.get("max_results", 15)),
                ),
                None,
            )
        if name == "youtube_post_comment":
            return self.youtube.post_comment(args["video_id"], args["text"]), None
        if name == "youtube_reply_comment":
            return self.youtube.reply_to_comment(args["parent_comment_id"], args["text"]), None
        if name == "youtube_update_video":
            return (
                self.youtube.update_video(
                    video_id=args["video_id"],
                    title=args.get("title"),
                    description=args.get("description"),
                    tags=args.get("tags"),
                    privacy_status=args.get("privacy_status"),
                ),
                None,
            )
        if name == "youtube_upload_video":
            return (
                self.youtube.upload_video(
                    file_path=args["file_path"],
                    title=args["title"],
                    description=args.get("description", ""),
                    tags=args.get("tags"),
                    privacy_status=args.get("privacy_status", "private"),
                ),
                None,
            )
        if name == "youtube_open_studio":
            return self.youtube.open_studio(args.get("section", "studio")), None

        return super()._execute_tool(name, args)

    def run(
        self,
        user_input: str,
        include_screen: bool = False,
        speak_reply: bool = True,
    ) -> str:
        # Temporarily extend global tool list cleanly by calling agent loop with v2 tools
        import jarvis.agent as agent_mod

        orig_tools = agent_mod.JARVIS_TOOLS
        orig_prompt = agent_mod.SYSTEM_PROMPT
        try:
            agent_mod.JARVIS_TOOLS = list(orig_tools) + V2_EXTRA_TOOLS
            agent_mod.SYSTEM_PROMPT = (
                orig_prompt
                + "\n5. AUTO-FIX CODE: Use `auto_fix_code` or `diagnose_error` to fix any Python/JS/build/test error automatically (creates .jarvis.bak backups and installs missing packages)."
                + "\n6. GMAIL: Use `gmail_list_emails`, `gmail_search_emails`, `gmail_read_email`, `gmail_send_email`, `gmail_reply_email`."
                + "\n7. WHATSAPP, INSTAGRAM & APPS: Use `whatsapp_send_message`, `instagram_open`, `instagram_open_profile`, `instagram_prepare_dm`, and `open_social_app` (Telegram, Discord, X, LinkedIn, YouTube, etc.)."
                + "\n8. YOUTUBE CHANNEL: Use `youtube_channel_info`, `youtube_list_videos`, `youtube_list_comments`, `youtube_post_comment`, `youtube_reply_comment`, `youtube_update_video`, `youtube_upload_video`, and `youtube_open_studio`."
            )
            return super().run(user_input, include_screen=include_screen, speak_reply=speak_reply)
        finally:
            agent_mod.JARVIS_TOOLS = orig_tools
            agent_mod.SYSTEM_PROMPT = orig_prompt
