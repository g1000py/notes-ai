"""Gravação do microfone direto para WAV (16 kHz mono), gravando em disco aos poucos
para não perder nada se o app fechar no meio."""
from __future__ import annotations

import sys
import threading
import time
import wave
from pathlib import Path

import numpy as np

TAXA = 16000
BLOCO = TAXA // 2  # 0,5 s


class Gravador:
    def __init__(self) -> None:
        self._thread: threading.Thread | None = None
        self._parar = threading.Event()
        self.rid: str | None = None
        self.inicio = 0.0
        self.erro: str | None = None
        self.nivel = 0.0

    @property
    def gravando(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def segundos(self) -> int:
        return int(time.time() - self.inicio) if self.gravando else 0

    def iniciar(self, rid: str, destino: Path) -> None:
        if self.gravando:
            raise RuntimeError("já está gravando")
        self.rid, self.erro, self.inicio = rid, None, time.time()
        self._parar.clear()
        self._thread = threading.Thread(target=self._loop, args=(destino,), daemon=True)
        self._thread.start()

    def parar(self) -> None:
        self._parar.set()
        if self._thread:
            self._thread.join(timeout=5)

    def _loop(self, destino: Path) -> None:
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.ole32.CoInitializeEx(None, 0)  # COM por thread no Windows
        try:
            import soundcard as sc
            mic = sc.default_microphone()
            # Se já existe áudio (gravou, parou e voltou a gravar), continua no mesmo arquivo.
            anterior = b""
            if destino.exists():
                with wave.open(str(destino), "rb") as w:
                    anterior = w.readframes(w.getnframes())
            with wave.open(str(destino), "wb") as w, mic.recorder(samplerate=TAXA, channels=1, blocksize=1024) as rec:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(TAXA)
                w.writeframes(anterior)
                while not self._parar.is_set():
                    dados = rec.record(numframes=BLOCO)
                    mono = dados[:, 0] if dados.ndim > 1 else dados
                    self.nivel = float(np.sqrt(np.mean(mono ** 2))) if mono.size else 0.0
                    w.writeframes((np.clip(mono, -1, 1) * 32767).astype("<i2").tobytes())
        except Exception as e:  # noqa: BLE001 - qualquer falha vira aviso na tela
            self.erro = f"{type(e).__name__}: {e}"


gravador = Gravador()
