@echo off
@REM SPDX-License-Identifier: GPL-3.0-or-later
setlocal
rem Annotate your .txt files with spaCy and build data\index
rem (run once, and again whenever the corpus changes)
cd /d "%~dp0"
where uv >nul 2>nul || (echo uv is not installed. See https://docs.astral.sh/uv/ & pause & exit /b 1)
if not exist ".venv" uv venv --python 3.12
echo Installing spaCy and the English model (first time only, can take a few minutes)...
uv pip install -q -r requirements-build.txt || goto :fail
uv pip install -q "en_core_web_sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl" || goto :fail
echo.

set "CORPUS_IN="
set "FOLDER_ATTR="
set "CORPUS_META="
set "CORPUS_NAME="

set /p "CORPUS_IN=Folder containing your .txt files (you can drag it here): "
if not defined CORPUS_IN goto :noinput
set "CORPUS_IN=%CORPUS_IN:"=%"

set /p "FOLDER_ATTR=Attribute names for the sub-folder levels, comma-separated, e.g. author,work [folder]: "
if not defined FOLDER_ATTR set "FOLDER_ATTR=folder"

set /p "CORPUS_META=Metadata CSV (press Enter if none): "
if not defined CORPUS_META goto :nometa
set "CORPUS_META=%CORPUS_META:"=%"
:nometa

set /p "CORPUS_NAME=Corpus name (a new name creates a new corpus, an existing one replaces it) [My corpus]: "
if not defined CORPUS_NAME set "CORPUS_NAME=My corpus"
set "CORPUS_NAME=%CORPUS_NAME:"=%"

echo.
echo Building the index...
if defined CORPUS_META goto :withmeta
".venv\Scripts\python.exe" build_corpus.py --input "%CORPUS_IN%" --data "data" --folder-attr "%FOLDER_ATTR%" --name "%CORPUS_NAME%" --n-process 4 || goto :fail
goto :done
:withmeta
".venv\Scripts\python.exe" build_corpus.py --input "%CORPUS_IN%" --data "data" --folder-attr "%FOLDER_ATTR%" --name "%CORPUS_NAME%" --metadata "%CORPUS_META%" --n-process 4 || goto :fail

:done
echo.
echo Done. Start the app with run_windows.bat and pick the corpus in the top bar.
pause
exit /b 0

:noinput
echo No folder given.
:fail
echo.
echo Something went wrong: see the messages above.
pause
exit /b 1
