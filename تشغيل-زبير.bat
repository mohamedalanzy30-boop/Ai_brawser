@echo off
chcp 65001 >nul
setlocal
title زبير — اختبار محلي

echo.
echo   ============================================
echo     زبير — تشغيل محلي للاختبار (ليس منصّة تشغيل)
echo   ============================================
echo.

cd /d "%~dp0"

REM ---- ١) بايثون ----
where py >nul 2>nul
if errorlevel 1 (
  where python >nul 2>nul
  if errorlevel 1 (
    echo   [X]  Python NOT FOUND  -  بايثون غير منصّب
    echo.
    echo        نزّله من:  https://python.org   ^(3.12 فما فوق^)
    echo        وضَع علامة على "Add python.exe to PATH" اثناء التنصيب.
    echo.
    pause
    exit /b 1
  )
  set PY=python
) else (
  set PY=py -3
)
echo   [1/3]  Python
%PY% --version

REM ---- ٢) البيئة المعزولة ----
if not exist ".venv" (
  echo   [2/3]  اول مرّة — تُنشَأ بيئة معزولة...
  %PY% -m venv .venv
  if errorlevel 1 (
    echo   [X]  venv failed  -  تعذّر انشاء البيئة
    pause
    exit /b 1
  )
) else (
  echo   [2/3]  البيئة موجودة
)

REM ---- ٣) الحزم ----
echo   [3/3]  تنزيل الحزم... ^(اول مرّة فقط، نحو دقيقة^)
call .venv\Scripts\python.exe -m pip install -e . --quiet --disable-pip-version-check
if errorlevel 1 (
  echo.
  echo   [X]  install failed  -  فشل التنصيب. انسخ ما فوق وارسله.
  echo.
  pause
  exit /b 1
)

echo.
echo   ============================================
echo     جاهز. افتح:  http://127.0.0.1:8017
echo     للايقاف: Ctrl+C
echo   ============================================
echo.

call .venv\Scripts\python.exe -m zubair.cli
pause
