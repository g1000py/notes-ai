"""Montagem dos prompts. Uma fonte só, vale para qualquer motor."""
from __future__ import annotations

from . import config, storage

MODELO_ATA = """\
## Resumo
(2 a 4 linhas)

## Decisões
- ...

## Ações
| O quê | Quem | Prazo |
|---|---|---|

## Pendências
- ...
"""

REGRAS = """\
Regras:
- Responda só com a ata em Markdown, em português, sem preâmbulo nem comentário final.
- Não invente fatos, nomes, valores ou prazos. O que não estiver claro, marque "(definir)".
- Não use ferramentas para alterar arquivos. Pode consultar os arquivos do projeto se ajudar.
"""


def _perfil() -> str:
    return config.perfil_path().read_text(encoding="utf-8").strip()


def _contexto(rid: str) -> str:
    partes = []
    m = storage.meta(rid)
    if m.get("assunto"):
        partes.append(f"Assunto: {m['assunto']}")
    for data, ata in storage.anteriores_do_assunto(rid):
        partes.append(f"--- Ata anterior ({data}) ---\n{ata}")
    return "\n\n".join(partes)


def ata_rapida(rid: str) -> str:
    notas = storage.ler(rid, "notas.md").strip() or "(sem anotações)"
    return f"""Você organiza anotações de reunião em ata para a pessoa descrita abaixo.

# Perfil
{_perfil()}

# Contexto
{_contexto(rid) or "(nenhum)"}

# Anotações feitas durante a reunião
{notas}

# Formato
{MODELO_ATA}
{REGRAS}"""


def ata_completa(rid: str, transcricao: str, falantes: list[str]) -> str:
    notas = storage.ler(rid, "notas.md").strip() or "(sem anotações)"
    lista = ", ".join(falantes)
    return f"""Você organiza uma reunião em ata para a pessoa descrita abaixo, usando as anotações dela e a transcrição do áudio.
A transcrição foi separada por voz automaticamente ({lista}); a separação pode ter erros. A transcrição automática também erra nomes próprios: confie nas anotações para nomes, siglas e valores.

# Perfil
{_perfil()}

# Contexto
{_contexto(rid) or "(nenhum)"}

# Anotações feitas durante a reunião
{notas}

# Transcrição
{transcricao}

# Formato
{MODELO_ATA}
Na ata, quando souber quem falou algo, use o rótulo do falante (ex.: "Falante 2").

Depois da ata, numa última linha separada, escreva exatamente:
<<<FALANTES>>> seguido de um JSON com o palpite de nome para cada falante, só quando houver pista clara (alguém chamado pelo nome, a anotação ligar a pessoa à fala). Quem fez as anotações também está na reunião: se um falante assume em primeira pessoa algo que as anotações tratam como tarefa de quem anotou, sugira "Eu" para ele. Exemplo: <<<FALANTES>>> {{"Falante 2": "João"}}. Se não houver pista, use {{}}.

{REGRAS}"""


def rascunho(pergunta: str, rid: str | None) -> str:
    assunto = storage.meta(rid).get("assunto", "") if rid else ""
    return f"""Pergunta rápida durante uma reunião{f' sobre {assunto}' if assunto else ''}. A pessoa precisa de uma resposta para seguir a conversa.
Responda em português, em UMA linha curta (no máximo ~20 palavras), sem preâmbulo, sem Markdown.
Se for sigla ou termo, dê o significado direto.

# Perfil de quem pergunta
{_perfil()}

# Pergunta
{pergunta}"""
