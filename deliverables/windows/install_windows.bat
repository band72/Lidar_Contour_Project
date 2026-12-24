@echo off
REM Creates the desktop shortcut by handing off to the project's main install_windows.bat.
if not exist "%~dp0..\..\pyproject.toml" (
    echo [ERROR] This script needs the full project source, two folders above it.
    echo         To run without the source, use LidarContourStudio-Windows-x64.zip instead.
    pause
    exit /b 1
)
call "%~dp0..\..\install_windows.bat" %*
