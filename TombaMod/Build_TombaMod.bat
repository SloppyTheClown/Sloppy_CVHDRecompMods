@echo off
rem Build the Tomba character mod from your own Tomba! and HoD files, check it, then install it in the
rem HoD Tools Mod Loader (replaces the copy added before). The mod is written to
rem _Releases\Tomba_v<version>\tomba.hodmod (version: RELEASE_VERSION in tools\make_tomba_mod.py).
set "MOD="
for /f "usebackq delims=" %%m in (`python -I -B -c "import sys; sys.path.insert(0, r'%~dp0tools'); import make_tomba_mod as M; print(M.DEFAULT_OUT)"`) do set "MOD=%%m"
if not defined MOD goto end
python -I -B "%~dp0tools\make_tomba_mod.py"
if errorlevel 1 goto end
python -I -B "%~dp0tools\check_tomba_mod.py"
if errorlevel 1 goto end
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\install_hodmod.ps1" -Mod "%MOD%"
:end
pause
