@echo off
rem Starts the KGB engine using the game files in kgb_original.
cd /d "%~dp0"
py -3 -m kgb play
if errorlevel 1 pause
