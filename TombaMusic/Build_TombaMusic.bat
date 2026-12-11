@echo off
rem Build the Tomba! OST music pack from your own OST rips (TombaMod\references\audio\ost), then add
rem it to the HoD Tools Mod Loader and install it into the game (close the game first). The pack is
rem written to _Releases\TombaOST_v<version>\tomba_ost.hodmusic (RELEASE_VERSION in tools\make_tomba_music.py).
rem Private: it is Tomba!'s music, never share it.
set "PACK="
for /f "usebackq delims=" %%m in (`python -I -B -c "import sys; sys.path.insert(0, r'%~dp0tools'); import make_tomba_music as M; print(M.DEFAULT_OUT)"`) do set "PACK=%%m"
if not defined PACK goto end
python -I -B -X utf8 "%~dp0tools\make_tomba_music.py"
if errorlevel 1 goto end
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\install_hodmusic.ps1" -Pack "%PACK%"
:end
pause