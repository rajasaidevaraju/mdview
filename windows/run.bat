@echo off
rem Run MdView from the project folder, one above this script's
"%~dp0..\venv\Scripts\python.exe" "%~dp0..\src\main.py" %*
