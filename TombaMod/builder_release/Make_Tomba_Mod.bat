@echo off
rem Tomba! mod builder for Castlevania: Harmony of Despair.
rem Drop your own Tomba! game (disc image, or Tomba! Special Edition's folder / Tomba.exe) onto this file,
rem or put the disc image in this folder and double-click it. See README.md.
setlocal
set "HOME=%~dp0."
if exist "%~dp0builder\Make_Tomba_Mod.exe" (
    "%~dp0builder\Make_Tomba_Mod.exe" --home "%HOME%" %*
    goto done
)
rem No exe (source-only copy): run the same builder with Python 3 (needs numpy and Pillow)
where py >nul 2>nul
if not errorlevel 1 (
    py -3 "%~dp0builder\tomba_handout.py" --home "%HOME%" %*
    goto done
)
where python >nul 2>nul
if not errorlevel 1 (
    python "%~dp0builder\tomba_handout.py" --home "%HOME%" %*
    goto done
)
echo builder\Make_Tomba_Mod.exe is missing and Python 3 was not found. Download the builder again.
:done
echo.
pause
