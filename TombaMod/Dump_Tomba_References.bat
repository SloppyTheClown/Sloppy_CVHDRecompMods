@echo off
rem Unpacks Tomba!'s sprites and sounds into references\ for browsing (your own copy; never share the result).
python -I "%~dp0tools\dump_tomba_refs.py" %*
if errorlevel 1 echo Dump failed - see the message above.
echo Output: "%~dp0references"
pause
