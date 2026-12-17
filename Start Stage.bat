@echo off
rem Chanel's stage for Windows: double-click this file. First run sets up Python packages (a few minutes).
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" goto check_clips

echo First run: setting up the stage. This takes a few minutes, once.
where py >nul 2>nul
if %errorlevel%==0 (
  py -3.12 -m venv .venv 2>nul
  if not exist ".venv\Scripts\python.exe" py -3 -m venv .venv
) else (
  python -m venv .venv
)
if not exist ".venv\Scripts\python.exe" goto no_python
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto install_failed
rem a "Chanel Stage" shortcut on the Desktop, so the stage opens like an app from now on
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Chanel Stage.lnk'); $s.TargetPath='%~dp0Start Stage.bat'; $s.WorkingDirectory='%~dp0'; $s.WindowStyle=7; $s.Save()"
echo A "Chanel Stage" shortcut is now on the Desktop.

:check_clips
if not exist "logs\body\samples\approved" goto no_clips
if not exist "logs\body\approved" goto no_pictures
start "" ".venv\Scripts\pythonw.exe" stage_launch.py
exit /b 0

:no_python
echo.
echo Python was not found. Install Python 3.12 from https://www.python.org/downloads/
echo and tick "Add python.exe to PATH" during the install. Then double-click this file again.
pause
exit /b 1

:install_failed
echo.
echo Installing the packages failed. Check the internet connection, delete the .venv folder and try again.
pause
exit /b 1

:no_clips
echo.
echo The clip videos are missing. Copy the folder  logs\body\samples\approved  from the hard disk
echo into this folder, so that it sits at  %~dp0logs\body\samples\approved
pause
exit /b 1

:no_pictures
echo.
echo The dress pictures are missing. Copy the folder  logs\body\approved  from the hard disk
echo into this folder, so that it sits at  %~dp0logs\body\approved
pause
exit /b 1
