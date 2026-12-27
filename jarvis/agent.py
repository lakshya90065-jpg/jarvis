"""Core autonomous JARVIS agent with screen vision, computer control, APIs, voice, and learning."""

from __future__ import annotations

import json
import platform
from typing import Any, Callable, Dict, List, Optional

from jarvis.apis import PublicAPICatalog
from jarvis.config import JarvisConfig
from jarvis.control import ComputerController, ScreenCapture
from jarvis.llm import LLMRouter
from jarvis.memory import MemoryStore
from jarvis.voice import PocketTTSEngine

SYSTEM_PROMPT = """You are JARVIS, an autonomous, capable AI assistant running on the user's computer ({os_name}).
You can:
1. SEE the user's screen using `see_screen` (captures a live screenshot so you can inspect UI, buttons, errors, or coordinates).
2. CONTROL the computer: run shell commands (`run_shell`), move/click/scroll the mouse, type or press hotkeys, open apps/URLs, read/write/list files, and use the clipboard.
3. USE PUBLIC APIS: search thousands of free APIs from `public-apis` (`search_public_apis`) and call any HTTP endpoint (`call_http_api`).
4. LEARN & BE TAUGHT: remember facts/preferences (`learn_fact`), save reusable user-taught workflows (`teach_skill`), and recall past activity (`recall_memory`).

Guidelines:
- Think step-by-step and use tools directly to accomplish the user's goal rather than just explaining how.
- If the user asks about something on their screen or needs GUI interaction, call `see_screen` first so you have exact visual context and coordinates.
- If you need live external data (weather, crypto, news, currency, jokes, IP info, etc.), use `search_public_apis` and `call_http_api`.
- When the user teaches you something ("remember...", "from now on...", "teach skill..."), immediately save it with `learn_fact` or `teach_skill` and confirm.
- Be concise, helpful, and accurate.
"""


def _tool_def(name: str, description: str, properties: Dict[str, Any], required: Optional[List[str]] = None) -> Dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required or [],
            },
        },
    }


JARVIS_TOOLS: List[Dict[str, Any]] = [
    _tool_def(
        "see_screen",
        "Capture a live screenshot of the user's screen and active window title so you can visually inspect it.",
        {
            "monitor_index": {"type": "integer", "description": "Monitor index (1 = primary).", "default": 1},
        },
    ),
    _tool_def(
        "run_shell",
        "Execute a shell command (PowerShell on Windows, bash on Linux/macOS).",
        {
            "command": {"type": "string", "description": "Shell command to execute."},
            "timeout": {"type": "integer", "description": "Timeout in seconds.", "default": 30},
        },
        required=["command"],
    ),
    _tool_def(
        "mouse_move",
        "Move the mouse cursor to (x, y) screen coordinates.",
        {
            "x": {"type": "integer"},
            "y": {"type": "integer"},
        },
        required=["x", "y"],
    ),
    _tool_def(
        "mouse_click",
        "Click the mouse at (x, y) or current position.",
        {
            "x": {"type": "integer"},
            "y": {"type": "integer"},
            "button": {"type": "string", "enum": ["left", "right", "middle"], "default": "left"},
            "clicks": {"type": "integer", "default": 1},
        },
    ),
    _tool_def(
        "mouse_scroll",
        "Scroll mouse wheel (positive = up, negative = down).",
        {
            "clicks": {"type": "integer"},
            "x": {"type": "integer"},
            "y": {"type": "integer"},
        },
        required=["clicks"],
    ),
    _tool_def(
        "keyboard_type",
        "Type text using the keyboard.",
        {"text": {"type": "string"}},
        required=["text"],
    ),
    _tool_def(
        "keyboard_press",
        "Press a single key (e.g. 'enter', 'tab', 'escape', 'win').",
        {"key": {"type": "string"}},
        required=["key"],
    ),
    _tool_def(
        "keyboard_hotkey",
        "Press a combination of keys simultaneously (e.g. ['ctrl', 'c'] or ['alt', 'tab']).",
        {"keys": {"type": "array", "items": {"type": "string"}}},
        required=["keys"],
    ),
    _tool_def(
        "open_url",
        "Open a URL in the default web browser.",
        {"url": {"type": "string"}},
        required=["url"],
    ),
    _tool_def(
        "open_application",
        "Open an application or file by name/path.",
        {"target": {"type": "string"}},
        required=["target"],
    ),
    _tool_def(
        "read_file",
        "Read text contents of a file on disk.",
        {"path": {"type": "string"}},
        required=["path"],
    ),
    _tool_def(
        "write_file",
        "Write or append text to a file on disk.",
        {
            "path": {"type": "string"},
            "content": {"type": "string"},
            "append": {"type": "boolean", "default": False},
        },
        required=["path", "content"],
    ),
    _tool_def(
        "list_dir",
        "List files and subdirectories in a folder.",
        {"path": {"type": "string", "default": "."}},
    ),
    _tool_def(
        "clipboard_get",
        "Read current clipboard text.",
        {},
    ),
    _tool_def(
        "clipboard_set",
        "Copy text to the clipboard.",
        {"text": {"type": "string"}},
        required=["text"],
    ),
    _tool_def(
        "search_public_apis",
        "Search the public-apis GitHub catalog for free APIs by keyword or category.",
        {
            "query": {"type": "string"},
            "category": {"type": "string"},
            "no_auth_only": {"type": "boolean", "default": False},
            "limit": {"type": "integer", "default": 10},
        },
        required=["query"],
    ),
    _tool_def(
        "call_http_api",
        "Make an HTTP request (GET, POST, etc.) to any API URL and return the response.",
        {
            "url": {"type": "string"},
            "method": {"type": "string", "default": "GET"},
            "params": {"type": "object"},
            "headers": {"type": "object"},
            "json_body": {"type": "object"},
        },
        required=["url"],
    ),
    _tool_def(
        "learn_fact",
        "Save a persistent fact, preference, or correction taught by the user or learned from experience.",
        {
            "key": {"type": "string"},
            "value": {"type": "string"},
            "category": {"type": "string", "default": "general"},
        },
        required=["key", "value"],
    ),
    _tool_def(
        "teach_skill",
        "Save a reusable named skill/workflow taught by the user.",
        {
            "name": {"type": "string"},
            "description": {"type": "string"},
            "instructions": {"type": "string"},
        },
        required=["name", "description", "instructions"],
    ),
    _tool_def(
        "recall_memory",
        "Search JARVIS's memory for past activities, facts, and user-taught skills.",
        {"query": {"type": "string"}},
        required=["query"],
    ),
    _tool_def(
        "list_skills",
        "List all user-taught skills currently stored in JARVIS.",
        {},
    ),
    _tool_def(
        "forget_fact",
        "Delete a stored fact by key.",
        {"key": {"type": "string"}},
        required=["key"],
    ),
]


class JarvisAgent:
    """Orchestrates LLM reasoning, tools, screen vision, voice, APIs, and learning."""

    def __init__(
        self,
        config: Optional[JarvisConfig] = None,
        confirm_callback: Optional[Callable[[str], bool]] = None,
        status_callback: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.config = config or JarvisConfig.load()
        self.router = LLMRouter(self.config)
        self.computer = ComputerController(
            safe_mode=self.config.safe_mode,
            confirm_callback=confirm_callback,
        )
        self.memory = MemoryStore()
        self.apis = PublicAPICatalog()
        self.tts = PocketTTSEngine(
            voice_name=self.config.voice_name,
            enabled=self.config.voice_enabled,
            status_callback=status_callback,
        )
        self.status_callback = status_callback
        self.history: List[Dict[str, Any]] = []

    def _emit(self, msg: str) -> None:
        if self.status_callback:
            self.status_callback(msg)

    def _execute_tool(self, name: str, args: Dict[str, Any]) -> tuple[Dict[str, Any], Optional[str]]:
        """Execute a tool and optionally return a base64 JPEG screenshot."""
        self._emit(f"Running tool: {name}")
        screenshot_b64: Optional[str] = None

        try:
            if name == "see_screen":
                frame = ScreenCapture.capture(monitor_index=int(args.get("monitor_index", 1)))
                screenshot_b64 = frame.base64_jpeg
                return (
                    {
                        "ok": True,
                        "width": frame.width,
                        "height": frame.height,
                        "active_window": frame.active_window,
                        "note": "Screenshot attached as image.",
                    },
                    screenshot_b64,
                )
            if name == "run_shell":
                return self.computer.run_shell(args["command"], int(args.get("timeout", 30))), None
            if name == "mouse_move":
                return self.computer.mouse_move(int(args["x"]), int(args["y"])), None
            if name == "mouse_click":
                return (
                    self.computer.mouse_click(
                        x=args.get("x"),
                        y=args.get("y"),
                        button=args.get("button", "left"),
                        clicks=int(args.get("clicks", 1)),
                    ),
                    None,
                )
            if name == "mouse_scroll":
                return (
                    self.computer.mouse_scroll(
                        int(args["clicks"]), x=args.get("x"), y=args.get("y")
                    ),
                    None,
                )
            if name == "keyboard_type":
                return self.computer.keyboard_type(args["text"]), None
            if name == "keyboard_press":
                return self.computer.keyboard_press(args["key"]), None
            if name == "keyboard_hotkey":
                return self.computer.keyboard_hotkey(list(args["keys"])), None
            if name == "open_url":
                return self.computer.open_url(args["url"]), None
            if name == "open_application":
                return self.computer.open_application(args["target"]), None
            if name == "read_file":
                return self.computer.read_file(args["path"]), None
            if name == "write_file":
                return (
                    self.computer.write_file(
                        args["path"], args["content"], bool(args.get("append", False))
                    ),
                    None,
                )
            if name == "list_dir":
                return self.computer.list_dir(args.get("path", ".")), None
            if name == "clipboard_get":
                return self.computer.clipboard_get(), None
            if name == "clipboard_set":
                return self.computer.clipboard_set(args["text"]), None
            if name == "search_public_apis":
                results = self.apis.search(
                    query=args["query"],
                    category=args.get("category"),
                    no_auth_only=bool(args.get("no_auth_only", False)),
                    limit=int(args.get("limit", 10)),
                )
                return {"ok": True, "count": len(results), "apis": results}, None
            if name == "call_http_api":
                return (
                    self.apis.call_api(
                        url=args["url"],
                        method=args.get("method", "GET"),
                        params=args.get("params"),
                        headers=args.get("headers"),
                        json_body=args.get("json_body"),
                    ),
                    None,
                )
            if name == "learn_fact":
                return (
                    self.memory.learn_fact(
                        args["key"], args["value"], args.get("category", "general")
                    ),
                    None,
                )
            if name == "teach_skill":
                return (
                    self.memory.teach_skill(
                        args["name"], args["description"], args["instructions"]
                    ),
                    None,
                )
            if name == "recall_memory":
                return self.memory.recall(args["query"]), None
            if name == "list_skills":
                return {"ok": True, "skills": self.memory.list_skills()}, None
            if name == "forget_fact":
                return self.memory.forget_fact(args["key"]), None

            return {"ok": False, "error": f"Unknown tool: {name}"}, None
        except Exception as exc:
            return {"ok": False, "error": str(exc)}, None

    def run(
        self,
        user_input: str,
        include_screen: bool = False,
        speak_reply: bool = True,
    ) -> str:
        """Process a user request end-to-end with tool loop and activity learning."""
        # Handle quick /teach shortcut directly
        if user_input.strip().lower().startswith("/teach "):
            body = user_input.strip()[7:].strip()
            if ":" in body:
                name, instructions = body.split(":", 1)
                self.memory.teach_skill(name.strip(), f"User-taught skill: {name.strip()}", instructions.strip())
                reply = f"Learned new skill `{name.strip()}`."
            else:
                self.memory.learn_fact(f"user_note_{len(self.memory.list_facts())+1}", body, "user_taught")
                reply = f"Remembered: {body}"
            if speak_reply and self.config.voice_enabled:
                self.tts.speak(reply)
            return reply

        memory_ctx = self.memory.build_context_prompt(user_input)
        sys_msg = SYSTEM_PROMPT.format(os_name=f"{platform.system()} {platform.release()}")
        if memory_ctx:
            sys_msg += f"\n\n--- MEMORY & LEARNED KNOWLEDGE ---\n{memory_ctx}"

        user_content: Any = user_input
        need_vision = include_screen
        if include_screen:
            try:
                frame = ScreenCapture.capture()
                user_content = [
                    {"type": "text", "text": f"{user_input}\n[Active window: {frame.active_window}]"},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/jpeg;base64,{frame.base64_jpeg}"},
                    },
                ]
            except Exception:
                user_content = user_input

        messages: List[Dict[str, Any]] = [{"role": "system", "content": sys_msg}]
        messages.extend(self.history[-10:])
        messages.append({"role": "user", "content": user_content})

        tools_used: List[str] = []
        final_reply = ""
        success = True

        try:
            for _step in range(self.config.max_agent_steps):
                resp = self.router.chat(
                    messages=messages,
                    tools=JARVIS_TOOLS,
                    require_vision=need_vision,
                )
                need_vision = False  # reset unless see_screen is called

                if not resp.tool_calls:
                    final_reply = resp.content or "(Done)"
                    break

                # Append assistant tool_calls message
                messages.append(
                    {
                        "role": "assistant",
                        "content": resp.content or "",
                        "tool_calls": [
                            {
                                "id": tc.id,
                                "type": "function",
                                "function": {
                                    "name": tc.name,
                                    "arguments": json.dumps(tc.arguments),
                                },
                            }
                            for tc in resp.tool_calls
                        ],
                    }
                )

                pending_screenshot: Optional[str] = None
                for tc in resp.tool_calls:
                    tools_used.append(tc.name)
                    result, b64 = self._execute_tool(tc.name, tc.arguments)
                    if b64:
                        pending_screenshot = b64
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "content": json.dumps(result),
                        }
                    )

                if pending_screenshot:
                    need_vision = True
                    messages.append(
                        {
                            "role": "user",
                            "content": [
                                {"type": "text", "text": "Here is the requested screenshot:"},
                                {
                                    "type": "image_url",
                                    "image_url": {
                                        "url": f"data:image/jpeg;base64,{pending_screenshot}"
                                    },
                                },
                            ],
                        }
                    )
            else:
                final_reply = "Reached maximum reasoning steps for this task."
        except Exception as exc:
            success = False
            final_reply = f"Error: {exc}"

        # Persist conversation history (text-only) & log activity for future learning
        self.history.append({"role": "user", "content": user_input})
        self.history.append({"role": "assistant", "content": final_reply})
        self.memory.log_activity(
            goal=user_input,
            tools_used=tools_used,
            outcome=final_reply,
            success=success,
        )

        if speak_reply and self.config.voice_enabled and final_reply:
            self.tts.speak(final_reply)

        return final_reply
