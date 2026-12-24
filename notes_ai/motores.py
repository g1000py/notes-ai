"""Adaptadores de IA. Cada motor é só um comando de linha que já está logado na conta dele.

codex  -> ChatGPT Plus (codex exec)
claude -> Claude (claude -p)
gemini -> Gemini (gemini -p)
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from . import config
from .log import log

_SEM_JANELA = 0x08000000 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW


class ErroMotor(RuntimeError):
    pass


def _exe(nome: str) -> str:
    caminho = shutil.which(nome)
    if not caminho:
        raise ErroMotor(f"'{nome}' não encontrado. Instale e faça login uma vez no terminal.")
    return caminho


def _rodar(cmd: list[str], prompt: str, cwd: Path, timeout: int) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(cmd, input=prompt, cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout, creationflags=_SEM_JANELA)
    except subprocess.TimeoutExpired as e:
        raise ErroMotor(f"demorou mais de {timeout}s") from e


def perguntar(prompt: str, esforco: str = "low", usar_projeto: bool = False, timeout: int = 600,
              etapa: str = "?") -> str:
    inicio = time.time()
    try:
        texto = _perguntar(prompt, esforco, usar_projeto, timeout)
    except ErroMotor as e:
        log.error("motor falhou [%s] após %.1fs: %s", etapa, time.time() - inicio, str(e)[:500])
        raise
    log.info("motor ok [%s] %.1fs, prompt %d chars, resposta %d chars", etapa, time.time() - inicio,
             len(prompt), len(texto))
    return texto


def _perguntar(prompt: str, esforco: str, usar_projeto: bool, timeout: int) -> str:
    cfg = config.carregar()
    motor = cfg["motor"]
    projeto = Path(cfg["pasta_projeto"]).expanduser()
    with tempfile.TemporaryDirectory(prefix="pda-") as tmp:
        tmp = Path(tmp)
        cwd = projeto if (usar_projeto and projeto.is_dir()) else tmp

        if motor == "codex":
            saida = tmp / "saida.txt"
            cmd = [_exe("codex"), "exec", "--ephemeral", "--skip-git-repo-check", "-s", "read-only",
                   "-C", str(cwd), "-c", f'model_reasoning_effort="{esforco}"',
                   "--color", "never", "-o", str(saida), "-"]
            r = _rodar(cmd, prompt, cwd, timeout)
            texto = saida.read_text(encoding="utf-8").strip() if saida.exists() else ""
        elif motor == "claude":
            cmd = [_exe("claude"), "-p", "--output-format", "text",
                   "--disallowedTools", "Bash,Edit,Write,NotebookEdit,WebFetch"]
            r = _rodar(cmd, prompt, cwd, timeout)
            texto = r.stdout.strip()
        elif motor == "gemini":
            cmd = [_exe("gemini"), "-p", "-"]
            r = _rodar(cmd, prompt, cwd, timeout)
            texto = r.stdout.strip()
        else:
            raise ErroMotor(f"motor desconhecido: {motor}")

        if not texto:
            detalhe = (r.stderr or r.stdout or "").strip().splitlines()[-3:]
            raise ErroMotor(f"sem resposta do motor {motor} (código {r.returncode}): " + " | ".join(detalhe))
        return texto


if __name__ == "__main__":  # teste rápido: python -m notes_ai.motores "pergunta"
    print(perguntar(" ".join(sys.argv[1:]) or "Diga oi em uma palavra."))
