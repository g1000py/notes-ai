"""Log para depurar à distância.

Grava em <dados>/logs/notes-ai.log (gira em 3 arquivos de 1 MB).
REGRA: nunca registrar conteúdo de reunião (notas, perguntas, respostas, transcrição).
Só tempos, tamanhos, nomes de etapa e erros. O relatório é copiado e colado em conversas.
"""
from __future__ import annotations

import logging
import os
import platform
import shutil
import subprocess
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from . import config

RAIZ_APP = Path(__file__).resolve().parent.parent
log = logging.getLogger("notes_ai")


def arquivo() -> Path:
    d = config.dados_dir() / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d / "notes-ai.log"


def configurar() -> None:
    if log.handlers:
        return
    h = RotatingFileHandler(arquivo(), maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%Y-%m-%d %H:%M:%S"))
    log.addHandler(h)
    log.setLevel(logging.INFO)
    # erros do servidor web também vão para o arquivo
    for nome in ("uvicorn.error",):
        logging.getLogger(nome).addHandler(h)


def versao() -> str:
    """Commit atual lido direto do .git (funciona mesmo sem o git instalado)."""
    git = RAIZ_APP / ".git"
    try:
        head = (git / "HEAD").read_text().strip()
        if head.startswith("ref: "):
            ref = head[5:]
            f = git / ref
            if f.exists():
                sha = f.read_text().strip()
            else:
                sha = next(l.split()[0] for l in (git / "packed-refs").read_text().splitlines()
                           if l.endswith(" " + ref))
            return f"{sha[:7]} ({ref.rsplit('/', 1)[-1]})"
        return head[:7]
    except (OSError, StopIteration):
        return "desconhecida"


def _ram_gb() -> str:
    try:
        if sys.platform == "win32":
            import ctypes

            class M(ctypes.Structure):
                _fields_ = [("l", ctypes.c_ulong), ("c", ctypes.c_ulong), ("t", ctypes.c_ulonglong),
                            ("a", ctypes.c_ulonglong), ("x", ctypes.c_ulonglong * 5)]
            m = M(); m.l = ctypes.sizeof(M)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            return f"{m.t / 2**30:.0f} GB"
        kb = int(next(l for l in Path("/proc/meminfo").read_text().splitlines() if l.startswith("MemTotal")).split()[1])
        return f"{kb / 2**20:.0f} GB"
    except Exception:  # noqa: BLE001
        return "?"


def _cmd(args: list[str]) -> str:
    exe = shutil.which(args[0])
    if not exe:
        return "não encontrado"
    try:
        r = subprocess.run([exe, *args[1:]], capture_output=True, text=True, timeout=10,
                           creationflags=0x08000000 if sys.platform == "win32" else 0)
        return (r.stdout or r.stderr).strip().splitlines()[0][:80] if (r.stdout or r.stderr) else "ok"
    except Exception as e:  # noqa: BLE001
        return f"erro: {type(e).__name__}"


def maquina() -> dict:
    cfg = config.carregar()
    gpu = _cmd(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"])
    return {
        "versão": versao(),
        "sistema": f"{platform.system()} {platform.release()} ({platform.version()[:40]})",
        "processador": f"{platform.processor() or platform.machine()} · {os.cpu_count()} threads",
        "RAM": _ram_gb(),
        "GPU NVIDIA": gpu if gpu != "não encontrado" else "não",
        "Python": platform.python_version(),
        "motor": f"{cfg['motor']} ({_cmd([cfg['motor'], '--version'])})",
        "whisper": cfg["whisper_modelo"],
        "pasta do projeto existe": str(Path(cfg["pasta_projeto"]).expanduser().is_dir()),
    }


def relatorio(linhas: int = 200) -> str:
    cab = "\n".join(f"{k}: {v}" for k, v in maquina().items())
    f = arquivo()
    corpo = ""
    if f.exists():
        corpo = "\n".join(f.read_text(encoding="utf-8", errors="replace").splitlines()[-linhas:])
    return f"== Notes AI: relatório ==\n{cab}\n\n== últimas linhas do log ==\n{corpo or '(vazio)'}\n"
