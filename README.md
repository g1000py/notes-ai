<img src="notes_ai/static/logo.png" width="96" alt="Notes AI">

# Notes AI

Bloco de notas discreto para reuniões. Visualmente não tem nada de IA: a IA só entra quando o usuário clica em **Organizar**.

- **Notas**: editor visual com negrito, itálico, riscado, título, subtítulo, listas e separador (barra de ferramentas ou atalhos: Ctrl+B/I, Ctrl+1/2, ou digitar `## `, `- `, `1. `, `---`). Salva sozinho, em Markdown.
- **Busca** (☰): procura em notas, atas, rascunho e transcrição, sem ligar para acento, com filtro por período.
- **Aparência**: botão ☾/☀ no canto da barra de abas.
- **Resultado editável**: a ata pode ser corrigida à mão. O app avisa antes de sobrescrever uma ata editada.
- **Importar áudio** (⤒ ou arrastar o arquivo): mp3, m4a, áudio do WhatsApp etc.
- **Rascunho**: perguntas rápidas (sigla, termo). A resposta aparece em cinza, numa linha. Procura primeiro no glossário local e só depois pergunta à IA. O que a IA responde vai para o glossário.
- **Gravar**: grava o microfone em `audio.wav`.
- **Organizar**, em duas etapas:
  1. *Rápida*: ata feita só das anotações, em ~20 s.
  2. *Completa*: transcrição local (Whisper) separada por voz (sherpa-onnx), seguida da ata com o áudio. Roda em segundo plano.
- **Quem é quem**: ouvir um trecho de cada falante e dar nome. A IA sugere os nomes pelo contexto. Se a separação dividir uma pessoa em duas vozes, "é a mesma que…" junta as duas (dar o mesmo nome também junta).
- **Finalizar** (opcional): depois de revisar, envia a ata para uma pasta compartilhada (ex.: uma pasta do Google Drive para computador, lida pelo RAG ou pelo projeto do ChatGPT). Detalhes em "Finalizar e compartilhar".
- **Apagar**: o 🗑 de cada anotação na lista ☰ manda ela para a **Lixeira** (`notes-ai/.lixeira/`), de onde dá para recuperar. "Esvaziar lixeira" apaga de vez, com áudio e tudo. O que já foi finalizado no Drive não é tocado.
- **Ajustes (⚙)**: perfil com editor visual, qual IA responde (com botão Testar), pasta das anotações (com opção de levar as existentes), pasta do Finalizar, qualidade da transcrição, nome da janela e o tour.
- **Tour**: ao abrir, o app pergunta se a pessoa quer um tour rápido. Dá para marcar "não perguntar mais" e religar nos Ajustes.
- **Ctrl+Espaço** alterna entre Notas e Rascunho.

## Como funciona

Tudo roda local: um servidor em `127.0.0.1:8765` (FastAPI) mais uma janela nativa (pywebview/WebView2 no Windows; no Linux abre o Edge/Chrome em modo app).

A IA usa o CLI que já está logado na conta do usuário, então não precisa de API paga:

| motor | comando | conta | testado |
|---|---|---|---|
| `codex` (padrão) | `codex exec` em modo só-leitura | ChatGPT Plus | sim (rascunho ~7 s, ata rápida ~20 s) |
| `claude` | `claude -p` | Claude | sim (rascunho ~3,5 s, ata rápida ~30 s) |
| `gemini` | `gemini -p` | Google | não |

Na hora de organizar, o motor roda **dentro da pasta do projeto do Codex** que o usuário já usa (`pasta_projeto`), então enxerga o `AGENTS.md` e o RAG de lá. O Rascunho roda numa pasta vazia, para ser rápido.

### Onde ficam os arquivos

```
<pasta_projeto>/notes-ai/
  glossario.md
  2026-12-23_143000/
    meta.json  notas.md  rascunho.md  audio.wav
    transcricao.md  ata_rapida.md  ata.md
```

- Configuração: `%APPDATA%\NotesAI\config.json` (Linux: `~/.config/notes-ai/config.json`)
- `nome_janela` no config muda o nome que aparece na janela e na barra de tarefas. Para discrição total, use algo neutro como `"Notas"`.
- Perfil (quem é o usuário, siglas, tom): `perfil.md` na mesma pasta, também editável pela engrenagem do app. Os campos do dia a dia do `config.json` (motor, pastas, nome da janela, modelo do Whisper, tour) também mudam por lá.
- Modelos locais: subpasta `modelos/`, que pode ser copiada num pendrive.

## Plataformas

| | situação |
|---|---|
| Linux | funcionando (desenvolvido e testado aqui) |
| Windows 11 | testado em VM (24/12): instalação, atalho, janela nativa, importação de áudio e transcrição ok |
| Android | próximo passo |

## Instalar com um agente de IA (o jeito fácil)

Abra o agente que você já usa (Codex, Claude Code, Gemini CLI...) **na pasta do seu projeto de trabalho** e mande:

> Instala o Notes AI: https://github.com/g1000py/notes-ai

O agente lê as instruções do repositório (`AGENTS.md`; Claude e Gemini chegam lá por `CLAUDE.md` e `GEMINI.md`) e faz o resto. Ele confere a máquina, faz algumas perguntas e instala:

- conectar o app a esta pasta?
- qual IA vai responder? (só oferece as que já estão logadas)
- ícone na área de trabalho?
- nome na janela: "Notes AI" ou algo discreto como "Notas"?
- montar o contexto do projeto (pessoas, siglas, assuntos) a partir dos arquivos da pasta?

Depois, para atualizar, é só pedir **"sincroniza"** ao mesmo agente.

## Instalar no Windows (manual)

1. Instalar o [Git](https://git-scm.com/download/win), o [uv](https://docs.astral.sh/uv/) e o Node.js.
2. `npm i -g @openai/codex`, depois `codex` uma vez para fazer login com a conta do ChatGPT (o login é o usuário quem faz).
3. Baixar o app e instalar:
   ```bat
   git clone https://github.com/g1000py/notes-ai.git
   cd notes-ai
   instalar.bat
   ```
   O instalador cria o atalho **Notes AI** na área de trabalho.
4. Em ⚙ Ajustes, apontar a pasta das anotações para a pasta do projeto do Codex (ou editar `pasta_projeto` em `%APPDATA%\NotesAI\config.json`).
5. Configurações > Privacidade > Microfone: liberar "aplicativos da área de trabalho".

## Finalizar e compartilhar (opcional)

Desligado por padrão. Para ligar, escolha a pasta em ⚙ Ajustes (ou aponte `pasta_publicacao` no `config.json`) para uma pasta que já sincroniza sozinha (Google Drive para computador, OneDrive, Dropbox...):

```json
"pasta_publicacao": "G:\\Meu Drive\\Projeto\\atas",
"publicar_notas": false,
"publicar_transcricao": false
```

- Aparece o botão **Finalizar** no Resultado. Ele pede confirmação dizendo o que vai e o que fica no computador.
- Vai só a ata, com um cabeçalho (título, assunto, data, revisão, id), no arquivo `AAAA-MM-DD_titulo_revN.md`. Anotações e transcrição só vão se o config pedir. Áudio e rascunho nunca vão.
- **Nada é sobrescrito.** Mudou a ata e finalizou de novo: vira uma versão nova (`rev2`), e a anterior continua lá. Clicar de novo sem mudar nada não cria arquivo repetido.
- O arquivo aparece de uma vez (gravação temporária e depois renomeia), então a sincronização nunca pega um arquivo pela metade.
- **Quem sobe para a nuvem é o programa da pasta, não o Notes AI.** Por isso o app mostra "finalizada", e não "sincronizada". Funciona sem internet: o Drive envia quando a conexão voltar.

## Problemas

Em **?** > **Relatar problema** (ou na engrenagem), o app monta um relatório com a versão, o computador e o fim do log, pronto para copiar e mandar. Ele não inclui anotações, perguntas nem transcrições.

- Log: `%APPDATA%\NotesAI\logs\notes-ai.log` (gira em 3 arquivos de 1 MB).

## Atualizar

Quem mantém publica a versão nova no GitHub. No computador do usuário, basta rodar **`atualizar.bat`**. Anotações, perfil e ajustes ficam fora da pasta do app e não são afetados.

Se algum arquivo do app tiver sido alterado naquela máquina (por exemplo, pelo Codex), o `atualizar.bat` para e avisa, para não perder a mudança. Integrações devem seguir o `AGENTS.md`.

## Instalar no Linux (manual)

```bash
git clone https://github.com/g1000py/notes-ai.git ~/.local/share/notes-ai/app
cd ~/.local/share/notes-ai/app && ./instalar.sh        # --sem-atalho para não criar ícone
```

## Desenvolvimento (Linux)

```bash
uv venv .venv -p 3.12 && uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python -m notes_ai.baixar_modelos small
.venv/bin/python -m notes_ai
```

## Medições (notebook Intel 13ª ger., 12 threads, sem GPU, 23/12/2026)

- Rascunho via `codex exec` (esforço low): ~7 s.
- Ata rápida: ~20 s.
- Transcrição + diarização (Whisper `small`): ~0,7x a duração do áudio, ou seja, 1 h de reunião leva ~40 min. O `large-v3-turbo` levou ~0,95x.
- VM Windows 11 com 2 threads e 4 GB: transcrição a ~2,6x a duração do áudio (bem mais lenta que o notebook de referência, como esperado).
- Diarização testada só em áudio sintético com 3 vozes: acertou 9 de 9 falas depois do ajuste de fronteira. Falta validar com vozes reais e microfone de notebook.
