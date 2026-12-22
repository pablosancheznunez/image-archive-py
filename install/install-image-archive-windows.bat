@echo off
rem image-archive studio: installer for Windows. Double-click it; run it again to update.
rem It uses the official Python from python.org (signed, so Windows 11's Smart App
rem Control lets it run), installing it with winget if there is none, then puts
rem image-archive and its web interface in their own folder and "image-archive studio" on the desktop.
setlocal EnableExtensions
title image-archive studio
echo.
echo  Installing image-archive studio. The first time takes a few minutes.
echo.
set "HOME_DIR=%LOCALAPPDATA%\image-archive-studio"
set "VENV=%HOME_DIR%\venv"
set "PYEXE="
call :findpy
if not defined PYEXE (
  echo  Installing Python from python.org...
  winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements
  call :findpy
)
if not defined PYEXE goto nopython
if exist "%VENV%\Scripts\python.exe" (
  "%VENV%\Scripts\python.exe" -c "import sys" >nul 2>nul || rmdir /s /q "%VENV%"
)
if not exist "%VENV%\Scripts\python.exe" "%PYEXE%" -m venv "%VENV%"
if errorlevel 1 goto failed
rem First with the versions image-archive was tested with; if they do not suit this Python, with the latest ones.
set "TESTED=https://raw.githubusercontent.com/pablosancheznunez/image-archive-py/main/install/constraints.txt"
"%VENV%\Scripts\python.exe" -m pip install --upgrade --disable-pip-version-check --only-binary :all: -c "%TESTED%" "image-archive[app]"
if not errorlevel 1 goto installed
echo.
echo  Trying again with the latest versions...
"%VENV%\Scripts\python.exe" -m pip install --upgrade --disable-pip-version-check "image-archive[app]"
if errorlevel 1 goto failed
:installed
(
  echo @echo off
  echo title image-archive studio
  echo echo.
  echo echo  image-archive studio opens in your browser. Keep this window open while you use it.
  echo echo.
  echo "%VENV%\Scripts\python.exe" -m image_archive app
) > "%HOME_DIR%\start.bat"
powershell -NoProfile -Command "$s = (New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop') + '\image-archive studio.lnk'); $s.TargetPath = '%HOME_DIR%\start.bat'; $s.WorkingDirectory = [Environment]::GetFolderPath('MyDocuments'); $s.IconLocation = 'imageres.dll,109'; $s.Save()"
echo.
echo  Done. "image-archive studio" is on your desktop. It opens now.
echo.
start "" "%HOME_DIR%\start.bat"
timeout /t 8 >nul
exit /b 0

:findpy
for /f "delims=" %%E in ('py -3 -c "import sys; print(sys.executable if sys.version_info >= (3, 10) else '')" 2^>nul') do set "PYEXE=%%E"
if defined PYEXE exit /b 0
for /f "delims=" %%E in ('python -c "import sys; print(sys.executable if sys.version_info >= (3, 10) else '')" 2^>nul') do set "PYEXE=%%E"
if defined PYEXE exit /b 0
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PYEXE=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
exit /b 0

:nopython
echo.
echo  Python is missing and could not be installed. Install it from https://www.python.org/downloads/
echo  and open this file again.
pause
exit /b 1

:failed
echo.
echo  Installation failed. Check the internet connection and try again.
pause
exit /b 1
