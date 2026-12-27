# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all

datas = [("data/public_apis_README.md", "data")]
binaries = []
hiddenimports = [
    "customtkinter",
    "pocket_tts",
    "sounddevice",
    "soundfile",
    "speech_recognition",
    "numpy",
    "scipy",
    "scipy.io.wavfile",
    "mss",
    "PIL",
    "pyautogui",
    "pyperclip",
    "httpx",
    "imaplib",
    "smtplib",
    "email",
]

for pkg in ("customtkinter", "pocket_tts", "sounddevice"):
    try:
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hiddenimports += h
    except Exception:
        pass

a = Analysis(
    ["main_v2.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="JARVIS-v2",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
)
