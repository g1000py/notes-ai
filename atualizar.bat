@echo off
rem Baixa a versao nova do Notes AI do GitHub e atualiza as dependencias.
rem Suas anotacoes, perfil e ajustes NAO ficam aqui dentro, entao nao sao afetados.
cd /d "%~dp0"

rem Se alguem (ou o Codex) mexeu nos arquivos do app, para aqui para nao perder nada.
for /f %%i in ('git status --porcelain --untracked-files=no') do (
  echo Os arquivos do app foram alterados neste computador:
  git status --short --untracked-files=no
  echo.
  echo Atualizacao cancelada para nao apagar essas mudancas. Fale com quem cuida do app.
  pause
  exit /b 1
)

taskkill /f /im pythonw.exe /fi "WINDOWTITLE eq Notes AI" >nul 2>&1
git pull --ff-only || goto erro
uv pip install --python .venv\Scripts\python.exe -r requirements.txt || goto erro
echo.
echo Atualizado. Pode abrir o Notes AI de novo.
pause
exit /b 0
:erro
echo.
echo Algo deu errado. Veja a mensagem acima.
pause
exit /b 1
