@echo off
REM Build standalone Windows .exe for the medical sheet app

setlocal

REM Use the local virtualenv Python if it exists, otherwise fallback to "python"
set VENV_PYTHON=%~dp0.venv\Scripts\python.exe
if exist "%VENV_PYTHON%" (
    set PYTHON="%VENV_PYTHON%"
) else (
    set PYTHON=python
)

%PYTHON% -m pip install --upgrade pip
%PYTHON% -m pip install -r requirements.txt
%PYTHON% -m pip install pyinstaller

REM Create dist\psyrec-medical-form\psyrec-medical-form.exe
%PYTHON% -m PyInstaller ^
  --name psyrec-medical-form ^
  --onefile ^
  --windowed ^
  --add-data "DejaVuSans.ttf;." ^
  --add-data "DejaVuSans-Bold.ttf;." ^
  app.py

echo.
echo Build finished. You can find the EXE in the dist folder.
echo   dist\psyrec-medical-form.exe
echo.
pause

