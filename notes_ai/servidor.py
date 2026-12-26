"""API local (localhost) + interface. Uma janela só fala com isto."""
from __future__ import annotations

import io
from html import escape
import json
import re
import threading
import time
import traceback
import wave
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import config, log as logmod, motores, prompts, publicar, storage, transcricao
from .log import log
from .audio import gravador

STATIC = Path(__file__).resolve().parent / "static"
app = FastAPI(title="Notes AI")
logmod.configurar()
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.middleware("http")
async def registrar_erros(request: Request, call_next):
    try:
        return await call_next(request)
    except Exception:
        log.exception("erro inesperado em %s %s", request.method, request.url.path)
        raise

_trabalhos: dict[str, dict] = {}  # rid -> {"etapa": ..., "msg": ..., "erro": ...}
_fila_pesada = threading.Lock()  # uma transcrição por vez (CPU)


def _p(rid: str) -> Path:
    try:
        return storage.pasta(rid)
    except (ValueError, FileNotFoundError):
        raise HTTPException(404, "reunião não encontrada")


@app.get("/")
def index():
    # O título da janela vem do ajuste nome_janela (pode ser algo neutro, tipo "Notas").
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    nome = config.carregar().get("nome_janela") or "Notes AI"
    return HTMLResponse(html.replace("<title>Notes AI</title>", f"<title>{escape(nome)}</title>"))


# ---------------- reuniões ----------------

class Nova(BaseModel):
    titulo: str = ""
    assunto: str = ""


@app.get("/api/reunioes")
def listar():
    return storage.listar()


@app.post("/api/reunioes")
def criar(n: Nova):
    return {"id": storage.nova(n.titulo, n.assunto)}


@app.get("/api/reunioes/{rid}")
def abrir(rid: str):
    p = _p(rid)
    return {
        "id": rid, "meta": storage.meta(rid), "notas": storage.ler(rid, "notas.md"),
        "rascunho": storage.rascunho(rid), "ata_rapida": storage.ler(rid, "ata_rapida.md"),
        "ata": storage.ler(rid, "ata.md"), "transcricao": storage.ler(rid, "transcricao.md"),
        "tem_audio": (p / "audio.wav").exists(), "trabalho": _trabalhos.get(rid),
        "publicacao": publicar.estado(rid),
    }


class Texto(BaseModel):
    texto: str


@app.put("/api/reunioes/{rid}/notas")
def salvar_notas(rid: str, t: Texto):
    _p(rid)
    storage.escrever(rid, "notas.md", t.texto)
    return {"ok": True}


class Ata(BaseModel):
    vista: str  # rapida | completa
    texto: str


@app.put("/api/reunioes/{rid}/ata")
def salvar_ata(rid: str, a: Ata):
    """Ele pode corrigir a ata à mão. Marcamos como editada para não sobrescrever sem perguntar."""
    _p(rid)
    if a.vista == "rapida":
        storage.escrever(rid, "ata_rapida.md", a.texto.rstrip() + "\n")
        storage.salvar_meta(rid, rapida_editada=True)
    elif a.vista == "completa":
        storage.escrever(rid, "ata.md", a.texto.rstrip() + "\n")
        storage.salvar_meta(rid, ata_editada=True)
    else:
        raise HTTPException(400, "vista inválida")
    return {"ok": True}


@app.post("/api/reunioes/{rid}/notas-beacon")
async def salvar_notas_ao_fechar(rid: str, request: Request):
    """Salvamento de última hora quando a janela fecha com edição pendente."""
    _p(rid)
    storage.escrever(rid, "notas.md", (await request.body()).decode("utf-8"))
    return {"ok": True}


@app.put("/api/reunioes/{rid}/meta")
def salvar_meta(rid: str, n: Nova):
    _p(rid)
    return storage.salvar_meta(rid, titulo=n.titulo or "Sem título", assunto=n.assunto)


@app.get("/api/busca")
def buscar(q: str = "", de: str = "", ate: str = ""):
    return storage.buscar(q, de, ate)


@app.get("/api/assuntos")
def assuntos():
    return sorted({i["assunto"] for i in storage.listar() if i["assunto"]})


# ---------------- rascunho ----------------

class Pergunta(BaseModel):
    pergunta: str


@app.post("/api/reunioes/{rid}/rascunho")
def perguntar(rid: str, q: Pergunta):
    _p(rid)
    pergunta = q.pergunta.strip()
    if not pergunta:
        raise HTTPException(400, "vazio")
    resposta = storage.buscar_glossario(pergunta)
    if resposta is not None:
        log.info("rascunho: resposta do glossário")
    else:
        cfg = config.carregar()
        try:
            resposta = motores.perguntar(prompts.rascunho(pergunta, rid), esforco=cfg["esforco_rascunho"],
                                         usar_projeto=False, timeout=90, etapa="rascunho")
        except motores.ErroMotor as e:
            raise HTTPException(502, str(e))
        resposta = " ".join(resposta.split())
        storage.add_glossario(pergunta, resposta)
    return {"itens": storage.add_rascunho(rid, pergunta, resposta)}


# ---------------- lixeira ----------------

@app.delete("/api/reunioes/{rid}")
def apagar(rid: str):
    _p(rid)
    if gravador.gravando and gravador.rid == rid:
        raise HTTPException(409, "pare a gravação antes de apagar")
    if _trabalhos.get(rid, {}).get("etapa") not in (None, "pronto"):
        raise HTTPException(409, "espere o Organizar terminar antes de apagar")
    try:
        storage.apagar(rid)
    except OSError as e:  # Windows: algum arquivo aberto (ex.: trecho de áudio tocando)
        log.error("apagar falhou: errno %s", e.errno)
        raise HTTPException(409, "não consegui mover para a lixeira agora. Tente de novo em instantes")
    _trabalhos.pop(rid, None)
    log.info("reunião movida para a lixeira")
    return {"ok": True}


@app.get("/api/lixeira")
def ver_lixeira():
    return storage.listar_lixeira()


@app.post("/api/lixeira/{lid}/restaurar")
def restaurar(lid: str):
    try:
        rid = storage.restaurar(lid)
    except FileNotFoundError:
        raise HTTPException(404, "não está na lixeira")
    except FileExistsError:
        raise HTTPException(409, "já existe uma reunião com esse nome")
    log.info("reunião restaurada da lixeira")
    return {"id": rid}


@app.delete("/api/lixeira")
def esvaziar():
    try:
        n = storage.esvaziar_lixeira()
    except OSError as e:
        log.error("esvaziar lixeira falhou: errno %s", e.errno)
        raise HTTPException(409, "não consegui esvaziar tudo. Feche o que estiver aberto e tente de novo")
    log.info("lixeira esvaziada: %d reuniões", n)
    return {"apagadas": n}


# ---------------- gravação ----------------

@app.post("/api/reunioes/{rid}/gravar")
def gravar(rid: str):
    p = _p(rid)
    if gravador.gravando:
        raise HTTPException(409, "já está gravando")
    gravador.iniciar(rid, p / "audio.wav")
    storage.salvar_meta(rid, status="gravando")
    log.info("gravação iniciada")
    return {"ok": True}


@app.post("/api/parar")
def parar():
    rid = gravador.rid
    seg = gravador.segundos()
    gravador.parar()
    if gravador.erro:
        log.error("gravação com erro: %s", gravador.erro)
    log.info("gravação parada após %ds", seg)
    if rid:
        storage.salvar_meta(rid, status="gravada")
    return {"ok": True, "erro": gravador.erro}


@app.post("/api/reunioes/{rid}/audio")
async def importar_audio(rid: str, arquivo: UploadFile = File(...)):
    """Importa um áudio pronto (mp3, m4a, ogg do WhatsApp, wav...) e converte para o formato interno."""
    p = _p(rid)
    if gravador.gravando and gravador.rid == rid:
        raise HTTPException(409, "pare a gravação antes de importar")
    sufixo = Path(arquivo.filename or "audio").suffix.lower() or ".bin"
    tmp = p / f"importado{sufixo}"
    with tmp.open("wb") as f:
        while bloco := await arquivo.read(1 << 20):
            f.write(bloco)

    def converter() -> float:
        import numpy as np
        from faster_whisper.audio import decode_audio
        amostras = decode_audio(str(tmp), sampling_rate=16000)
        with wave.open(str(p / "audio.wav"), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
            w.writeframes((np.clip(amostras, -1, 1) * 32767).astype("<i2").tobytes())
        return len(amostras) / 16000

    try:
        duracao = await run_in_threadpool(converter)
    except Exception as e:  # noqa: BLE001
        log.error("importação falhou (%s, %d bytes): %s", sufixo, tmp.stat().st_size if tmp.exists() else -1, e)
        raise HTTPException(400, f"não consegui ler esse áudio ({type(e).__name__})")
    finally:
        tmp.unlink(missing_ok=True)
    storage.salvar_meta(rid, status="gravada", audio_importado=arquivo.filename)
    log.info("áudio importado: %s, %ds", sufixo, round(duracao))
    return {"ok": True, "segundos": round(duracao)}


@app.get("/api/status")
def status():
    return {"gravando": gravador.gravando, "rid": gravador.rid, "segundos": gravador.segundos(),
            "nivel": round(gravador.nivel, 4), "erro": gravador.erro,
            "trabalhos": {k: v for k, v in _trabalhos.items() if v.get("etapa") not in (None, "pronto")}}


# ---------------- organizar ----------------

def _sep_falantes(texto: str) -> tuple[str, dict]:
    if "<<<FALANTES>>>" not in texto:
        return texto.strip(), {}
    ata, resto = texto.rsplit("<<<FALANTES>>>", 1)
    try:
        sug = json.loads(resto.strip().splitlines()[0])
    except (json.JSONDecodeError, IndexError):
        sug = {}
    return ata.strip(), {k: v for k, v in sug.items() if isinstance(v, str) and v.strip()}


def _aplicar_nomes(texto: str, nomes: dict[str, str]) -> str:
    # do maior número para o menor, para "Falante 1" não pegar "Falante 12"
    for rot in sorted(nomes, key=lambda r: -len(r)):
        if nomes[rot].strip():
            texto = texto.replace(rot, nomes[rot].strip())
    return texto


def _regerar_com_nomes(rid: str) -> None:
    m = storage.meta(rid)
    nomes = m.get("falantes", {})
    falas = [transcricao.Fala(**f) for f in json.loads(storage.ler(rid, "transcricao.json", "[]"))]
    if falas:
        storage.escrever(rid, "transcricao.md", transcricao.para_markdown(falas, nomes))
    # Ata editada à mão: troca os rótulos no texto dele, sem voltar à versão da IA.
    base = storage.ler(rid, "ata.md") if m.get("ata_editada") else storage.ler(rid, "ata_bruta.md")
    if base:
        storage.escrever(rid, "ata.md", _aplicar_nomes(base, nomes))


def _organizar(rid: str) -> None:
    cfg = config.carregar()
    t = _trabalhos[rid]
    try:
        t.update(etapa="rapida", msg="organizando anotações")
        log.info("organizar: início (notas %d chars)", len(storage.ler(rid, "notas.md")))
        # Se a IA falhar (sem login, sem internet), segue para o áudio: a transcrição é local
        # e não pode se perder por causa disso.
        erro_ia = None
        try:
            texto = motores.perguntar(prompts.ata_rapida(rid), esforco=cfg["esforco_organizar"],
                                      usar_projeto=cfg["usar_contexto_projeto"], etapa="ata rápida")
            storage.escrever(rid, "ata_rapida.md", texto.strip() + "\n")
            storage.salvar_meta(rid, rapida_editada=False)
        except motores.ErroMotor as e:
            erro_ia = str(e)

        wav = storage.pasta(rid) / "audio.wav"
        gravando_esta = gravador.gravando and gravador.rid == rid
        if not wav.exists() or gravando_esta:
            t.update(etapa="pronto", erro=erro_ia,
                     msg="versão completa quando parar de gravar" if gravando_esta else "")
            return

        with _fila_pesada:
            js = storage.pasta(rid) / "transcricao.json"
            if not js.exists() or js.stat().st_mtime < wav.stat().st_mtime:
                t.update(etapa="audio", msg="preparando áudio")
                notas = storage.ler(rid, "notas.md")
                dur = wav.stat().st_size / 32000
                t0 = time.time()
                falas = transcricao.processar(
                    wav, storage.termos_glossario(), transcricao.contar_presentes(notas),
                    progresso=lambda m: t.update(msg=m))
                gasto = time.time() - t0
                log.info("transcrição: áudio %ds em %ds (%.2fx), whisper %s, %d falantes, %d trechos",
                         dur, gasto, gasto / max(dur, 1), cfg["whisper_modelo"],
                         len({f.falante for f in falas}), len(falas))
                storage.escrever(rid, "transcricao.json",
                                 json.dumps([f.__dict__ for f in falas], ensure_ascii=False, indent=1))
                storage.salvar_meta(rid, falantes={})
            falas = [transcricao.Fala(**f) for f in json.loads(storage.ler(rid, "transcricao.json", "[]"))]

        if not falas:
            t.update(etapa="pronto", erro=erro_ia, msg="áudio sem fala reconhecível")
            return
        storage.escrever(rid, "transcricao.md", transcricao.para_markdown(falas))
        if erro_ia:  # sem IA não dá para montar a ata, mas a transcrição já está salva
            storage.salvar_meta(rid, status="transcrita")
            t.update(etapa="pronto", erro=f"{erro_ia.rstrip('.')}. A transcrição foi feita e está salva.", msg="")
            return
        rotulos = sorted({f.falante for f in falas}, key=lambda r: (len(r), r))
        t.update(etapa="completa", msg="montando ata completa")
        texto = motores.perguntar(prompts.ata_completa(rid, transcricao.para_markdown(falas), rotulos),
                                  esforco=cfg["esforco_completa"], usar_projeto=cfg["usar_contexto_projeto"],
                                  etapa="ata completa")
        ata, sugestoes = _sep_falantes(texto)
        storage.escrever(rid, "ata_bruta.md", ata + "\n")
        m = storage.salvar_meta(rid, sugestoes=sugestoes, status="organizada", ata_editada=False)
        storage.escrever(rid, "ata.md", _aplicar_nomes(ata, m.get("falantes", {})) + "\n")
        _regerar_com_nomes(rid)
        t.update(etapa="pronto", msg="")
    except Exception as e:  # noqa: BLE001
        traceback.print_exc()
        log.exception("organizar falhou na etapa %s", t.get("etapa"))
        t.update(etapa="pronto", erro=str(e) or type(e).__name__, msg="")


@app.post("/api/reunioes/{rid}/organizar")
def organizar(rid: str):
    _p(rid)
    if _trabalhos.get(rid, {}).get("etapa") not in (None, "pronto"):
        return {"ok": True, "ja_rodando": True}
    _trabalhos[rid] = {"etapa": "fila", "msg": "começando", "erro": None}
    threading.Thread(target=_organizar, args=(rid,), daemon=True).start()
    return {"ok": True}


# ---------------- falantes ----------------

@app.get("/api/reunioes/{rid}/falantes")
def falantes(rid: str):
    _p(rid)
    falas = [transcricao.Fala(**f) for f in json.loads(storage.ler(rid, "transcricao.json", "[]"))]
    m = storage.meta(rid)
    total = sum(f.fim - f.inicio for f in falas) or 1
    por: dict[str, dict] = {}
    for f in falas:
        d = por.setdefault(f.falante, {"falante": f.falante, "tempo": 0.0, "exemplo": "", "_maior": 0.0})
        d["tempo"] += f.fim - f.inicio
        if f.fim - f.inicio > d["_maior"] and len(f.texto) > 15:
            d.update(_maior=f.fim - f.inicio, exemplo=f.texto[:140])
    saida = []
    for d in sorted(por.values(), key=lambda x: (len(x["falante"]), x["falante"])):
        saida.append({"falante": d["falante"], "pct": round(100 * d["tempo"] / total), "exemplo": d["exemplo"],
                      "nome": m.get("falantes", {}).get(d["falante"], ""),
                      "sugestao": m.get("sugestoes", {}).get(d["falante"], "")})
    return saida


@app.get("/api/reunioes/{rid}/trecho/{falante}")
def trecho(rid: str, falante: str):
    p = _p(rid)
    falas = [f for f in json.loads(storage.ler(rid, "transcricao.json", "[]")) if f["falante"] == falante]
    if not falas or not (p / "audio.wav").exists():
        raise HTTPException(404)
    f = max(falas, key=lambda x: x["fim"] - x["inicio"])
    ini, fim = f["inicio"], min(f["fim"], f["inicio"] + 7)
    with wave.open(str(p / "audio.wav"), "rb") as w:
        w.setpos(int(ini * 16000))
        dados = w.readframes(int((fim - ini) * 16000))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as o:
        o.setnchannels(1); o.setsampwidth(2); o.setframerate(16000); o.writeframes(dados)
    return Response(buf.getvalue(), media_type="audio/wav")


def _num(rotulo: str) -> int:
    m = re.search(r"(\d+)$", rotulo)
    return int(m.group(1)) if m else 10**6


def _juntar(rid: str, de: str, para: str) -> None:
    """A separação de vozes às vezes divide uma pessoa em duas. Junta 'de' em 'para'."""
    falas = [transcricao.Fala(**f) for f in json.loads(storage.ler(rid, "transcricao.json", "[]"))]
    juntas: list[transcricao.Fala] = []
    for f in falas:
        if f.falante == de:
            f.falante = para
        if juntas and juntas[-1].falante == f.falante:  # falas seguidas da mesma pessoa viram uma
            juntas[-1].texto = f"{juntas[-1].texto} {f.texto}".strip()
            juntas[-1].fim = f.fim
        else:
            juntas.append(f)
    storage.escrever(rid, "transcricao.json", json.dumps([f.__dict__ for f in juntas], ensure_ascii=False, indent=1))

    padrao = re.compile(rf"\b{re.escape(de)}(?!\d)")
    for nome in ("ata_bruta.md", "ata.md"):
        txt = storage.ler(rid, nome)
        if txt:
            storage.escrever(rid, nome, padrao.sub(para, txt))

    m = storage.meta(rid)
    for chave in ("falantes", "sugestoes"):
        d = dict(m.get(chave, {}))
        if de in d:
            d.setdefault(para, d[de])  # se só o que sumiu tinha nome, o nome passa adiante
            del d[de]
        m[chave] = d
    storage.salvar_meta(rid, falantes=m["falantes"], sugestoes=m["sugestoes"])
    log.info("falantes juntados (%d trechos restantes)", len(juntas))


class Juntar(BaseModel):
    de: str
    para: str


@app.post("/api/reunioes/{rid}/juntar")
def juntar(rid: str, j: Juntar):
    _p(rid)
    if j.de == j.para:
        raise HTTPException(400, "escolha outra pessoa")
    _juntar(rid, j.de, j.para)
    _regerar_com_nomes(rid)
    return {"ok": True}


@app.put("/api/reunioes/{rid}/falantes")
def nomear(rid: str, nomes: dict[str, str]):
    _p(rid)
    nomes = {k: v.strip() for k, v in nomes.items() if v.strip()}
    # Mesmo nome em dois falantes = é a mesma pessoa: junta no de menor número.
    por_nome: dict[str, str] = {}
    for rot in sorted(nomes, key=_num):
        chave = nomes[rot].casefold()
        if chave in por_nome:
            _juntar(rid, rot, por_nome[chave])
        else:
            por_nome[chave] = rot
    storage.salvar_meta(rid, falantes={rot: nomes[rot] for rot in por_nome.values()})
    _regerar_com_nomes(rid)
    return {"ok": True}


# ---------------- finalizar ----------------

@app.post("/api/reunioes/{rid}/finalizar")
def finalizar(rid: str):
    _p(rid)
    try:
        r = publicar.finalizar(rid)
    except publicar.ErroPublicacao as e:
        log.error("finalizar falhou: %s", e.codigo)
        raise HTTPException(400, str(e))
    return {**r, "publicacao": publicar.estado(rid)}


# ---------------- diagnóstico ----------------

class ErroJs(BaseModel):
    msg: str


@app.post("/api/log")
def erro_interface(e: ErroJs):
    log.error("interface: %s", e.msg[:800])
    return {"ok": True}


@app.get("/api/relatorio")
def relatorio():
    return {"texto": logmod.relatorio()}


# ---------------- ajustes ----------------

# ---------------- ajustes ----------------

MOTORES = {"codex": "ChatGPT (codex)", "claude": "Claude", "gemini": "Gemini"}
NOMES_WHISPER = {"tiny": "Mínima", "base": "Leve (PC fraco)", "small": "Normal (mais rápida)",
                 "medium": "Boa (lenta)", "large-v3-turbo": "Melhor (mais lenta)", "large-v3": "Máxima (muito lenta)"}


def _perfil_para_tela(txt: str) -> str:
    # Comentários HTML (<!-- -->) do modelo antigo viram itálico: o editor visual não os esconde.
    return re.sub(r"<!--\s*(.*?)\s*-->", lambda m: f"*{m.group(1)}*" if m.group(1) else "", txt)


@app.get("/api/perfil")
def ler_perfil():
    return {"texto": _perfil_para_tela(config.perfil_path().read_text(encoding="utf-8")), "config": config.carregar()}


@app.put("/api/perfil")
def salvar_perfil(t: Texto):
    config.perfil_path().write_text(t.texto, encoding="utf-8")
    return {"ok": True}


@app.get("/api/ajustes")
def ler_ajustes():
    import shutil
    cfg = config.carregar()
    return {
        "motor": cfg["motor"], "pasta_projeto": cfg["pasta_projeto"], "pasta_publicacao": cfg["pasta_publicacao"],
        "publicar_notas": cfg["publicar_notas"], "publicar_transcricao": cfg["publicar_transcricao"],
        "nome_janela": cfg["nome_janela"], "whisper_modelo": cfg["whisper_modelo"],
        "tutorial_ao_abrir": cfg["tutorial_ao_abrir"],
        "motores": [{"id": k, "nome": v, "instalado": bool(shutil.which(k))} for k, v in MOTORES.items()],
        "whispers": [{"id": w, "nome": NOMES_WHISPER.get(w, w)} for w in config.whisper_baixados()],
        "escolher_pasta": _janela() is not None,
        "perfil": _perfil_para_tela(config.perfil_path().read_text(encoding="utf-8")),
    }


class Ajustes(BaseModel):
    motor: str | None = None
    pasta_projeto: str | None = None
    levar_anotacoes: bool = True
    pasta_publicacao: str | None = None
    publicar_notas: bool | None = None
    publicar_transcricao: bool | None = None
    nome_janela: str | None = None
    whisper_modelo: str | None = None
    tutorial_ao_abrir: bool | None = None
    perfil: str | None = None


def _pasta_valida(bruto: str, nome: str) -> Path:
    p = Path(bruto.strip().strip('"')).expanduser()
    if not p.is_absolute() or not p.is_dir():
        raise HTTPException(400, f"{nome}: essa pasta não existe. Confira o caminho ou use Escolher…")
    return p


@app.put("/api/ajustes")
def salvar_ajustes(a: Ajustes):
    cfg = config.carregar()
    novo, aviso = {}, ""
    if a.motor is not None:
        if a.motor not in MOTORES:
            raise HTTPException(400, "IA desconhecida")
        novo["motor"] = a.motor
    if a.whisper_modelo is not None:
        if a.whisper_modelo not in config.whisper_baixados():
            raise HTTPException(400, "esse modelo de transcrição não está baixado")
        novo["whisper_modelo"] = a.whisper_modelo
    if a.nome_janela is not None:
        novo["nome_janela"] = a.nome_janela.strip()[:40] or "Notes AI"
    for campo in ("publicar_notas", "publicar_transcricao", "tutorial_ao_abrir"):
        if getattr(a, campo) is not None:
            novo[campo] = getattr(a, campo)
    if a.pasta_publicacao is not None:
        novo["pasta_publicacao"] = str(_pasta_valida(a.pasta_publicacao, "Pasta de envio")) if a.pasta_publicacao.strip() else ""

    if a.pasta_projeto is not None and a.pasta_projeto.strip():
        destino = _pasta_valida(a.pasta_projeto, "Pasta das anotações")
        atual = Path(cfg["pasta_projeto"]).expanduser()
        if destino.resolve() != atual.resolve():
            if gravador.gravando or any(t.get("etapa") not in (None, "pronto") for t in _trabalhos.values()):
                raise HTTPException(409, "espere a gravação ou o Organizar terminar antes de trocar a pasta")
            velha, nova = atual / "notes-ai", destino / "notes-ai"
            if a.levar_anotacoes and velha.is_dir():
                if nova.exists() and any(nova.iterdir()):
                    aviso = ("A pasta nova já tinha anotações, então as da pasta antiga não foram movidas "
                             "(continuam lá, nada foi apagado).")
                else:
                    import shutil
                    if nova.exists():
                        nova.rmdir()
                    try:
                        shutil.move(str(velha), str(nova))
                    except OSError as e:
                        log.error("mover anotações falhou: errno %s", e.errno)
                        raise HTTPException(409, "não consegui mover as anotações. Feche o que estiver aberto e tente de novo")
                    aviso = "As anotações foram levadas para a pasta nova."
            novo["pasta_projeto"] = str(destino)

    if a.perfil is not None:
        config.perfil_path().write_text(a.perfil, encoding="utf-8")
    cfg.update(novo)
    config.salvar(cfg)
    log.info("ajustes salvos: %s%s", ", ".join(sorted(novo)) or "nada", ", perfil" if a.perfil is not None else "")
    return {"ok": True, "aviso": aviso}


@app.post("/api/ajustes/testar-motor")
def testar_motor(motor: str = ""):
    if motor and motor not in MOTORES:
        raise HTTPException(400, "IA desconhecida")
    try:
        r = motores.perguntar("Responda só com a palavra: ok", esforco="low", usar_projeto=False, timeout=90,
                              etapa="teste", motor=motor or None)
    except motores.ErroMotor as e:
        raise HTTPException(400, str(e))
    return {"resposta": r.strip()[:80]}


def _janela():
    """Janela do pywebview, se o app estiver rodando nela (Windows). No modo navegador, None."""
    import sys
    wv = sys.modules.get("webview")
    return wv.windows[0] if wv and getattr(wv, "windows", None) else None


@app.post("/api/escolher-pasta")
def escolher_pasta(atual: str = ""):
    import sys
    j = _janela()
    if j is None:
        raise HTTPException(501, "escolha de pasta indisponível; digite o caminho")
    wv = sys.modules["webview"]
    tipo = getattr(getattr(wv, "FileDialog", None), "FOLDER", None) or wv.FOLDER_DIALOG
    r = j.create_file_dialog(tipo, directory=atual if atual and Path(atual).is_dir() else "")
    return {"pasta": (r[0] if isinstance(r, (list, tuple)) else r) if r else ""}
