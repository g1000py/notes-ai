"""Áudio -> texto separado por voz. Tudo local: faster-whisper + sherpa-onnx."""
from __future__ import annotations

import os
import re
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np

from . import baixar_modelos, config

Progresso = Callable[[str], None]


@dataclass
class Fala:
    inicio: float
    fim: float
    falante: str
    texto: str


def ler_wav(caminho: Path) -> np.ndarray:
    with wave.open(str(caminho), "rb") as w:
        assert w.getframerate() == 16000 and w.getnchannels() == 1 and w.getsampwidth() == 2
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768.0


def _threads() -> int:
    n = int(config.carregar().get("whisper_threads") or 0)
    return n or max(1, (os.cpu_count() or 4) - 2)


def diarizar(amostras: np.ndarray, num_falantes: int = -1) -> list[tuple[float, float, int]]:
    import sherpa_onnx as so
    seg, emb = baixar_modelos.caminhos()
    if not seg.exists() or not emb.exists():
        baixar_modelos.diarizacao()
    n = _threads()
    cfg = so.OfflineSpeakerDiarizationConfig(
        segmentation=so.OfflineSpeakerSegmentationModelConfig(
            pyannote=so.OfflineSpeakerSegmentationPyannoteModelConfig(model=str(seg), window_shift_ratio=0.05), num_threads=n),
        embedding=so.SpeakerEmbeddingExtractorConfig(model=str(emb), num_threads=n),
        clustering=so.FastClusteringConfig(num_clusters=num_falantes,
                                           threshold=float(config.carregar()["limiar_falantes"])),
        min_duration_on=0.3, min_duration_off=0.5)
    sd = so.OfflineSpeakerDiarization(cfg)
    res = sd.process(amostras).sort_by_start_time()
    return [(s.start, s.end, s.speaker) for s in res]


def transcrever(amostras: np.ndarray, dicas: list[str]):
    from faster_whisper import WhisperModel
    nome = config.carregar()["whisper_modelo"]
    modelo = WhisperModel(nome, device="cpu", compute_type="int8", cpu_threads=_threads(),
                          download_root=str(config.modelos_dir() / "whisper"))
    prompt = ("Reunião de trabalho em português. Termos: " + ", ".join(dicas[:60]) + ".") if dicas else None
    segs, _ = modelo.transcribe(amostras, language="pt", vad_filter=True, word_timestamps=True,
                                initial_prompt=prompt, condition_on_previous_text=False)
    return segs


def _falante_em(t0: float, t1: float, diar: list[tuple[float, float, int]]) -> int | None:
    melhor, sobra = None, 0.0
    for a, b, s in diar:
        sob = min(t1, b) - max(t0, a)
        if sob > sobra:
            melhor, sobra = s, sob
    if melhor is None and diar:  # palavra caiu num buraco: pega o trecho mais próximo
        melhor = min(diar, key=lambda d: min(abs(d[0] - t1), abs(d[1] - t0)))[2]
    return melhor


def contar_presentes(notas: str) -> int:
    """Se a anotação tiver 'presentes: A, B, C', usa isso como número de vozes."""
    m = re.search(r"^\s*-?\s*presentes?\s*:\s*(.+)$", notas, re.IGNORECASE | re.MULTILINE)
    if not m:
        return -1
    nomes = [n for n in re.split(r",| e ", m.group(1)) if n.strip()]
    return len(nomes) if len(nomes) >= 2 else -1


def processar(wav: Path, dicas: list[str], num_falantes: int = -1, progresso: Progresso = print) -> list[Fala]:
    amostras = ler_wav(wav)
    if amostras.size < 16000:
        return []
    progresso("separando vozes")
    diar = diarizar(amostras, num_falantes)
    progresso("transcrevendo")
    dur = len(amostras) / 16000
    palavras: list[list] = []  # [inicio, fim, texto, falante]
    for seg in transcrever(amostras, dicas):
        progresso(f"transcrevendo {int(100 * seg.end / dur)}%")
        for p in (seg.words or []):
            palavras.append([p.start, p.end, p.word, _falante_em(p.start, p.end, diar)])
    _encaixar_trocas(palavras)

    # Renumera falantes por ordem de aparição: Falante 1, 2, 3...
    ordem: dict[int, str] = {}
    falas: list[Fala] = []
    for ini, fim, txt, s in palavras:
        rotulo = ordem.setdefault(s, f"Falante {len(ordem) + 1}") if s is not None else "Falante ?"
        if falas and falas[-1].falante == rotulo and ini - falas[-1].fim < 2.0:
            falas[-1].texto += txt
            falas[-1].fim = fim
        else:
            falas.append(Fala(ini, fim, rotulo, txt.strip()))
    for f in falas:
        f.texto = f.texto.strip()
    return [f for f in falas if f.texto]


def _encaixar_trocas(palavras: list[list], janela: float = 2.5, pausa_min: float = 0.25) -> None:
    """A diarização costuma errar a fronteira entre falantes em 1 a 3 s. Gente troca de vez
    numa pausa, então movemos cada troca para a maior pausa entre palavras ali perto."""
    i = 1
    while i < len(palavras):
        if palavras[i][3] == palavras[i - 1][3]:
            i += 1
            continue
        t = palavras[i][0]
        melhor, maior = i, palavras[i][0] - palavras[i - 1][1]
        for j in range(1, len(palavras)):
            if abs(palavras[j][0] - t) > janela:
                continue
            pausa = palavras[j][0] - palavras[j - 1][1]
            if pausa > maior + 0.05:
                melhor, maior = j, pausa
        if melhor != i and maior >= pausa_min:
            antes, depois = palavras[i - 1][3], palavras[i][3]
            if melhor < i:  # troca acontece antes: palavras [melhor, i) passam para quem vem depois
                for k in range(melhor, i):
                    palavras[k][3] = depois
            else:  # troca acontece depois: palavras [i, melhor) ficam com quem vinha antes
                for k in range(i, melhor):
                    palavras[k][3] = antes
            i = max(melhor, i) + 1
        else:
            i += 1


def mmss(t: float) -> str:
    return f"{int(t // 60):02d}:{int(t % 60):02d}"


def para_markdown(falas: list[Fala], nomes: dict[str, str] | None = None) -> str:
    nomes = nomes or {}
    return "\n\n".join(f"**{nomes.get(f.falante) or f.falante}** [{mmss(f.inicio)}]: {f.texto}" for f in falas) + "\n"
