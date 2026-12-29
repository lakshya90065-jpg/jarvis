"""Modern dark-mode Desktop HUD for JARVIS."""

from __future__ import annotations

import threading
import tkinter as tk
from tkinter import messagebox
from typing import Optional

from jarvis.agent import JarvisAgent
from jarvis.config import JarvisConfig
from jarvis.voice.tts import PREMADE_VOICES, VoiceListener


def launch_gui() -> None:
    try:
        import customtkinter as ctk

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        use_ctk = True
    except ImportError:
        ctk = None  # type: ignore
        use_ctk = False

    config = JarvisConfig.load()

    if use_ctk:
        root = ctk.CTk()
    else:
        root = tk.Tk()
        root.configure(bg="#111827")

    root.title("J.A.R.V.I.S. — AI Computer Assistant")
    root.geometry("1040x720")

    def confirm_action(prompt: str) -> bool:
        return messagebox.askyesno("JARVIS Safety Confirmation", prompt)

    status_var = tk.StringVar(value="Ready")

    def on_status(msg: str) -> None:
        root.after(0, lambda: status_var.set(msg))

    agent = JarvisAgent(
        config=config,
        confirm_callback=confirm_action,
        status_callback=on_status,
    )

    # Top bar
    top = ctk.CTkFrame(root) if use_ctk else tk.Frame(root, bg="#1f2937")
    top.pack(fill="x", padx=10, pady=(10, 4))

    title_lbl = (
        ctk.CTkLabel(top, text="J.A.R.V.I.S.", font=("Segoe UI", 20, "bold"))
        if use_ctk
        else tk.Label(top, text="J.A.R.V.I.S.", fg="#38bdf8", bg="#1f2937", font=("Segoe UI", 18, "bold"))
    )
    title_lbl.pack(side="left", padx=10, pady=6)

    provider_var = tk.StringVar(value=config.active_provider)
    if use_ctk:
        prov_menu = ctk.CTkOptionMenu(
            top,
            values=["openai", "grok", "gemini", "groq"],
            variable=provider_var,
            command=lambda val: _set_provider(val),
        )
    else:
        prov_menu = tk.OptionMenu(top, provider_var, "openai", "grok", "gemini", "groq", command=lambda val: _set_provider(val))
    prov_menu.pack(side="right", padx=10, pady=6)

    def _set_provider(val: str) -> None:
        config.active_provider = val
        config.save()
        status_var.set(f"Active LLM: {val}")

    voice_var = tk.BooleanVar(value=config.voice_enabled)
    def _toggle_voice() -> None:
        config.voice_enabled = voice_var.get()
        agent.tts.enabled = config.voice_enabled
        config.save()

    if use_ctk:
        voice_chk = ctk.CTkCheckBox(top, text="Pocket-TTS Voice", variable=voice_var, command=_toggle_voice)
    else:
        voice_chk = tk.Checkbutton(top, text="Pocket-TTS Voice", variable=voice_var, command=_toggle_voice, bg="#1f2937", fg="white", selectcolor="#111827")
    voice_chk.pack(side="right", padx=10)

    # Notebook / Tabs
    if use_ctk:
        tabs = ctk.CTkTabview(root)
        tabs.pack(fill="both", expand=True, padx=10, pady=6)
        tab_chat = tabs.add("Chat & Control")
        tab_teach = tabs.add("Teach JARVIS")
        tab_memory = tabs.add("Activity Log")
        tab_apis = tabs.add("Public APIs")
        tab_settings = tabs.add("API Keys & Voice")
    else:
        from tkinter import ttk

        tabs = ttk.Notebook(root)
        tabs.pack(fill="both", expand=True, padx=10, pady=6)
        tab_chat = tk.Frame(tabs, bg="#111827")
        tab_teach = tk.Frame(tabs, bg="#111827")
        tab_memory = tk.Frame(tabs, bg="#111827")
        tab_apis = tk.Frame(tabs, bg="#111827")
        tab_settings = tk.Frame(tabs, bg="#111827")
        tabs.add(tab_chat, text="Chat & Control")
        tabs.add(tab_teach, text="Teach JARVIS")
        tabs.add(tab_memory, text="Activity Log")
        tabs.add(tab_apis, text="Public APIs")
        tabs.add(tab_settings, text="API Keys & Voice")

    # === TAB 1: Chat & Control ===
    chat_box = (
        ctk.CTkTextbox(tab_chat, wrap="word", font=("Consolas", 13))
        if use_ctk
        else tk.Text(tab_chat, wrap="word", bg="#0f172a", fg="#e2e8f0", font=("Consolas", 11))
    )
    chat_box.pack(fill="both", expand=True, padx=8, pady=8)

    def append_chat(sender: str, text: str) -> None:
        chat_box.insert("end", f"\n[{sender}]\n{text}\n")
        chat_box.see("end")

    append_chat(
        "JARVIS",
        "Online and ready. I can see your screen, control your computer, query public APIs, "
        "speak via Kyutai Pocket-TTS, and learn from your teachings. Configure your API keys in 'API Keys & Voice'.",
    )

    input_row = ctk.CTkFrame(tab_chat) if use_ctk else tk.Frame(tab_chat, bg="#111827")
    input_row.pack(fill="x", padx=8, pady=(0, 8))

    screen_var = tk.BooleanVar(value=False)
    if use_ctk:
        scr_chk = ctk.CTkCheckBox(input_row, text="See Screen", variable=screen_var)
        user_entry = ctk.CTkEntry(input_row, placeholder_text="Ask JARVIS to do anything, or type /teach name: instructions...")
    else:
        scr_chk = tk.Checkbutton(input_row, text="See Screen", variable=screen_var, bg="#111827", fg="white", selectcolor="#1f2937")
        user_entry = tk.Entry(input_row, bg="#1e293b", fg="white", insertbackground="white")

    scr_chk.pack(side="left", padx=(4, 8))
    user_entry.pack(side="left", fill="x", expand=True, padx=4)

    def send_message(_event=None) -> None:
        text = user_entry.get().strip()
        if not text:
            return
        user_entry.delete(0, "end")
        append_chat("YOU", text)
        include_scr = screen_var.get()
        status_var.set("Thinking...")

        def worker() -> None:
            reply = agent.run(text, include_screen=include_scr, speak_reply=config.voice_enabled)
            root.after(0, lambda: append_chat("JARVIS", reply))
            root.after(0, lambda: status_var.set("Ready"))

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
                    root.after(0, send_message)
                else:
                    root.after(0, lambda: status_var.set("Heard nothing"))
            except Exception as exc:
                root.after(0, lambda: append_chat("SYSTEM", f"Mic error: {exc}"))
                root.after(0, lambda: status_var.set("Ready"))

        threading.Thread(target=worker, daemon=True).start()

    if use_ctk:
        mic_btn = ctk.CTkButton(input_row, text="Mic", width=60, command=listen_mic)
        send_btn = ctk.CTkButton(input_row, text="Send", width=80, command=send_message)
    else:
        mic_btn = tk.Button(input_row, text="Mic", command=listen_mic, bg="#334155", fg="white")
        send_btn = tk.Button(input_row, text="Send", command=send_message, bg="#0284c7", fg="white")
    mic_btn.pack(side="right", padx=4)
    send_btn.pack(side="right", padx=4)
    user_entry.bind("<Return>", send_message)

    # === TAB 2: Teach JARVIS ===
    skill_name = ctk.CTkEntry(tab_teach, placeholder_text="Skill name (e.g. morning_briefing)") if use_ctk else tk.Entry(tab_teach)
    skill_desc = ctk.CTkEntry(tab_teach, placeholder_text="Short description") if use_ctk else tk.Entry(tab_teach)
    skill_inst = ctk.CTkTextbox(tab_teach, height=120) if use_ctk else tk.Text(tab_teach, height=6)
    skills_view = ctk.CTkTextbox(tab_teach) if use_ctk else tk.Text(tab_teach)

    def refresh_skills_view() -> None:
        skills_view.delete("1.0", "end")
        for s in agent.memory.list_skills():
            skills_view.insert("end", f"• {s['name']} (used {s['times_used']}x): {s['description']}\n  {s['instructions']}\n\n")
        for f in agent.memory.list_facts():
            skills_view.insert("end", f"[Fact] {f['key']} = {f['value']} ({f['category']})\n")

    def save_taught_skill() -> None:
        n = skill_name.get().strip()
        d = skill_desc.get().strip() or n
        inst = skill_inst.get("1.0", "end").strip()
        if n and inst:
            agent.memory.teach_skill(n, d, inst)
            skill_name.delete(0, "end")
            skill_desc.delete(0, "end")
            skill_inst.delete("1.0", "end")
            refresh_skills_view()
            status_var.set(f"Taught skill: {n}")

    skill_name.pack(fill="x", padx=10, pady=(10, 4))
    skill_desc.pack(fill="x", padx=10, pady=4)
    skill_inst.pack(fill="x", padx=10, pady=4)
    btn_teach = ctk.CTkButton(tab_teach, text="Teach Skill to JARVIS", command=save_taught_skill) if use_ctk else tk.Button(tab_teach, text="Teach Skill to JARVIS", command=save_taught_skill)
    btn_teach.pack(pady=6)
    skills_view.pack(fill="both", expand=True, padx=10, pady=8)
    refresh_skills_view()

    # === TAB 3: Activity Log ===
    act_view = ctk.CTkTextbox(tab_memory) if use_ctk else tk.Text(tab_memory)
    def refresh_activities() -> None:
        act_view.delete("1.0", "end")
        for a in agent.memory.list_activities(limit=40):
            tag = "OK" if a["success"] else "FAIL"
            act_view.insert("end", f"[{tag}] {a['created_at']}\nGoal: {a['goal']}\nTools: {', '.join(a['tools_used'])}\nOutcome: {a['outcome'][:300]}\n{'-'*60}\n")

    btn_ref_act = ctk.CTkButton(tab_memory, text="Refresh Activity Log", command=refresh_activities) if use_ctk else tk.Button(tab_memory, text="Refresh Activity Log", command=refresh_activities)
    btn_ref_act.pack(pady=6)
    act_view.pack(fill="both", expand=True, padx=10, pady=8)
    refresh_activities()

    # === TAB 4: Public APIs ===
    api_row = ctk.CTkFrame(tab_apis) if use_ctk else tk.Frame(tab_apis)
    api_row.pack(fill="x", padx=10, pady=8)
    api_query = ctk.CTkEntry(api_row, placeholder_text="Search public-apis (e.g. weather, crypto, news, finance)...") if use_ctk else tk.Entry(api_row)
    api_query.pack(side="left", fill="x", expand=True, padx=4)
    api_out = ctk.CTkTextbox(tab_apis) if use_ctk else tk.Text(tab_apis)

    def search_apis() -> None:
        q = api_query.get().strip()
        api_out.delete("1.0", "end")
        for item in agent.apis.search(q, limit=25):
            api_out.insert("end", f"[{item['category']}] {item['name']} (Auth: {item['auth']})\n  {item['description']}\n  {item['url']}\n\n")

    def refresh_apis_repo() -> None:
        status_var.set("Refreshing public-apis from GitHub...")
        def w() -> None:
            res = agent.apis.refresh_from_github()
            root.after(0, lambda: status_var.set(f"Loaded {res['count']} public APIs"))
        threading.Thread(target=w, daemon=True).start()

    btn_api_search = ctk.CTkButton(api_row, text="Search", command=search_apis) if use_ctk else tk.Button(api_row, text="Search", command=search_apis)
    btn_api_ref = ctk.CTkButton(api_row, text="Sync GitHub", command=refresh_apis_repo) if use_ctk else tk.Button(api_row, text="Sync GitHub", command=refresh_apis_repo)
    btn_api_search.pack(side="left", padx=4)
    btn_api_ref.pack(side="left", padx=4)
    api_out.pack(fill="both", expand=True, padx=10, pady=8)

    # === TAB 5: Settings (scrollable inputs + pinned Save/Test buttons) ===
    btn_row = ctk.CTkFrame(tab_settings) if use_ctk else tk.Frame(tab_settings, bg="#111827")
    btn_row.pack(side="bottom", fill="x", padx=10, pady=8)

    if use_ctk:
        settings_scroll = ctk.CTkScrollableFrame(tab_settings)
        settings_scroll.pack(side="top", fill="both", expand=True, padx=4, pady=(4, 0))
    else:
        _canvas = tk.Canvas(tab_settings, bg="#111827", highlightthickness=0)
        _vsb = tk.Scrollbar(tab_settings, orient="vertical", command=_canvas.yview)
        settings_scroll = tk.Frame(_canvas, bg="#111827")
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
    provider_labels = [
        ("openai", "OpenAI API Key  (starts with sk-... — platform.openai.com)"),
        ("grok", "Grok / xAI API Key  (starts with xai-... — console.x.ai, NOT Groq!)"),
        ("gemini", "Gemini API Key  (starts with AIza... — aistudio.google.com)"),
        ("groq", "Groq API Key  (starts with gsk_... — console.groq.com, NOT Grok!)"),
    ]
    for prov, label in provider_labels:
        lbl = ctk.CTkLabel(settings_scroll, text=label) if use_ctk else tk.Label(settings_scroll, text=label, bg="#111827", fg="white")
        lbl.pack(anchor="w", padx=14, pady=(8, 0))
        ent = ctk.CTkEntry(settings_scroll, show="*") if use_ctk else tk.Entry(settings_scroll, show="*")
        ent.insert(0, config.api_keys.get(prov, ""))
        ent.pack(fill="x", padx=14, pady=2)
        key_entries[prov] = ent

    lbl_v = ctk.CTkLabel(settings_scroll, text="Pocket-TTS Voice (premade name or local .wav path)") if use_ctk else tk.Label(settings_scroll, text="Pocket-TTS Voice", bg="#111827", fg="white")
    lbl_v.pack(anchor="w", padx=14, pady=(10, 0))
    voice_entry = ctk.CTkEntry(settings_scroll) if use_ctk else tk.Entry(settings_scroll)
    voice_entry.insert(0, config.voice_name)
    voice_entry.pack(fill="x", padx=14, pady=2)

    lbl_hint = ctk.CTkLabel(settings_scroll, text=f"Premade voices: {', '.join(PREMADE_VOICES)}") if use_ctk else tk.Label(settings_scroll, text=f"Premade: {', '.join(PREMADE_VOICES)}", bg="#111827", fg="#94a3b8")
    lbl_hint.pack(anchor="w", padx=14, pady=(2, 12))

    def _apply_entries() -> None:
        for p, ent in key_entries.items():
            config.api_keys[p] = ent.get().strip()
        config.voice_name = voice_entry.get().strip() or "alba"
        agent.tts.set_voice(config.voice_name)
        config.save()

    def save_settings() -> None:
        try:
            _apply_entries()
            status_var.set("Settings saved!")
            messagebox.showinfo("JARVIS", "API keys and voice settings saved.")
        except Exception as exc:
            status_var.set(f"Save failed: {exc}")
            messagebox.showerror("JARVIS", f"Failed to save settings:\n{exc}")

    def test_keys() -> None:
        try:
            _apply_entries()
        except Exception as exc:
            messagebox.showerror("JARVIS", f"Failed to save before test:\n{exc}")
            return
        status_var.set("Testing API keys...")

        def worker() -> None:
            try:
                lines = []
                for p in ("openai", "grok", "gemini", "groq"):
                    if not config.get_key(p):
                        lines.append(f"{p.upper()}: (not set)")
                        continue
                    ok, msg = agent.router.test_provider(p)
                    lines.append(f"{p.upper()}: {'OK' if ok else 'FAIL'} — {msg}")
                summary = "\n".join(lines)
                root.after(0, lambda: status_var.set("API key test finished"))
                root.after(0, lambda: messagebox.showinfo("API Key Test Results", summary))
            except Exception as exc:
                root.after(0, lambda: status_var.set(f"Test error: {exc}"))
                root.after(0, lambda: messagebox.showerror("API Key Test Error", str(exc)))

        threading.Thread(target=worker, daemon=True).start()

    btn_save = ctk.CTkButton(btn_row, text="Save Settings", command=save_settings) if use_ctk else tk.Button(btn_row, text="Save Settings", command=save_settings)
    btn_test = ctk.CTkButton(btn_row, text="Test API Keys", command=test_keys) if use_ctk else tk.Button(btn_row, text="Test API Keys", command=test_keys)
    btn_save.pack(side="left", padx=8, pady=4)
    btn_test.pack(side="left", padx=8, pady=4)

    # Status bar
    status_bar = ctk.CTkLabel(root, textvariable=status_var, anchor="w") if use_ctk else tk.Label(root, textvariable=status_var, anchor="w", bg="#1f2937", fg="#94a3b8")
    status_bar.pack(fill="x", padx=12, pady=(0, 6))

    root.mainloop()
