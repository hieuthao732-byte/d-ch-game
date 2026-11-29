@echo off
chcp 65001 >nul
cd /d "%~dp0"
py -m pip install -r requirements.txt
if errorlevel 1 (
  echo Cai thu vien that bai. Kiem tra Python va mang.
  pause
  exit /b 1
)
py -m pip install -r requirements-ocr.txt
if errorlevel 1 echo Khong cai duoc OCR cua Windows, app se dung Tesseract.
py app.py
if errorlevel 1 pause
