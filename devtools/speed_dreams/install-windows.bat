@echo off
setlocal
title BOT-MMORPG-AI for Speed Dreams
cd /d "%~dp0"
if not exist "driver\windows\botmmo.dll" goto halfpack
for %%F in (botmmo.xml driver-weights.txt car-setup.xml) do if not exist "driver\%%F" goto halfpack
set "GAME="
if exist "%~1\bin\speed-dreams-2.exe" set "GAME=%~1"
if not defined GAME call :look "%ProgramFiles(x86)%"
if not defined GAME call :look "%ProgramFiles%"
if not defined GAME call :look "%LOCALAPPDATA%"
if not defined GAME call :look "%LOCALAPPDATA%\Programs"
if not defined GAME call :look "C:"
if not defined GAME call :look "D:"
if not defined GAME (
  echo I can't find Speed Dreams on this PC.
  echo Get it free from https://www.speed-dreams.net
  echo Already have it? Drag its folder onto this file.
  goto end
)
echo Found the game: %GAME%
set "A=%GAME%\share\games\speed-dreams-2\drivers\botmmo"
set "B=%GAME%\lib\games\speed-dreams-2\drivers\botmmo"
if /i "%~n0"=="REMOVE-windows" goto remove
if not exist "%A%" mkdir "%A%" 2>nul
if not exist "%B%" mkdir "%B%" 2>nul
for %%F in (botmmo.xml driver-weights.txt car-setup.xml) do if exist "%A%\%%F" del /q "%A%\%%F" 2>nul
if exist "%B%\botmmo.dll" del /q "%B%\botmmo.dll" 2>nul
if exist "%B%\botmmo.dll" goto locked
for %%F in (botmmo.xml driver-weights.txt car-setup.xml) do copy /y "driver\%%F" "%A%" >nul 2>nul
copy /y "driver\windows\botmmo.dll" "%B%" >nul 2>nul
for %%F in (botmmo.xml driver-weights.txt car-setup.xml) do if not exist "%A%\%%F" goto locked
if not exist "%B%\botmmo.dll" goto locked
echo Done! Start Speed Dreams and choose Race, Quick Race, Configure.
echo Pick the driver BOT-MMORPG-AI and press Start.
goto end

:remove
if exist "%A%" rmdir /s /q "%A%" 2>nul
if exist "%B%" rmdir /s /q "%B%" 2>nul
if exist "%B%" goto locked
echo The AI driver is gone. The game is as before.
goto end

:halfpack
echo Some files are missing. Unpack the whole zip into a folder first,
echo then start this file from that folder.
goto end

:locked
echo Windows does not let me write into the game's folder.
echo Close the game. Then right-click this file and choose "Run as administrator".
goto end

:look
if "%~1"=="" exit /b
for /f "delims=" %%D in ('dir /b /ad "%~1\*speed*dreams*" 2^>nul') do if exist "%~1\%%D\bin\speed-dreams-2.exe" set "GAME=%~1\%%D"
exit /b

:end
if not "%BOTMMO_NO_PAUSE%"=="1" pause
