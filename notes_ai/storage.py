"""Tudo vira arquivo legível dentro da pasta do projeto do Codex.

<pasta_projeto>/notes-ai/
    glossario.md
    2026-12-23_1430/
        meta.json         título, assunto, falantes, status
        notas.md          aba Notas
        rascunho.md       perguntas rápidas e respostas
        audio.wav
        transcricao.md    "Falante 1 [00:12]: ..."
        ata_rapida.md     etapa 1 (só das anotações)
        ata.md            etapa 2 (com o áudio)
    .lixeira/             reuniões apagadas (recuperáveis até esvaziar)
"""
from __future__ import annotations

import json
import re
import shutil
import threading
import unicodedata
from datetime import datetime
from pathlib import Path

from . import config

_lock = threading.Lock()


def raiz() -> Path:
    r = Path(config.carregar()["pasta_projeto"]).expanduser() / "notes-ai"
    r.mkdir(parents=True, exist_ok=True)
    return r


def _slug(txt: str) -> str:
    txt = unicodedata.normalize("NFKD", txt).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-zA-Z0-9]+", "-", txt).strip("-").lower()[:40]


def pasta(rid: str) -> Path:
    if not re.fullmatch(r"[\w\-]+", rid):
        raise ValueError("id inválido")
    p = raiz() / rid
    if not p.is_dir():
        raise FileNotFoundError(rid)
    return p


def ler(rid: str, nome: str, padrao: str = "") -> str:
    f = pasta(rid) / nome
    return f.read_text(encoding="utf-8") if f.exists() else padrao


def escrever(rid: str, nome: str, conteudo: str) -> None:
    f = pasta(rid) / nome
    tmp = f.with_suffix(f.suffix + ".tmp")
    tmp.write_text(conteudo, encoding="utf-8")
    tmp.replace(f)


def meta(rid: str) -> dict:
    return json.loads(ler(rid, "meta.json", "{}"))


def salvar_meta(rid: str, **campos) -> dict:
    with _lock:
        m = meta(rid)
        m.update(campos)
        escrever(rid, "meta.json", json.dumps(m, indent=2, ensure_ascii=False))
        return m


def nova(titulo: str = "", assunto: str = "") -> str:
    agora = datetime.now()
    rid = agora.strftime("%Y-%m-%d_%H%M%S")
    (raiz() / rid).mkdir(parents=True, exist_ok=False)
    salvar_meta(rid, titulo=titulo or "Sem título", assunto=assunto, criado=agora.isoformat(timespec="seconds"),
                falantes={}, status="nova")
    escrever(rid, "notas.md", "")
    return rid


def listar() -> list[dict]:
    itens = []
    for p in sorted(raiz().iterdir(), reverse=True):
        if p.is_dir() and (p / "meta.json").exists():
            m = json.loads((p / "meta.json").read_text(encoding="utf-8"))
            itens.append({"id": p.name, "titulo": m.get("titulo", ""), "assunto": m.get("assunto", ""),
                          "criado": m.get("criado", ""), "status": m.get("status", ""),
                          "tem_ata": (p / "ata.md").exists() or (p / "ata_rapida.md").exists()})
    return itens


def anteriores_do_assunto(rid: str, limite: int = 2) -> list[tuple[str, str]]:
    """Atas das últimas reuniões do mesmo assunto, pra dar contexto."""
    assunto = meta(rid).get("assunto", "").strip().lower()
    if not assunto:
        return []
    saida = []
    for it in listar():
        if it["id"] == rid or it["assunto"].strip().lower() != assunto:
            continue
        p = raiz() / it["id"]
        for nome in ("ata.md", "ata_rapida.md"):
            if (p / nome).exists():
                saida.append((it["criado"][:10], (p / nome).read_text(encoding="utf-8")[:4000]))
                break
        if len(saida) >= limite:
            break
    return saida


# ---------- Lixeira ----------
# Apagar move a pasta para notes-ai/.lixeira/ (dá para restaurar). Só "esvaziar" apaga de vez.
# O ponto no nome deixa a lixeira fora de listar(), da busca e de pasta().

def lixeira() -> Path:
    return raiz() / ".lixeira"


def apagar(rid: str) -> None:
    origem = pasta(rid)
    m = meta(rid)
    m["apagada_em"] = datetime.now().isoformat(timespec="seconds")
    escrever(rid, "meta.json", json.dumps(m, indent=2, ensure_ascii=False))
    destino = lixeira() / rid
    n = 2
    while destino.exists():  # mesma reunião apagada, restaurada e apagada de novo
        destino = lixeira() / f"{rid}~{n}"
        n += 1
    lixeira().mkdir(exist_ok=True)
    origem.rename(destino)


def listar_lixeira() -> list[dict]:
    if not lixeira().is_dir():
        return []
    itens = []
    for p in lixeira().iterdir():
        f = p / "meta.json"
        if p.is_dir() and f.exists():
            m = json.loads(f.read_text(encoding="utf-8"))
            itens.append({"id": p.name, "titulo": m.get("titulo", ""), "assunto": m.get("assunto", ""),
                          "criado": m.get("criado", ""), "apagada_em": m.get("apagada_em", "")})
    return sorted(itens, key=lambda i: i["apagada_em"], reverse=True)


def restaurar(lid: str) -> str:
    if not re.fullmatch(r"[\w\-~]+", lid) or not (lixeira() / lid).is_dir():
        raise FileNotFoundError(lid)
    rid = lid.split("~")[0]
    if (raiz() / rid).exists():
        raise FileExistsError(rid)
    (lixeira() / lid).rename(raiz() / rid)
    salvar_meta(rid, apagada_em=None)
    return rid


def esvaziar_lixeira() -> int:
    """Apaga de vez. Devolve quantas reuniões foram apagadas."""
    n = 0
    for p in list(lixeira().iterdir()) if lixeira().is_dir() else []:
        if p.is_dir():
            shutil.rmtree(p)
            n += 1
    return n


# ---------- Busca ----------

_ONDE = {"notas.md": "notas", "ata.md": "ata", "ata_rapida.md": "ata rápida",
         "rascunho.md": "rascunho", "transcricao.md": "transcrição"}


def _norm(txt: str) -> str:
    return unicodedata.normalize("NFKD", txt).encode("ascii", "ignore").decode().lower()


def buscar(q: str = "", de: str = "", ate: str = "") -> list[dict]:
    """Procura em título, assunto e no conteúdo de todos os arquivos, sem ligar para acento
    e maiúscula. de/ate no formato AAAA-MM-DD (inclusive)."""
    termos = _norm(q).split()
    saida = []
    for it in listar():
        dia = it["criado"][:10]
        if (de and dia < de) or (ate and dia > ate):
            continue
        if not termos:
            saida.append({**it, "trecho": "", "onde": ""})
            continue
        p = raiz() / it["id"]
        textos = {"título": f"{it['titulo']} {it['assunto']}"}
        for arq, nome in _ONDE.items():
            if (p / arq).exists():
                textos[nome] = (p / arq).read_text(encoding="utf-8")
        tudo = _norm(" ".join(textos.values()))
        if not all(t in tudo for t in termos):
            continue
        trecho, onde = "", ""
        for nome, txt in textos.items():  # primeiro lugar onde o 1º termo aparece
            n = _norm(txt)
            i = n.find(termos[0])
            if i >= 0 and nome != "título":
                ini = max(0, i - 50)
                limpo = re.sub(r"[#*|~`>]+|-{3,}|\[\d{2}:\d{2}\]", " ", txt[ini:i + 90])  # tira símbolos de Markdown
                trecho = (("…" if ini else "") + " ".join(limpo.split()) + "…")
                onde = nome
                break
        saida.append({**it, "trecho": trecho, "onde": onde})
    return saida


# ---------- Rascunho (perguntas rápidas) ----------

def rascunho(rid: str) -> list[dict]:
    return json.loads(ler(rid, "rascunho.json", "[]"))


def add_rascunho(rid: str, pergunta: str, resposta: str) -> list[dict]:
    with _lock:
        itens = rascunho(rid)
        itens.append({"p": pergunta, "r": resposta})
        escrever(rid, "rascunho.json", json.dumps(itens, indent=2, ensure_ascii=False))
        escrever(rid, "rascunho.md", "\n\n".join(f"**{i['p']}**\n{i['r']}" for i in itens) + "\n")
        return itens


# ---------- Glossário ----------

def glossario_path() -> Path:
    g = raiz() / "glossario.md"
    if not g.exists():
        g.write_text("# Glossário\n\n", encoding="utf-8")
    return g


def buscar_glossario(termo: str) -> str | None:
    chave = termo.strip().rstrip("?").strip().lower()
    for linha in glossario_path().read_text(encoding="utf-8").splitlines():
        if linha.startswith("- ") and ":" in linha:
            k, v = linha[2:].split(":", 1)
            if k.strip().lower() == chave:
                return v.strip()
    return None


def add_glossario(termo: str, significado: str) -> None:
    termo = termo.strip().rstrip("?").strip()
    # Só guarda o que parece sigla/termo curto, não pergunta longa.
    if not termo or len(termo.split()) > 4 or buscar_glossario(termo):
        return
    with _lock, glossario_path().open("a", encoding="utf-8") as f:
        f.write(f"- {termo}: {significado.strip()}\n")


def termos_glossario() -> list[str]:
    return [l[2:].split(":", 1)[0].strip() for l in glossario_path().read_text(encoding="utf-8").splitlines()
            if l.startswith("- ") and ":" in l]
