@echo off
@REM SPDX-License-Identifier: GPL-3.0-or-later
rem Start the corpus app on this PC, then open http://localhost:8765
cd /d "%~dp0"
where uv >nul 2>nul || (echo uv is not installed. See https://docs.astral.sh/uv/ & pause & exit /b 1)
if not exist "data\corpora" if not exist "data\index\meta.json" (echo No corpus yet. Run build_index_windows.bat first. & pause & exit /b 1)
if not exist ".venv" uv venv --python 3.12
uv pip install -q -r requirements.txt
set "CORPUS_DATA=%~dp0data"
start "" cmd /c "timeout /t 4 >nul & start http://localhost:8765"
".venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8765
pause
