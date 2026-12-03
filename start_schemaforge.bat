@echo off
title SchemaForge Agent Launcher
cd /d "%~dp0"
call venv\Scripts\activate.bat
python run_app.py
pause
