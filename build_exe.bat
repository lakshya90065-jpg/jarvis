@echo off
echo ============================================
echo   Building JARVIS.exe for Windows
echo ============================================

python -m venv .venv
call .venv\Scripts\activate.bat

python -m pip install --upgrade pip
pip install -r requirements.txt

pyinstaller --noconfirm --clean jarvis.spec

echo.
echo Build complete! Find your executable at: dist\JARVIS.exe
pause
