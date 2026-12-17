@echo off
rem AI player: an LLM joins a hosted multiplayer game as one nation and talks in the game chat.
rem Settings (game, host IP, nation, personality, second license key): %USERPROFILE%\.mheditor\ai_player.json
rem (created on the first run). LLM provider and key: the editors' AI chat settings. Close with Ctrl+C.
cd /d "%~dp0tools"
python ai_player.py %*
pause
