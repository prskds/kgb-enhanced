@echo off
rem Opens the KGB data viewer, using the copy of KGB or Conspiracy found in this folder.
rem To use a different folder, add it after "view", e.g.  py -3 -m kgb view C:\KGB
cd /d "%~dp0"
py -3 -m kgb view
if errorlevel 1 pause
