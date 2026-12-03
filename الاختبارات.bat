@echo off
chcp 65001 >nul
title زبير — الاختبارات
cd /d "%~dp0"

if not exist ".venv" (
  echo   [X]  البيئة غير منصَّبة  -  شغّل تشغيل-زبير.bat اولاً
  echo.
  pause
  exit /b 1
)

echo.
echo   كلّ الاختبارات — بضع دقائق بحسب حمل الجهاز
echo.
call .venv\Scripts\python.exe -m pytest tests -q
if errorlevel 1 (
  echo.
  echo   [X]  الاختبارات فشلت — لا يُتابَع الى الامتحان قبل اصلاحها
  echo.
  pause
  exit /b 1
)

echo.
echo   ———— الامتحان المجمَّد: الحارس ————
echo.
call .venv\Scripts\python.exe -m zubair.cli exam
echo.
echo   ———— الجبهة: ما لا يستطيعه بعد ————
echo.
call .venv\Scripts\python.exe -m zubair.cli frontier
echo.
pause
