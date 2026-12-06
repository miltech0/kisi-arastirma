@echo off
title Kisi Ara
chcp 65001 >nul
cd /d "%~dp0"

set "PY="
if exist ".venv\Scripts\pythonw.exe" set "PY=.venv\Scripts\pythonw.exe"
if exist ".v\Scripts\pythonw.exe" set "PY=.v\Scripts\pythonw.exe"
if not defined PY set "PY=pythonw"

if not exist "%PY%" (
  echo Python bulunamadi. Once kurulum yapin:
  echo   python -m venv .venv
  echo   .venv\Scripts\pip install -r requirements.txt
  pause
  exit /b 1
)

start "" "%PY%" kisiara.py
