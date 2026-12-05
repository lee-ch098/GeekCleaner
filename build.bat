@echo off
setlocal
cd /d "%~dp0"

echo [1/6] Generate icon...
py -3 make_icon.py
if errorlevel 1 goto :fail

echo [2/6] Build ZH-CN exe...
py -3 -m PyInstaller --noconfirm --clean --onefile --windowed --uac-admin ^
  --name GeekCleaner-zh-CN --icon GeekCleaner.ico ^
  --distpath dist --workpath build --specpath . main.py
if errorlevel 1 goto :fail

echo [3/6] Generate EN-US source tree...
py -3 localize.py
if errorlevel 1 goto :fail

echo [4/6] Build EN-US exe...
pushd _build_en
py -3 -m PyInstaller --noconfirm --clean --onefile --windowed --uac-admin ^
  --name GeekCleaner-en-US --icon GeekCleaner.ico ^
  --distpath ..\dist --workpath ..\build_en --specpath . main.py
if errorlevel 1 goto :fail_en
popd

echo [5/6] Syntax check...
py -3 -m py_compile core.py disk.py space.py theme.py icons.py i18n.py localize.py ui.py main.py verify.py ui_smoke.py ui_shot.py i18n_probe.py icon_sheet.py make_icon.py
if errorlevel 1 goto :fail

echo [6/6] Copy ZH-CN exe to Desktop...
if not exist "%USERPROFILE%\Desktop" mkdir "%USERPROFILE%\Desktop"
copy /Y "dist\GeekCleaner-zh-CN.exe" "%USERPROFILE%\Desktop\GeekCleaner.exe" >nul
if errorlevel 1 echo WARN: Desktop copy failed (file in use). Release artifacts are still in dist\.
echo.
echo Done. Release artifacts:
dir /b dist\GeekCleaner-*.exe
exit /b 0

:fail_en
popd
:fail
echo BUILD FAILED
exit /b 1
