@echo off
rem Instala o Notes AI no Windows. Precisa do uv (https://docs.astral.sh/uv/) instalado.
cd /d "%~dp0"
uv venv .venv -p 3.12 || goto erro
uv pip install --python .venv\Scripts\python.exe -r requirements.txt || goto erro
.venv\Scripts\python.exe -m notes_ai.baixar_modelos small || goto erro

rem Atalho na area de trabalho com a logo (pode renomear o atalho a vontade)
if /i "%~1"=="--sem-atalho" goto fim
powershell -NoProfile -Command ^
  "$s = (New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop') + '\Notes AI.lnk');" ^
  "$s.TargetPath = '%~dp0.venv\Scripts\pythonw.exe'; $s.Arguments = '-m notes_ai'; $s.WorkingDirectory = '%~dp0';" ^
  "$s.IconLocation = '%~dp0notes_ai\static\logo.ico'; $s.Save()"

:fim
echo.
echo Pronto. Abra pelo atalho "Notes AI" na area de trabalho (ou com abrir.bat).
pause
exit /b 0
:erro
echo.
echo Algo deu errado. Veja a mensagem acima.
pause
exit /b 1
