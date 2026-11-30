@echo off
cd /d %~dp0
git pull origin main
git add .
git commit -m "auto sync %date% %time%"
git push origin main
pause