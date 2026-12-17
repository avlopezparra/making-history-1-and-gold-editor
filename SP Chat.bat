@echo off
rem Single-player chat: talk with the CPU nations of the game you are playing; an LLM answers as their leaders.
rem 1) once: python tools\sp_chat_mod.py install   (shows the chat bar in single-player; 'uninstall' removes it)
rem 2) run this any time, before or after opening the game: it waits for the game and for a game in progress
rem    (single player, or multiplayer as host), and follows you when you leave, load another or reopen the game. Settings: %USERPROFILE%\.mheditor\sp_chat.json
rem LLM provider and key: the editors' AI chat settings. Close with Ctrl+C.
rem When its code is updated, sp_chat exits with code 3 and starts again here with the new code.
cd /d "%~dp0tools"
:start
python sp_chat.py %*
if errorlevel 3 if not errorlevel 4 goto start
pause
