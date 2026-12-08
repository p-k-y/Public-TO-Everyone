@echo off
chcp 65001 >nul
pyinstaller --noconfirm --clean --windowed --name 监控告警 ^
  --collect-all playwright ^
  --hidden-import xlsxwriter ^
  main.py
echo.
echo 打包完成：dist\监控告警\监控告警.exe
pause