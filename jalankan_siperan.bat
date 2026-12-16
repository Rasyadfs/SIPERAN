@echo off
title SIPERAN - Sistem Pemetaan Pengangguran
cd /d "%~dp0"
echo Menjalankan Aplikasi SIPERAN di http://localhost:8501 ...
".venv\Scripts\python.exe" -m streamlit run app.py
pause
