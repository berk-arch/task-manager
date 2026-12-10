@echo off
rem Start Questline without a console window (double-click this file).
rem
rem Reminders only come while Questline is running. To start it when you log in to Windows:
rem   1. Press Win+R, type  shell:startup  and press Enter (a folder opens).
rem   2. Right-click this file > Show more options > Create shortcut, and move the shortcut
rem      into that folder.  (Only if your company's IT rules allow programs in Startup.)
rem
rem If double-clicking this file does nothing, set PYTHONW below to the full path of your
rem pythonw.exe. With Anaconda it is usually next to python.exe, for example:
rem   set "PYTHONW=C:\ProgramData\Anaconda3\pythonw.exe"
rem In cmd,  where python  shows where python.exe is; pythonw.exe is in the same folder.

set "PYTHONW=pythonw"

start "" "%PYTHONW%" "%~dp0quest_tracker.py"
