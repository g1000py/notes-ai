"""Baixa os modelos locais (Whisper + diarização) para a pasta de dados.

Uso:  python -m notes_ai.baixar_modelos [modelo_whisper ...]
Para levar num pendrive: copie a pasta 'modelos' (ver config.dados_dir()) inteira.
"""
from __future__ import annotations

import sys
import tarfile
import urllib.request
from pathlib import Path

from . import config

BASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download"
SEGMENTACAO = f"{BASE}/speaker-segmentation-models/sherpa-onnx-pyannote-segmentation-3-0.tar.bz2"
# WeSpeaker ResNet34 (VoxCeleb): no teste de 23/12 foi o único que, com window_shift 0.05,
# não cortou falas no meio. Teste feito em áudio sintético: revalidar com vozes reais.
EMBEDDING = f"{BASE}/speaker-recongition-models/wespeaker_en_voxceleb_resnet34_LM.onnx"


def caminhos() -> tuple[Path, Path]:
    d = config.modelos_dir()
    return (d / "sherpa-onnx-pyannote-segmentation-3-0" / "model.onnx",
            d / "wespeaker_en_voxceleb_resnet34_LM.onnx")


def _baixar(url: str, destino: Path) -> None:
    print(f"baixando {url.rsplit('/', 1)[-1]} ...", flush=True)
    tmp = destino.with_suffix(destino.suffix + ".part")
    urllib.request.urlretrieve(url, tmp)
    tmp.replace(destino)


def diarizacao() -> None:
    seg, emb = caminhos()
    d = config.modelos_dir()
    if not seg.exists():
        arq = d / "segmentacao.tar.bz2"
        _baixar(SEGMENTACAO, arq)
        with tarfile.open(arq) as t:
            t.extractall(d, filter="data")
        arq.unlink()
    if not emb.exists():
        _baixar(EMBEDDING, emb)
    print("diarização ok")


def whisper(nome: str) -> None:
    from faster_whisper import WhisperModel
    print(f"baixando whisper {nome} ...", flush=True)
    WhisperModel(nome, device="cpu", compute_type="int8", download_root=str(config.modelos_dir() / "whisper"))
    print(f"whisper {nome} ok")


if __name__ == "__main__":
    diarizacao()
    for nome in (sys.argv[1:] or [config.carregar()["whisper_modelo"]]):
        whisper(nome)
