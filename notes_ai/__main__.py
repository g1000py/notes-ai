"""Abre o Notes AI: servidor local + janelinha.

Windows: janela nativa (pywebview + WebView2, que já vem no Windows 11).
Sem pywebview: abre o Edge/Chrome em modo app (janela sem barra de endereço).
"""
from __future__ import annotations

import shutil
import socket
import subprocess
import sys
import threading
import time
import webbrowser

from . import config


def _porta_livre(porta: int) -> bool:
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", porta)) != 0


def _servidor(porta: int) -> None:
    import uvicorn
    from .servidor import app
    uvicorn.run(app, host="127.0.0.1", port=porta, log_level="warning")


def _janela_navegador(url: str) -> None:
    for nome in ("msedge", "chrome", "google-chrome", "chromium", "chromium-browser", "brave-browser"):
        exe = shutil.which(nome)
        if exe:
            subprocess.Popen([exe, f"--app={url}", "--window-size=440,620"])
            return
    webbrowser.open(url)


def main() -> None:
    # Aberto pelo atalho (pythonw.exe, sem console) não existe stdout/stderr, e o servidor web
    # quebra em silêncio ao tentar escrever neles. Manda para um arquivo dentro da pasta de logs.
    if sys.stdout is None or sys.stderr is None:
        destino = config.dados_dir() / "logs"
        destino.mkdir(parents=True, exist_ok=True)
        saida = open(destino / "console.log", "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stdout or saida
        sys.stderr = sys.stderr or saida
    if sys.platform == "win32":
        # Faz o Windows agrupar a janela como "Notes AI" (e usar o ícone do atalho), não como Python.
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("NotesAI.App")
    cfg = config.carregar()
    from . import log as logmod
    logmod.configurar()
    # em segundo plano: coletar dados da máquina chama programas externos e atrasaria a abertura
    threading.Thread(target=lambda: logmod.log.info(
        "=== app aberto · %s", " · ".join(f"{k}: {v}" for k, v in logmod.maquina().items())), daemon=True).start()
    porta = int(cfg["porta"])
    url = f"http://127.0.0.1:{porta}/"
    ja_rodando = not _porta_livre(porta)
    if not ja_rodando:
        threading.Thread(target=_servidor, args=(porta,), daemon=True).start()
        while _porta_livre(porta):
            time.sleep(0.1)

    try:
        import webview  # pywebview
    except ImportError:
        webview = None

    if webview and "--navegador" not in sys.argv:
        webview.create_window(cfg["nome_janela"], url, width=440, height=620, min_size=(340, 400),
                              on_top=bool(cfg["sempre_no_topo"]))
        # Ícone da janela e da barra de tarefas (sem isso o Windows mostra o ícone do Python)
        icone = config.APP_DIR / "static" / ("logo.ico" if sys.platform == "win32" else "logo.png")
        try:
            webview.start(icon=str(icone))
        except TypeError:  # pywebview antigo, sem o parâmetro icon
            webview.start()
    else:
        _janela_navegador(url)
        if not ja_rodando:
            try:
                while True:
                    time.sleep(3600)
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
