@echo off
rem Build the pack zip with the installed launcher (GUI exe: wait for it, log to work\out\make-pack.log).
rem Usage: make-pack.cmd <version>
powershell -NoProfile -Command "Start-Process -Wait -NoNewWindow -FilePath \"$env:LOCALAPPDATA\Tirgumim\tirgumim.exe\" -ArgumentList '--make-pack','\"%~dp0..\pack\pack.config.json\"','--game-dir','\"D:\SteamLibrary\steamapps\common\Life Is Strange\"','--out','\"%~dp0..\work\out\life-is-strange-he-%1.zip\"' -RedirectStandardOutput '%~dp0..\work\out\make-pack.log'"
type "%~dp0..\work\out\make-pack.log"
