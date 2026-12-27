@echo off
echo ============================================
echo   Building JARVIS-v2.exe for Windows
echo ============================================

python -m venv .venv
call .venv\Scripts\activate.bat

python -m pip install --upgrade pip
pip install -r requirements.txt

pyinstaller --noconfirm --clean jarvis_v2.spec

echo.
echo Build complete! Find your executable at: dist\JARVIS-v2.exe
pause
