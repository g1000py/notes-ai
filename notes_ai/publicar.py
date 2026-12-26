"""Finalizar: copia a ata revisada para uma pasta compartilhada (ex.: pasta do Google Drive).

Quem leva o arquivo para a nuvem é o programa de sincronização da pasta (Google Drive para
computador, OneDrive...), não o Notes AI. Por isso o app mostra "Finalizada", nunca "Sincronizada".

Garantias:
- desligado por padrão (só funciona com `pasta_publicacao` no config);
- só a ata vai por padrão; notas e transcrição só se o config pedir; áudio e rascunho nunca;
- nada é sobrescrito: cada finalização com conteúdo novo vira uma revisão nova (rev1, rev2...);
- clicar duas vezes sem mudar nada não cria arquivo repetido;
- o arquivo aparece de uma vez (gravação temporária + renomear), então a sincronização
  nunca pega um arquivo pela metade.
"""
from __future__ import annotations

import hashlib
import os
import threading
from datetime import datetime
from pathlib import Path

from . import config, storage
from .log import log

_lock = threading.Lock()


class ErroPublicacao(RuntimeError):
    """`codigo` vai para o log (sem caminhos nem conteúdo); a mensagem vai para a tela."""
    def __init__(self, msg: str, codigo: str):
        super().__init__(msg)
        self.codigo = codigo


def _destino() -> Path | None:
    bruto = (config.carregar().get("pasta_publicacao") or "").strip()
    return Path(bruto).expanduser() if bruto else None


def _ata(rid: str) -> str:
    return (storage.ler(rid, "ata.md") or storage.ler(rid, "ata_rapida.md")).strip()


def _corpo(rid: str) -> str:
    """O que vai ser publicado, sem o cabeçalho (é sobre isto que se detecta mudança)."""
    cfg = config.carregar()
    partes = [_ata(rid)]
    if cfg.get("publicar_notas") and storage.ler(rid, "notas.md").strip():
        partes.append("## Anotações\n\n" + storage.ler(rid, "notas.md").strip())
    if cfg.get("publicar_transcricao") and storage.ler(rid, "transcricao.md").strip():
        partes.append("## Transcrição\n\n" + storage.ler(rid, "transcricao.md").strip())
    return "\n\n".join(partes) + "\n"


def _hash(txt: str) -> str:
    return hashlib.sha256(txt.encode("utf-8")).hexdigest()


def estado(rid: str) -> dict:
    """Para a tela: se está ligado, para onde vai e como está esta reunião."""
    destino = _destino()
    pubs = storage.meta(rid).get("publicacoes", [])
    ultima = pubs[-1] if pubs else None
    tem_ata = bool(_ata(rid))
    cfg = config.carregar()
    return {
        "habilitada": destino is not None,
        "pasta": destino.name if destino else "",
        "inclui": ["ata"] + (["anotações"] if cfg.get("publicar_notas") else [])
                  + (["transcrição"] if cfg.get("publicar_transcricao") else []),
        "revisao": ultima["revisao"] if ultima else 0,
        "quando": ultima["quando"] if ultima else "",
        "mudou_depois": bool(ultima and tem_ata and _hash(_corpo(rid)) != ultima["hash"]),
        "tem_ata": tem_ata,
    }


def _slug_titulo(rid: str) -> str:
    return storage._slug(storage.meta(rid).get("titulo", "")) or "reuniao"


def finalizar(rid: str) -> dict:
    destino = _destino()
    if destino is None:
        raise ErroPublicacao("a pasta de publicação não está configurada", "desligada")
    if not destino.is_dir():
        raise ErroPublicacao(f"a pasta '{destino}' não foi encontrada. Ela existe e o Drive está aberto?",
                             "pasta_inexistente")
    if not _ata(rid):
        raise ErroPublicacao("ainda não há ata para finalizar", "sem_ata")

    with _lock:
        m = storage.meta(rid)
        pubs = list(m.get("publicacoes", []))
        corpo = _corpo(rid)
        h = _hash(corpo)
        if pubs and pubs[-1]["hash"] == h:  # nada mudou (ex.: clique duplo): não repete
            return {"revisao": pubs[-1]["revisao"], "arquivo": pubs[-1]["arquivo"], "nova": False}

        rev = (pubs[-1]["revisao"] + 1) if pubs else 1
        agora = datetime.now().astimezone()
        data = (m.get("criado") or agora.isoformat())[:10]
        cabecalho = (
            "---\n"
            f"titulo: \"{m.get('titulo', '').replace(chr(34), chr(39))}\"\n"
            f"assunto: \"{m.get('assunto', '').replace(chr(34), chr(39))}\"\n"
            f"data_reuniao: {data}\n"
            f"finalizada_em: {agora.isoformat(timespec='seconds')}\n"
            f"revisao: {rev}\n"
            f"id: {rid}\n"
            "---\n\n"
        )
        # Nunca sobrescreve: se o nome já existir (outra máquina, cópia manual), sobe o número.
        while True:
            arquivo = destino / f"{data}_{_slug_titulo(rid)}_rev{rev}.md"
            if not arquivo.exists():
                break
            rev += 1
            cabecalho = cabecalho.replace(f"revisao: {rev - 1}\n", f"revisao: {rev}\n")

        tmp = destino / f".notes-ai-{os.getpid()}-{rid}.part"
        try:
            with open(tmp, "w", encoding="utf-8", newline="\n") as f:
                f.write(cabecalho + corpo)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, arquivo)
        except OSError as e:
            tmp.unlink(missing_ok=True)
            raise ErroPublicacao(f"não consegui gravar na pasta ({e.strerror or e})", f"erro_gravacao:{e.errno}") from e

        pubs.append({"revisao": rev, "arquivo": arquivo.name, "quando": agora.isoformat(timespec="seconds"),
                     "hash": h})
        storage.salvar_meta(rid, publicacoes=pubs, status="finalizada")
        log.info("ata finalizada: revisão %d, %d bytes", rev, len(corpo.encode("utf-8")))
        return {"revisao": rev, "arquivo": arquivo.name, "nova": True}
