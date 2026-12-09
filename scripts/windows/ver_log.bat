@echo off
cd /d "%~dp0..\.."
title Radar - log en vivo
powershell -NoProfile -Command "Get-Content radar.log -Tail 30 -Wait -Encoding UTF8"
