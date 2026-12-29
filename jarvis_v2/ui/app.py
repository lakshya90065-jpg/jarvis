"""Modern dark-mode Desktop HUD for JARVIS v2 (Auto Code Fixer + Gmail/WhatsApp/Instagram)."""

from __future__ import annotations

import threading
import tkinter as tk
from tkinter import filedialog, messagebox

from jarvis.voice.tts import PREMADE_VOICES, VoiceListener
from jarvis_v2.agent import JarvisV2Agent
from jarvis_v2.config import JarvisV2Config


def launch_gui_v2() -> None:
    try:
        import customtkinter as ctk

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        use_ctk = True
    except ImportError:
        ctk = None  # type: ignore
        use_ctk = False

    config = JarvisV2Config.load()
    root = ctk.CTk() if use_ctk else tk.Tk()
    if not use_ctk:
        root.configure(bg="#0f172a")

    root.title("J.A.R.V.I.S. v2 — Auto Code Fixer & App Controller")
    root.geometry("1120x780")

    def confirm_action(prompt: str) -> bool:
        return messagebox.askyesno("JARVIS v2 Safety Confirmation", prompt)

    status_var = tk.StringVar(value="Ready — v2")

    def on_status(msg: str) -> None:
        root.after(0, lambda: status_var.set(msg))

    agent = JarvisV2Agent(
        config=config,
        confirm_callback=confirm_action,
        status_callback=on_status,
    )

    # Top bar
    top = ctk.CTkFrame(root) if use_ctk else tk.Frame(root, bg="#1e293b")
    top.pack(fill="x", padx=10, pady=(10, 4))

    lbl_title = (
        ctk.CTkLabel(top, text="J.A.R.V.I.S. v2", font=("Segoe UI", 20, "bold"))
        if use_ctk
        else tk.Label(top, text="J.A.R.V.I.S. v2", fg="#38bdf8", bg="#1e293b", font=("Segoe UI", 18, "bold"))
    )
    lbl_title.pack(side="left", padx=10, pady=6)

    provider_var = tk.StringVar(value=config.active_provider)

    def _set_provider(val: str) -> None:
        config.active_provider = val
        config.save()
        status_var.set(f"Active LLM: {val}")

    prov_menu = (
        ctk.CTkOptionMenu(top, values=["groq", "gemini", "openai", "grok"], variable=provider_var, command=_set_provider)
        if use_ctk
        else tk.OptionMenu(top, provider_var, "groq", "gemini", "openai", "grok", command=_set_provider)
    )
    prov_menu.pack(side="right", padx=10, pady=6)

    voice_var = tk.BooleanVar(value=config.voice_enabled)

    def _toggle_voice() -> None:
        config.voice_enabled = voice_var.get()
        agent.tts.enabled = config.voice_enabled
        config.save()

    voice_chk = (
        ctk.CTkCheckBox(top, text="Pocket-TTS", variable=voice_var, command=_toggle_voice)
        if use_ctk
        else tk.Checkbutton(top, text="Pocket-TTS", variable=voice_var, command=_toggle_voice, bg="#1e293b", fg="white")
    )
    voice_chk.pack(side="right", padx=8)

    # Tabs
    if use_ctk:
        tabs = ctk.CTkTabview(root)
        tabs.pack(fill="both", expand=True, padx=10, pady=6)
        tab_chat = tabs.add("Chat & Control")
        tab_code = tabs.add("Auto Code Fixer")
        tab_gmail = tabs.add("Gmail")
        tab_social = tabs.add("WhatsApp & Instagram")
        tab_youtube = tabs.add("YouTube")
        tab_phone = tabs.add("Phone Link")
        tab_teach = tabs.add("Teach")
        tab_settings = tabs.add("API Keys & Accounts")
    else:
        from tkinter import ttk

        tabs = ttk.Notebook(root)
        tabs.pack(fill="both", expand=True, padx=10, pady=6)
        tab_chat = tk.Frame(tabs, bg="#0f172a")
        tab_code = tk.Frame(tabs, bg="#0f172a")
        tab_gmail = tk.Frame(tabs, bg="#0f172a")
        tab_social = tk.Frame(tabs, bg="#0f172a")
        tab_youtube = tk.Frame(tabs, bg="#0f172a")
        tab_phone = tk.Frame(tabs, bg="#0f172a")
        tab_teach = tk.Frame(tabs, bg="#0f172a")
        tab_settings = tk.Frame(tabs, bg="#0f172a")
        tabs.add(tab_chat, text="Chat & Control")
        tabs.add(tab_code, text="Auto Code Fixer")
        tabs.add(tab_gmail, text="Gmail")
        tabs.add(tab_social, text="WhatsApp & Instagram")
        tabs.add(tab_youtube, text="YouTube")
        tabs.add(tab_phone, text="Phone Link")
        tabs.add(tab_teach, text="Teach")
        tabs.add(tab_settings, text="API Keys & Accounts")

    # === TAB 1: Chat & Control ===
    chat_box = ctk.CTkTextbox(tab_chat, wrap="word", font=("Consolas", 13)) if use_ctk else tk.Text(tab_chat, wrap="word", bg="#020617", fg="#e2e8f0")
    chat_box.pack(fill="both", expand=True, padx=8, pady=8)

    def append_chat(sender: str, text: str) -> None:
        chat_box.insert("end", f"\n[{sender}]\n{text}\n")
        chat_box.see("end")

    append_chat(
        "JARVIS v2",
        "Online! I can automatically fix code errors, control Gmail (read/search/send/reply), "
        "WhatsApp, Instagram, Telegram, Discord, see your screen, control your PC, call public APIs, and learn from you.",
    )

    in_row = ctk.CTkFrame(tab_chat) if use_ctk else tk.Frame(tab_chat, bg="#0f172a")
    in_row.pack(fill="x", padx=8, pady=(0, 8))
    scr_var = tk.BooleanVar(value=False)
    scr_chk = ctk.CTkCheckBox(in_row, text="See Screen", variable=scr_var) if use_ctk else tk.Checkbutton(in_row, text="See Screen", variable=scr_var)
    user_entry = ctk.CTkEntry(in_row, placeholder_text="Ask JARVIS v2 to fix code, read Gmail, message on WhatsApp/Instagram...") if use_ctk else tk.Entry(in_row)
    scr_chk.pack(side="left", padx=4)
    user_entry.pack(side="left", fill="x", expand=True, padx=4)

    def send_msg(_e=None) -> None:
        text = user_entry.get().strip()
        if not text:
            return
        user_entry.delete(0, "end")
        append_chat("YOU", text)
        inc_scr = scr_var.get()
        status_var.set("Working...")

        def worker() -> None:
            reply = agent.run(text, include_screen=inc_scr, speak_reply=config.voice_enabled)
            root.after(0, lambda: append_chat("JARVIS v2", reply))
            root.after(0, lambda: status_var.set("Ready — v2"))

        threading.Thread(target=worker, daemon=True).start()

    def listen_mic() -> None:
        status_var.set("Listening...")

        def worker() -> None:
            try:
                listener = VoiceListener(
                    groq_key=config.get_key("groq"),
                    openai_key=config.get_key("openai"),
                )
                spoken = listener.listen_once()
                if spoken:
                    root.after(0, lambda: user_entry.insert(0, spoken))
                    root.after(0, send_msg)
                else:
                    root.after(0, lambda: status_var.set("Heard nothing"))
            except Exception as exc:
                root.after(0, lambda: append_chat("SYSTEM", f"Mic error: {exc}"))
                root.after(0, lambda: status_var.set("Ready — v2"))

        threading.Thread(target=worker, daemon=True).start()

    (ctk.CTkButton(in_row, text="Mic", width=60, command=listen_mic) if use_ctk else tk.Button(in_row, text="Mic", command=listen_mic)).pack(side="right", padx=3)
    (ctk.CTkButton(in_row, text="Send", width=80, command=send_msg) if use_ctk else tk.Button(in_row, text="Send", command=send_msg)).pack(side="right", padx=3)
    user_entry.bind("<Return>", send_msg)

    # === TAB 2: Auto Code Fixer ===
    cmd_row = ctk.CTkFrame(tab_code) if use_ctk else tk.Frame(tab_code, bg="#0f172a")
    cmd_row.pack(fill="x", padx=10, pady=8)
    fix_cmd_entry = ctk.CTkEntry(cmd_row, placeholder_text="Command to run & auto-fix (e.g. python script.py, pytest, npm run build)") if use_ctk else tk.Entry(cmd_row)
    fix_cmd_entry.pack(side="left", fill="x", expand=True, padx=4)
    fix_file_entry = ctk.CTkEntry(tab_code, placeholder_text="Optional: main source file path (auto-detected from traceback if blank)") if use_ctk else tk.Entry(tab_code)
    fix_file_entry.pack(fill="x", padx=14, pady=2)

    def browse_file() -> None:
        path = filedialog.askopenfilename()
        if path:
            fix_file_entry.delete(0, "end")
            fix_file_entry.insert(0, path)
            if not fix_cmd_entry.get().strip() and path.endswith(".py"):
                fix_cmd_entry.insert(0, f'python "{path}"')

    (ctk.CTkButton(cmd_row, text="Browse", width=80, command=browse_file) if use_ctk else tk.Button(cmd_row, text="Browse", command=browse_file)).pack(side="left", padx=4)

    fix_log = ctk.CTkTextbox(tab_code, font=("Consolas", 12)) if use_ctk else tk.Text(tab_code)

    def _log_fix(text: str) -> None:
        root.after(0, lambda: (fix_log.insert("end", text + "\n"), fix_log.see("end")))

    def run_autofix() -> None:
        cmd = fix_cmd_entry.get().strip()
        fpath = fix_file_entry.get().strip() or None
        if not cmd:
            messagebox.showwarning("JARVIS v2", "Enter a command or browse a file first.")
            return
        fix_log.delete("1.0", "end")
        agent.fixer.log_callback = _log_fix

        def worker() -> None:
            res = agent.fixer.run_and_fix(cmd, file_path=fpath, max_attempts=config.auto_fix_max_attempts)
            if res.get("ok"):
                _log_fix(f"\nDONE! Passed on attempt {res['attempts']}.")
            else:
                _log_fix(f"\nSTOPPED: {res.get('error', 'Failed')}")

        threading.Thread(target=worker, daemon=True).start()

    (ctk.CTkButton(cmd_row, text="Run & Auto-Fix", command=run_autofix) if use_ctk else tk.Button(cmd_row, text="Run & Auto-Fix", command=run_autofix)).pack(side="left", padx=4)
    fix_log.pack(fill="both", expand=True, padx=10, pady=8)

    # === TAB 3: Gmail ===
    gm_btns = ctk.CTkFrame(tab_gmail) if use_ctk else tk.Frame(tab_gmail, bg="#0f172a")
    gm_btns.pack(fill="x", padx=10, pady=6)
    gm_out = ctk.CTkTextbox(tab_gmail, font=("Consolas", 12)) if use_ctk else tk.Text(tab_gmail)

    def gm_load(unread: bool = False) -> None:
        gm_out.delete("1.0", "end")
        def w() -> None:
            res = agent.gmail.list_emails(limit=15, unread_only=unread)
            if not res.get("ok"):
                root.after(0, lambda: gm_out.insert("end", f"Error: {res.get('error')}\n"))
                return
            lines = [f"[ID {e['id']}] {e['date']}\n  From: {e['from']}\n  Subj: {e['subject']}\n" for e in res["emails"]]
            root.after(0, lambda: gm_out.insert("end", "\n".join(lines) or "No emails found."))
        threading.Thread(target=w, daemon=True).start()

    (ctk.CTkButton(gm_btns, text="Load Inbox", command=lambda: gm_load(False)) if use_ctk else tk.Button(gm_btns, text="Load Inbox", command=lambda: gm_load(False))).pack(side="left", padx=4)
    (ctk.CTkButton(gm_btns, text="Unread Only", command=lambda: gm_load(True)) if use_ctk else tk.Button(gm_btns, text="Unread Only", command=lambda: gm_load(True))).pack(side="left", padx=4)
    gm_out.pack(fill="both", expand=True, padx=10, pady=4)

    gm_send_frame = ctk.CTkFrame(tab_gmail) if use_ctk else tk.Frame(tab_gmail, bg="#0f172a")
    gm_send_frame.pack(fill="x", padx=10, pady=8)
    gm_to = ctk.CTkEntry(gm_send_frame, placeholder_text="To email address") if use_ctk else tk.Entry(gm_send_frame)
    gm_subj = ctk.CTkEntry(gm_send_frame, placeholder_text="Subject") if use_ctk else tk.Entry(gm_send_frame)
    gm_body = ctk.CTkEntry(gm_send_frame, placeholder_text="Message body") if use_ctk else tk.Entry(gm_send_frame)
    gm_to.pack(side="left", fill="x", expand=True, padx=3)
    gm_subj.pack(side="left", fill="x", expand=True, padx=3)
    gm_body.pack(side="left", fill="x", expand=True, padx=3)

    def gm_send() -> None:
        res = agent.gmail.send_email(gm_to.get(), gm_subj.get(), gm_body.get())
        messagebox.showinfo("Gmail", "Email sent!" if res.get("ok") else f"Failed: {res.get('error')}")

    (ctk.CTkButton(gm_send_frame, text="Send Gmail", command=gm_send) if use_ctk else tk.Button(gm_send_frame, text="Send Gmail", command=gm_send)).pack(side="left", padx=4)

    # === TAB 4: WhatsApp & Instagram ===
    wa_lbl = ctk.CTkLabel(tab_social, text="WhatsApp Message", font=("Segoe UI", 14, "bold")) if use_ctk else tk.Label(tab_social, text="WhatsApp", bg="#0f172a", fg="white")
    wa_lbl.pack(anchor="w", padx=14, pady=(12, 2))
    wa_phone = ctk.CTkEntry(tab_social, placeholder_text="Phone number (e.g. +919876543210)") if use_ctk else tk.Entry(tab_social)
    wa_msg = ctk.CTkEntry(tab_social, placeholder_text="WhatsApp message text") if use_ctk else tk.Entry(tab_social)
    wa_phone.pack(fill="x", padx=14, pady=3)
    wa_msg.pack(fill="x", padx=14, pady=3)

    def wa_send(auto: bool) -> None:
        res = agent.social.whatsapp_send_message(wa_phone.get(), wa_msg.get(), auto_send=auto)
        status_var.set(res.get("note") or res.get("error") or "WhatsApp opened")

    wa_btns = ctk.CTkFrame(tab_social) if use_ctk else tk.Frame(tab_social, bg="#0f172a")
    wa_btns.pack(anchor="w", padx=14, pady=4)
    (ctk.CTkButton(wa_btns, text="Open Pre-filled", command=lambda: wa_send(False)) if use_ctk else tk.Button(wa_btns, text="Open Pre-filled", command=lambda: wa_send(False))).pack(side="left", padx=4)
    (ctk.CTkButton(wa_btns, text="Auto-Send", command=lambda: wa_send(True)) if use_ctk else tk.Button(wa_btns, text="Auto-Send", command=lambda: wa_send(True))).pack(side="left", padx=4)

    ig_lbl = ctk.CTkLabel(tab_social, text="Instagram", font=("Segoe UI", 14, "bold")) if use_ctk else tk.Label(tab_social, text="Instagram", bg="#0f172a", fg="white")
    ig_lbl.pack(anchor="w", padx=14, pady=(16, 2))
    ig_user = ctk.CTkEntry(tab_social, placeholder_text="Instagram @username") if use_ctk else tk.Entry(tab_social)
    ig_msg = ctk.CTkEntry(tab_social, placeholder_text="DM message (copied to clipboard + opens Direct Inbox)") if use_ctk else tk.Entry(tab_social)
    ig_user.pack(fill="x", padx=14, pady=3)
    ig_msg.pack(fill="x", padx=14, pady=3)

    ig_btns = ctk.CTkFrame(tab_social) if use_ctk else tk.Frame(tab_social, bg="#0f172a")
    ig_btns.pack(anchor="w", padx=14, pady=4)
    (ctk.CTkButton(ig_btns, text="Open Profile", command=lambda: agent.social.instagram_open_profile(ig_user.get())) if use_ctk else tk.Button(ig_btns, text="Open Profile", command=lambda: agent.social.instagram_open_profile(ig_user.get()))).pack(side="left", padx=4)
    (ctk.CTkButton(ig_btns, text="Prepare DM", command=lambda: status_var.set(agent.social.instagram_prepare_dm(ig_user.get(), ig_msg.get()).get("note", "Opened"))) if use_ctk else tk.Button(ig_btns, text="Prepare DM", command=lambda: agent.social.instagram_prepare_dm(ig_user.get(), ig_msg.get()))).pack(side="left", padx=4)
    (ctk.CTkButton(ig_btns, text="Open DMs", command=lambda: agent.social.instagram_open("direct")) if use_ctk else tk.Button(ig_btns, text="Open DMs", command=lambda: agent.social.instagram_open("direct"))).pack(side="left", padx=4)

    # Quick launch other apps
    other_lbl = ctk.CTkLabel(tab_social, text="Quick Open Other Apps", font=("Segoe UI", 14, "bold")) if use_ctk else tk.Label(tab_social, text="Other Apps", bg="#0f172a", fg="white")
    other_lbl.pack(anchor="w", padx=14, pady=(16, 2))
    other_row = ctk.CTkFrame(tab_social) if use_ctk else tk.Frame(tab_social, bg="#0f172a")
    other_row.pack(anchor="w", padx=14, pady=4)
    for app in ("telegram", "discord", "x", "linkedin", "youtube", "github"):
        btn = ctk.CTkButton(other_row, text=app.title(), width=90, command=lambda a=app: agent.social.open_social_app(a)) if use_ctk else tk.Button(other_row, text=app.title(), command=lambda a=app: agent.social.open_social_app(a))
        btn.pack(side="left", padx=4)

    # === TAB 4b: YouTube ===
    yt_bar = ctk.CTkFrame(tab_youtube) if use_ctk else tk.Frame(tab_youtube, bg="#0f172a")
    yt_bar.pack(fill="x", padx=10, pady=6)
    yt_out = ctk.CTkTextbox(tab_youtube, font=("Consolas", 12)) if use_ctk else tk.Text(tab_youtube)

    def yt_stats() -> None:
        yt_out.delete("1.0", "end")
        def w() -> None:
            res = agent.youtube.get_channel_info()
            if not res.get("ok"):
                root.after(0, lambda: yt_out.insert("end", f"Error: {res.get('error')}\n"))
                return
            txt = (
                f"Channel: {res['title']} ({res.get('handle', '')})\n"
                f"ID: {res['channel_id']}\n"
                f"Subscribers: {res['subscribers']}\n"
                f"Total Views: {res['views']}\n"
                f"Videos: {res['videos']}\n\n"
                f"{res.get('description', '')}"
            )
            root.after(0, lambda: yt_out.insert("end", txt))
        threading.Thread(target=w, daemon=True).start()

    def yt_videos() -> None:
        yt_out.delete("1.0", "end")
        def w() -> None:
            res = agent.youtube.list_videos(max_results=10)
            if not res.get("ok"):
                root.after(0, lambda: yt_out.insert("end", f"Error: {res.get('error')}\n"))
                return
            lines = [
                f"[{v['video_id']}] {v['title']}\n  Views: {v.get('views', '?')} | Likes: {v.get('likes', '?')} | Comments: {v.get('comments', '?')} | {v.get('privacy', '')}\n  {v['url']}\n"
                for v in res["videos"]
            ]
            root.after(0, lambda: yt_out.insert("end", "\n".join(lines) or "No videos found."))
        threading.Thread(target=w, daemon=True).start()

    (ctk.CTkButton(yt_bar, text="Channel Stats", command=yt_stats) if use_ctk else tk.Button(yt_bar, text="Channel Stats", command=yt_stats)).pack(side="left", padx=4)
    (ctk.CTkButton(yt_bar, text="Recent Videos", command=yt_videos) if use_ctk else tk.Button(yt_bar, text="Recent Videos", command=yt_videos)).pack(side="left", padx=4)
    (ctk.CTkButton(yt_bar, text="Open Studio", command=lambda: agent.youtube.open_studio("studio")) if use_ctk else tk.Button(yt_bar, text="Open Studio", command=lambda: agent.youtube.open_studio("studio"))).pack(side="left", padx=4)
    (ctk.CTkButton(yt_bar, text="Analytics", command=lambda: agent.youtube.open_studio("analytics")) if use_ctk else tk.Button(yt_bar, text="Analytics", command=lambda: agent.youtube.open_studio("analytics"))).pack(side="left", padx=4)
    (ctk.CTkButton(yt_bar, text="Upload Page", command=lambda: agent.youtube.open_studio("upload")) if use_ctk else tk.Button(yt_bar, text="Upload Page", command=lambda: agent.youtube.open_studio("upload"))).pack(side="left", padx=4)
    yt_out.pack(fill="both", expand=True, padx=10, pady=4)

    yt_act = ctk.CTkFrame(tab_youtube) if use_ctk else tk.Frame(tab_youtube, bg="#0f172a")
    yt_act.pack(fill="x", padx=10, pady=6)
    yt_vid_in = ctk.CTkEntry(yt_act, placeholder_text="Video ID") if use_ctk else tk.Entry(yt_act)
    yt_text_in = ctk.CTkEntry(yt_act, placeholder_text="New title or comment text") if use_ctk else tk.Entry(yt_act)
    yt_vid_in.pack(side="left", fill="x", expand=True, padx=3)
    yt_text_in.pack(side="left", fill="x", expand=True, padx=3)

    def yt_comment() -> None:
        res = agent.youtube.post_comment(yt_vid_in.get(), yt_text_in.get())
        messagebox.showinfo("YouTube", "Comment posted!" if res.get("ok") else f"Failed: {res.get('error')}")

    def yt_retitle() -> None:
        res = agent.youtube.update_video(yt_vid_in.get(), title=yt_text_in.get())
        messagebox.showinfo("YouTube", "Video title updated!" if res.get("ok") else f"Failed: {res.get('error')}")

    (ctk.CTkButton(yt_act, text="Post Comment", command=yt_comment) if use_ctk else tk.Button(yt_act, text="Post Comment", command=yt_comment)).pack(side="left", padx=3)
    (ctk.CTkButton(yt_act, text="Update Title", command=yt_retitle) if use_ctk else tk.Button(yt_act, text="Update Title", command=yt_retitle)).pack(side="left", padx=3)

    # === TAB 4c: Phone Link (PC <-> Android Bridge) ===
    from jarvis_v2.bridge import PcBridgeServer, generate_bridge_token, get_local_ip

    ph_log = ctk.CTkTextbox(tab_phone, font=("Consolas", 12)) if use_ctk else tk.Text(tab_phone)

    def _log_bridge(msg: str) -> None:
        root.after(0, lambda: (ph_log.insert("end", msg + "\n"), ph_log.see("end")))

    bridge = PcBridgeServer(
        agent=agent,
        port=config.bridge_port,
        token=config.bridge_token,
        log_callback=_log_bridge,
    )

    ph_info = tk.StringVar(
        value=f"Phone URL: http://{get_local_ip()}:{config.bridge_port}   |   Pairing Token: {config.bridge_token}"
    )
    (ctk.CTkLabel(tab_phone, textvariable=ph_info, font=("Consolas", 13, "bold")) if use_ctk else tk.Label(tab_phone, textvariable=ph_info, bg="#0f172a", fg="#38bdf8")).pack(anchor="w", padx=14, pady=(12, 4))
    (ctk.CTkLabel(tab_phone, text="Enter this URL and Token in JARVIS-v2.apk → 'PC Link' tab (same Wi-Fi network).") if use_ctk else tk.Label(tab_phone, text="Enter this URL and Token in JARVIS-v2.apk -> PC Link tab.", bg="#0f172a", fg="#94a3b8")).pack(anchor="w", padx=14, pady=(0, 8))

    ph_btns = ctk.CTkFrame(tab_phone) if use_ctk else tk.Frame(tab_phone, bg="#0f172a")
    ph_btns.pack(anchor="w", padx=14, pady=4)

    def start_bridge() -> None:
        res = bridge.start()
        if res.get("ok"):
            config.bridge_enabled = True
            config.save()
            status_var.set(f"Phone Bridge ON: {res['url']}")
        else:
            messagebox.showerror("Phone Bridge", f"Failed to start: {res.get('error')}")

    def stop_bridge() -> None:
        bridge.stop()
        config.bridge_enabled = False
        config.save()
        status_var.set("Phone Bridge OFF")

    def regen_token() -> None:
        new_tok = generate_bridge_token()
        config.bridge_token = new_tok
        bridge.token = new_tok
        config.save()
        ph_info.set(f"Phone URL: http://{get_local_ip()}:{bridge.port}   |   Pairing Token: {new_tok}")
        _log_bridge(f"Generated new pairing token: {new_tok}")

    (ctk.CTkButton(ph_btns, text="Start Bridge", command=start_bridge) if use_ctk else tk.Button(ph_btns, text="Start Bridge", command=start_bridge)).pack(side="left", padx=4)
    (ctk.CTkButton(ph_btns, text="Stop Bridge", command=stop_bridge) if use_ctk else tk.Button(ph_btns, text="Stop Bridge", command=stop_bridge)).pack(side="left", padx=4)
    (ctk.CTkButton(ph_btns, text="New Token", command=regen_token) if use_ctk else tk.Button(ph_btns, text="New Token", command=regen_token)).pack(side="left", padx=4)
    ph_log.pack(fill="both", expand=True, padx=14, pady=8)

    if config.bridge_enabled:
        start_bridge()

    # === TAB 5: Teach ===
    sk_name = ctk.CTkEntry(tab_teach, placeholder_text="Skill name") if use_ctk else tk.Entry(tab_teach)
    sk_inst = ctk.CTkTextbox(tab_teach, height=110) if use_ctk else tk.Text(tab_teach, height=5)
    sk_list = ctk.CTkTextbox(tab_teach) if use_ctk else tk.Text(tab_teach)

    def refresh_sk() -> None:
        sk_list.delete("1.0", "end")
        for s in agent.memory.list_skills():
            sk_list.insert("end", f"• {s['name']}: {s['instructions']}\n")

    def save_sk() -> None:
        n, i = sk_name.get().strip(), sk_inst.get("1.0", "end").strip()
        if n and i:
            agent.memory.teach_skill(n, n, i)
            sk_name.delete(0, "end")
            sk_inst.delete("1.0", "end")
            refresh_sk()

    sk_name.pack(fill="x", padx=12, pady=(10, 4))
    sk_inst.pack(fill="x", padx=12, pady=4)
    (ctk.CTkButton(tab_teach, text="Teach Skill", command=save_sk) if use_ctk else tk.Button(tab_teach, text="Teach Skill", command=save_sk)).pack(pady=6)
    sk_list.pack(fill="both", expand=True, padx=12, pady=8)
    refresh_sk()

    # === TAB 6: API Keys & Accounts (scrollable inputs + pinned Save/Test buttons) ===
    s_btns = ctk.CTkFrame(tab_settings) if use_ctk else tk.Frame(tab_settings, bg="#0f172a")
    s_btns.pack(side="bottom", fill="x", padx=10, pady=8)

    if use_ctk:
        settings_scroll = ctk.CTkScrollableFrame(tab_settings)
        settings_scroll.pack(side="top", fill="both", expand=True, padx=4, pady=(4, 0))
    else:
        _canvas = tk.Canvas(tab_settings, bg="#0f172a", highlightthickness=0)
        _vsb = tk.Scrollbar(tab_settings, orient="vertical", command=_canvas.yview)
        settings_scroll = tk.Frame(_canvas, bg="#0f172a")
        settings_scroll.bind(
            "<Configure>",
            lambda _e: _canvas.configure(scrollregion=_canvas.bbox("all")),
        )
        _win = _canvas.create_window((0, 0), window=settings_scroll, anchor="nw")
        _canvas.bind(
            "<Configure>",
            lambda e: _canvas.itemconfigure(_win, width=e.width),
        )
        _canvas.configure(yscrollcommand=_vsb.set)
        _vsb.pack(side="right", fill="y")
        _canvas.pack(side="left", fill="both", expand=True)
        _canvas.bind_all(
            "<MouseWheel>",
            lambda e: _canvas.yview_scroll(int(-1 * (e.delta / 120)), "units"),
        )

    key_entries = {}
    for prov, label in [
        ("groq", "Groq API Key (gsk_... — console.groq.com)"),
        ("gemini", "Gemini API Key (AIza... — aistudio.google.com)"),
        ("openai", "OpenAI API Key (sk-... — platform.openai.com)"),
        ("grok", "Grok / xAI API Key (xai-... — console.x.ai)"),
    ]:
        (ctk.CTkLabel(settings_scroll, text=label) if use_ctk else tk.Label(settings_scroll, text=label, bg="#0f172a", fg="white")).pack(anchor="w", padx=14, pady=(6, 0))
        ent = ctk.CTkEntry(settings_scroll, show="*") if use_ctk else tk.Entry(settings_scroll, show="*")
        ent.insert(0, config.api_keys.get(prov, ""))
        ent.pack(fill="x", padx=14, pady=2)
        key_entries[prov] = ent

    (ctk.CTkLabel(settings_scroll, text="Gmail Address (for IMAP/SMTP control)") if use_ctk else tk.Label(settings_scroll, text="Gmail Address", bg="#0f172a", fg="white")).pack(anchor="w", padx=14, pady=(8, 0))
    gm_addr_ent = ctk.CTkEntry(settings_scroll) if use_ctk else tk.Entry(settings_scroll)
    gm_addr_ent.insert(0, config.gmail_address)
    gm_addr_ent.pack(fill="x", padx=14, pady=2)

    (ctk.CTkLabel(settings_scroll, text="Gmail 16-char App Password (Google Account -> Security -> App passwords)") if use_ctk else tk.Label(settings_scroll, text="Gmail App Password", bg="#0f172a", fg="white")).pack(anchor="w", padx=14, pady=(6, 0))
    gm_pw_ent = ctk.CTkEntry(settings_scroll, show="*") if use_ctk else tk.Entry(settings_scroll, show="*")
    gm_pw_ent.insert(0, config.gmail_app_password)
    gm_pw_ent.pack(fill="x", padx=14, pady=2)

    (ctk.CTkLabel(settings_scroll, text="YouTube Channel ID (UC...) or @handle") if use_ctk else tk.Label(settings_scroll, text="YouTube Channel ID/@handle", bg="#0f172a", fg="white")).pack(anchor="w", padx=14, pady=(6, 0))
    yt_ch_ent = ctk.CTkEntry(settings_scroll) if use_ctk else tk.Entry(settings_scroll)
    yt_ch_ent.insert(0, config.youtube_channel_id)
    yt_ch_ent.pack(fill="x", padx=14, pady=2)

    (ctk.CTkLabel(settings_scroll, text="YouTube Data API v3 Key (read stats/videos/comments)") if use_ctk else tk.Label(settings_scroll, text="YouTube API Key", bg="#0f172a", fg="white")).pack(anchor="w", padx=14, pady=(6, 0))
    yt_key_ent = ctk.CTkEntry(settings_scroll, show="*") if use_ctk else tk.Entry(settings_scroll, show="*")
    yt_key_ent.insert(0, config.youtube_api_key)
    yt_key_ent.pack(fill="x", padx=14, pady=2)

    (ctk.CTkLabel(settings_scroll, text="YouTube OAuth Access Token (optional: upload, edit titles, post comments)") if use_ctk else tk.Label(settings_scroll, text="YouTube OAuth Token", bg="#0f172a", fg="white")).pack(anchor="w", padx=14, pady=(6, 0))
    yt_tok_ent = ctk.CTkEntry(settings_scroll, show="*") if use_ctk else tk.Entry(settings_scroll, show="*")
    yt_tok_ent.insert(0, config.youtube_access_token)
    yt_tok_ent.pack(fill="x", padx=14, pady=2)

    (ctk.CTkLabel(settings_scroll, text=f"Pocket-TTS Voice ({', '.join(PREMADE_VOICES[:4])}... or .wav path)") if use_ctk else tk.Label(settings_scroll, text="Voice", bg="#0f172a", fg="white")).pack(anchor="w", padx=14, pady=(6, 0))
    voice_ent = ctk.CTkEntry(settings_scroll) if use_ctk else tk.Entry(settings_scroll)
    voice_ent.insert(0, config.voice_name)
    voice_ent.pack(fill="x", padx=14, pady=(2, 12))

    def _apply() -> None:
        for p, ent in key_entries.items():
            config.api_keys[p] = ent.get().strip()
        config.gmail_address = gm_addr_ent.get().strip()
        config.gmail_app_password = gm_pw_ent.get().strip()
        config.youtube_channel_id = yt_ch_ent.get().strip()
        config.youtube_api_key = yt_key_ent.get().strip()
        config.youtube_access_token = yt_tok_ent.get().strip()
        config.voice_name = voice_ent.get().strip() or "alba"
        agent.gmail.update_credentials(config.gmail_address, config.gmail_app_password)
        agent.youtube.update_credentials(config.youtube_api_key, config.youtube_channel_id, config.youtube_access_token)
        agent.tts.set_voice(config.voice_name)
        config.save()

    def save_all() -> None:
        try:
            _apply()
            status_var.set("v2 settings saved!")
            messagebox.showinfo("JARVIS v2", "Saved API keys, Gmail, YouTube, and voice settings.")
        except Exception as exc:
            status_var.set(f"Save failed: {exc}")
            messagebox.showerror("JARVIS v2", f"Failed to save settings:\n{exc}")

    def test_all() -> None:
        try:
            _apply()
        except Exception as exc:
            messagebox.showerror("JARVIS v2", f"Failed to save before test:\n{exc}")
            return
        status_var.set("Testing API keys...")

        def w() -> None:
            try:
                lines = []
                for p in ("groq", "gemini", "openai", "grok"):
                    if not config.get_key(p):
                        lines.append(f"{p.upper()}: (not set)")
                        continue
                    ok, msg = agent.router.test_provider(p)
                    lines.append(f"{p.upper()}: {'OK' if ok else 'FAIL'} — {msg}")
                summary = "\n".join(lines)
                root.after(0, lambda: status_var.set("API key test finished"))
                root.after(0, lambda: messagebox.showinfo("API Key Test", summary))
            except Exception as exc:
                root.after(0, lambda: status_var.set(f"Test error: {exc}"))
                root.after(0, lambda: messagebox.showerror("API Key Test Error", str(exc)))

        threading.Thread(target=w, daemon=True).start()

    (ctk.CTkButton(s_btns, text="Save Settings", command=save_all) if use_ctk else tk.Button(s_btns, text="Save Settings", command=save_all)).pack(side="left", padx=8, pady=4)
    (ctk.CTkButton(s_btns, text="Test API Keys", command=test_all) if use_ctk else tk.Button(s_btns, text="Test API Keys", command=test_all)).pack(side="left", padx=8, pady=4)

    (ctk.CTkLabel(root, textvariable=status_var, anchor="w") if use_ctk else tk.Label(root, textvariable=status_var, anchor="w", bg="#1e293b", fg="#94a3b8")).pack(fill="x", padx=12, pady=(0, 6))
    root.mainloop()
