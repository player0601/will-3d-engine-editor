@echo off
cd /d "%~dp0"
set "PY="
where py >nul 2>nul && py -3.13 -c "" >nul 2>nul && set "PY=py -3.13"
if not defined PY (
  python -c "" >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo Python was not found. Install Python 3.13 and tick "Add python.exe to PATH".
  echo See readme.txt.
  pause
  exit /b 1
)
%PY% -m pip install numpy Pillow PyOpenGL pyopengltk pygame
if errorlevel 1 (
  echo.
  echo Something went wrong. See readme.txt, "If something goes wrong".
) else (
  echo.
  echo Done. Now start run_editor.bat
)
pause
