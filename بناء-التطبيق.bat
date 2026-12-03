@echo off
chcp 65001 >nul
setlocal
title زبير — بناء تطبيق الجوال
cd /d "%~dp0"

echo.
echo   ============================================
echo     زبير — بناء APK للجوال
echo   ============================================
echo.

REM ---- JDK: نستعمل الذي يجيء مع Android Studio ----
if exist "C:\Program Files\Android\Android Studio\jbr" (
  set "JAVA_HOME=C:\Program Files\Android\Android Studio\jbr"
  echo   [1/3]  JDK من Android Studio
) else (
  echo   [1/3]  JDK: %JAVA_HOME%
)

if not exist "android\local.properties" (
  echo   [X]  local.properties مفقود  -  ضَع فيه مسار SDK:
  echo        sdk.dir=C:/Users/%USERNAME%/AppData/Local/Android/Sdk
  echo.
  pause
  exit /b 1
)

REM ---- الايقونات تُولَّد من الصورة المصدر (zubair/tools/assets) بكودٍ بلا مكتبة صور ----
echo   [2/3]  توليد الايقونات
if exist ".venv" (
  call .venv\Scripts\python.exe -m zubair.cli icons >nul
) else (
  echo        ^(تُخطّى: البيئة غير منصَّبة^)
)

echo   [3/3]  البناء... ^(اول مرّة تُنزَّل ادوات، قد يطول^)
echo.
cd android
call gradlew.bat assembleDebug
if errorlevel 1 (
  echo.
  echo   [X]  البناء فشل — انسخ ما فوق وارسله.
  echo.
  cd ..
  pause
  exit /b 1
)
cd ..

echo.
echo   ============================================
echo     تمّ. الملف:
echo     android\app\build\outputs\apk\debug\app-debug.apk
echo.
echo     للتنصيب على الجوال ^(وصّله بكبل وفعّل تصحيح USB^):
echo       %%LOCALAPPDATA%%\Android\Sdk\platform-tools\adb install -r ^
echo         android\app\build\outputs\apk\debug\app-debug.apk
echo   ============================================
echo.
pause
