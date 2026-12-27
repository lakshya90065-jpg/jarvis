# J.A.R.V.I.S. — Autonomous AI Computer Assistant

JARVIS is a cross-platform AI assistant that can **see your screen**, **control your computer** (mouse, keyboard, shell, files, apps, clipboard), **speak** using [kyutai-labs/pocket-tts](https://github.com/kyutai-labs/pocket-tts), **discover & call free APIs** from [public-apis/public-apis](https://github.com/public-apis/public-apis), and **learn from past activity & user teaching**.

## Supported LLM Providers
- **OpenAI** (`gpt-4o`, vision + tool calling)
- **Grok / xAI** (`grok-3`, `grok-2-vision-1212`)
- **Gemini / Google** (`gemini-2.5-flash`)
- **Groq** (`llama-3.3-70b-versatile`, `llama-4-scout-17b-16e-instruct`)

Automatic fallback switches to another configured provider if one fails.

## Quick Start (Python)
```bash
pip install -r requirements.txt
python main.py          # Desktop HUD GUI
python main.py --cli    # Terminal mode
```

## Building `JARVIS.exe` on Windows
Double-click `build_exe.bat` (or run in PowerShell/CMD):
```bat
build_exe.bat
```
This installs dependencies (including `pocket-tts` from GitHub) and outputs `dist\JARVIS.exe`.
Alternatively, push this repo to GitHub and run the **Build JARVIS Windows EXE** workflow in GitHub Actions to download `JARVIS.exe` as an artifact.
