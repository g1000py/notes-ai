"""Configuração do Notes AI.

Fica num JSON na pasta de dados do usuário (%APPDATA%\\NotesAI no Windows,
~/.config/notes-ai no Linux). Os campos do dia a dia também mudam pela tela de Ajustes (⚙).
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
PROMPTS_DIR = APP_DIR / "prompts"


def dados_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        return base / "NotesAI"
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "notes-ai"


CONFIG_PATH = dados_dir() / "config.json"

PADRAO = {
    # Pasta do projeto do Codex que ele já usa. As reuniões ficam em <pasta>/notes-ai/.
    "pasta_projeto": str(Path.home() / "Documentos" / "notes-ai-dados"),
    # codex | claude | gemini
    "motor": "codex",
    # Esforço do motor em cada uso (codex: low | medium | high)
    "esforco_rascunho": "low",
    "esforco_organizar": "low",
    "esforco_completa": "medium",
    # Consultar o projeto (AGENTS.md, RAG) ao organizar. O Rascunho nunca consulta: precisa ser rápido.
    "usar_contexto_projeto": True,
    # Whisper: tiny | base | small | medium | large-v3-turbo
    "whisper_modelo": "small",
    "whisper_threads": 0,  # 0 = automático
    # Diarização: -1 = descobrir sozinho quantas pessoas falaram
    "limiar_falantes": 0.5,
    "sempre_no_topo": False,
    # Nome no título da janela e na barra de tarefas. Para ninguém desconfiar, use algo neutro como "Notas".
    "nome_janela": "Notes AI",
    # Finalizar: pasta compartilhada para onde vai a ata revisada (ex.: uma pasta do Google Drive
    # para computador). Vazio = desligado. Quem sobe para a nuvem é o programa da pasta.
    "pasta_publicacao": "",
    "publicar_notas": False,
    "publicar_transcricao": False,
    # Pergunta se quer ver o tour de como usar ao abrir o app (dá para desligar e religar nos Ajustes).
    "tutorial_ao_abrir": True,
    "porta": 8765,
}


def carregar() -> dict:
    cfg = dict(PADRAO)
    if CONFIG_PATH.exists():
        try:
            cfg.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
        except json.JSONDecodeError:
            pass
    else:
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_PATH.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    return cfg


def salvar(cfg: dict) -> None:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")


def whisper_baixados() -> list[str]:
    """Modelos do Whisper que já estão no computador (só esses podem ser escolhidos na tela)."""
    d = dados_dir() / "modelos" / "whisper"
    nomes = [p.name.rsplit("faster-whisper-", 1)[-1] for p in d.glob("models--*--faster-whisper-*") if p.is_dir()]
    ordem = ["tiny", "base", "small", "medium", "large-v3-turbo", "large-v3"]
    return sorted(nomes, key=lambda n: ordem.index(n) if n in ordem else 99)


def modelos_dir() -> Path:
    """Modelos de IA locais (Whisper, diarização)."""
    d = dados_dir() / "modelos"
    d.mkdir(parents=True, exist_ok=True)
    return d


def perfil_path() -> Path:
    """Perfil editável (quem ele é, siglas, tom). Copiado do padrão na primeira vez."""
    p = dados_dir() / "perfil.md"
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text((PROMPTS_DIR / "perfil_padrao.md").read_text(encoding="utf-8"), encoding="utf-8")
    return p
