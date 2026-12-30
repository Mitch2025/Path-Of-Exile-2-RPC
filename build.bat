@echo off
rem Builds dist\PathOfExile2DiscordRPC.exe.
cd /d "%~dp0"
python -m pip install -r requirements.txt pyinstaller || exit /b 1
python -m PyInstaller --noconfirm --onefile --windowed --name PathOfExile2DiscordRPC ^
  --add-data "%~dp0locations.json;." main.py
