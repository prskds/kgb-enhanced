@echo off
rem Opens the KGB data viewer using the game files in kgb_original.
rem To use a different folder, add it after "view", e.g.  py -3 -m kgb view C:\KGB
cd /d "%~dp0"
py -3 -m kgb view
if errorlevel 1 pause
