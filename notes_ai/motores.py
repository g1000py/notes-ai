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
              etapa: str = "?", motor: str | None = None) -> str:
    inicio = time.time()
    try:
        texto = _perguntar(prompt, esforco, usar_projeto, timeout, motor)
    except ErroMotor as e:
        log.error("motor falhou [%s] após %.1fs: %s", etapa, time.time() - inicio, str(e)[:500])
        raise
    log.info("motor ok [%s] %.1fs, prompt %d chars, resposta %d chars", etapa, time.time() - inicio,
             len(prompt), len(texto))
    return texto


def _perguntar(prompt: str, esforco: str, usar_projeto: bool, timeout: int, motor: str | None = None) -> str:
    cfg = config.carregar()
    motor = motor or cfg["motor"]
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

        # Código de saída diferente de 0 é erro, mesmo com texto na saída: o CLI às vezes escreve
        # a mensagem de erro (ex.: "Failed to authenticate") no stdout, e ela não pode virar resposta.
        if r.returncode != 0 or not texto:
            bruto = (r.stderr or r.stdout or "")
            if any(p in bruto.lower() for p in ("authenticat", "login", "logged in", "unauthorized", "oauth")):
                raise ErroMotor(f"o {motor} precisa de login de novo: abra o terminal, rode '{motor}' e entre na conta")
            detalhe = bruto.strip().splitlines()[-3:]
            raise ErroMotor(f"sem resposta do motor {motor} (código {r.returncode}): " + " | ".join(detalhe))
        return texto


if __name__ == "__main__":  # teste rápido: python -m notes_ai.motores "pergunta"
    print(perguntar(" ".join(sys.argv[1:]) or "Diga oi em uma palavra."))
