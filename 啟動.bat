@echo off
cd /d "%~dp0"
python enhanced_map.py
if errorlevel 1 pause
