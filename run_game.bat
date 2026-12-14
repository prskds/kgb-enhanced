@echo off
rem Starts the game, using the copy of KGB or Conspiracy found in this folder (any subfolder name).
cd /d "%~dp0"
py -3 -m kgb play
if errorlevel 1 pause
