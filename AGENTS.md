# Notes AI: guia para agentes (Codex, Claude etc.)

Bloco de notas discreto para reuniões, com IA só sob comando. Leia o `README.md` para o uso.

## Estrutura

- `notes_ai/servidor.py`: API local (FastAPI, 127.0.0.1:8765) e as etapas de "Organizar".
- `notes_ai/motores.py`: chamada da IA por CLI (`codex exec`, `claude -p`, `gemini -p`). É o ponto para trocar ou adicionar motor.
- `notes_ai/prompts.py`: todos os prompts (ata rápida, ata completa, rascunho).
- `notes_ai/transcricao.py`: Whisper local e separação de vozes (sherpa-onnx).
- `notes_ai/storage.py`: arquivos das reuniões, busca e glossário.
- `notes_ai/static/`: interface (HTML/CSS/JS puro, sem build). `editor.js` converte o editor visual de/para Markdown.

## Dados ficam fora do repositório

- Reuniões: `<pasta_projeto>/notes-ai/` (Markdown, uma pasta por reunião).
- Ajustes, perfil e modelos: `%APPDATA%\NotesAI\` (`config.json`, `perfil.md`, `modelos/`).
- Log: `%APPDATA%\NotesAI\logs\notes-ai.log`. Leia-o primeiro quando algo der errado. Ele registra tempos e erros, nunca conteúdo de reunião, e o código novo deve manter essa regra (ver `notes_ai/log.py`).

## Regra importante para integrações

Este repositório é atualizado de fora: `atualizar.bat` faz `git pull` e **se recusa a rodar se algum arquivo do app foi alterado nesta máquina**.

Por isso, antes de editar código:

1. Prefira integrar **sem mexer no app**:
   - ajuste de comportamento: `config.json` e `perfil.md` (o usuário também muda os campos principais pela tela ⚙ Ajustes; respeite o que ele escolheu lá);
   - contexto: `AGENTS.md` e os arquivos do projeto do Codex que a pasta `pasta_projeto` aponta. O "Organizar" roda o Codex lá dentro, em modo só-leitura.
2. Se precisar mudar código, faça num **branch** (`git switch -c integracao-x`) e mande para quem mantém o repositório incorporar. Não edite direto no `main`.
3. Nunca coloque chaves, senhas ou dados de reunião no repositório.

## Instalar (quando o usuário mandar este repositório e pedir para instalar)

Funciona com qualquer agente que rode comandos (Codex, Claude Code, Gemini CLI...). O usuário só manda o link do repositório e você conduz. Seja breve e não use jargão: quem usa o app não é técnico.

1. **Reconhecer a máquina**, sem perguntar nada: sistema (Windows ou Linux), núcleos, RAM, GPU NVIDIA (`nvidia-smi`), e se `git` e `uv` existem. Veja também quais CLIs de IA estão instalados e logados: `codex login status`, `claude --version`, `gemini --version`.
2. **Pré-requisitos.** Se faltar `git` ou `uv`, diga qual falta e peça permissão antes de instalar (Windows: `winget install Git.Git astral-sh.uv`; Linux: gerenciador de pacotes ou `curl -LsSf https://astral.sh/uv/install.sh | sh`). Não instale nada sem o "sim".
3. **Fazer as perguntas, todas numa mensagem só**, já com a sua recomendação em cada uma:
   - **Conectar nesta pasta?** As reuniões ficam em `<esta pasta>\notes-ai\` e o "Organizar" usa o contexto dela. Recomende "sim" se você está rodando dentro do projeto de trabalho do usuário.
   - **Qual IA responde?** Ofereça só os CLIs que estão logados nesta máquina. Recomende o que você mesmo é, se estiver na lista (`codex`, `claude` ou `gemini`).
   - **Ícone na área de trabalho?** Recomende "sim".
   - **Nome na janela:** "Notes AI" ou algo discreto como "Notas"? Explique que o nome aparece na barra de tarefas e que o app foi pensado para quem não quer que vejam que é IA.
   - **Enviar as atas finalizadas para alguma pasta?** Por exemplo, uma pasta do Google Drive que o RAG ou o projeto do ChatGPT leem. Se sim, qual pasta, e se vão também as anotações e a transcrição (recomende só a ata).
   - **Montar o contexto do projeto?** Ler os arquivos desta pasta e preparar: quem é o usuário, pessoas e siglas frequentes, assuntos. Se a pasta já tem um RAG ou um `AGENTS.md` com contexto, diga que o "Organizar" já usa isso e que este passo só complementa.
4. **Baixar e instalar**, nos locais padrão (não pergunte, só informe):
   - Windows: `git clone https://github.com/g1000py/notes-ai.git "%LOCALAPPDATA%\NotesAI\app"` e, dentro da pasta, `instalar.bat` (ou `instalar.bat --sem-atalho`).
   - Linux: `git clone https://github.com/g1000py/notes-ai.git ~/.local/share/notes-ai/app` e `./instalar.sh` (ou `./instalar.sh --sem-atalho`).
5. **Gravar as respostas** no `config.json` (Windows `%APPDATA%\NotesAI\`, Linux `~/.config/notes-ai/`; o arquivo é criado na primeira execução, ou rode `python -c "from notes_ai import config; config.carregar()"` dentro da pasta do app):
   - `pasta_projeto` = caminho absoluto da pasta escolhida (se o projeto for um repositório Git, ponha `notes-ai/` no `.gitignore` dele);
   - `motor`, `nome_janela`;
   - se quis enviar atas: `pasta_publicacao` (caminho absoluto de uma pasta que já existe e já sincroniza sozinha), `publicar_notas` e `publicar_transcricao`. Não crie um serviço próprio de envio: quem sobe os arquivos é o programa da pasta (Drive, OneDrive...);
   - `whisper_modelo` pelo hardware, com a regra do passo 5 de "Sincronizar". Se não for `small`, baixe com `python -m notes_ai.baixar_modelos <modelo>`.
6. **Contexto do projeto** (se o usuário quis): escreva um resumo curto em `perfil.md` (mesma pasta do `config.json`), seguindo o modelo que já está lá, com 5 a 12 linhas e a seção "Pessoas e siglas". Opcionalmente, adicione siglas a `<pasta_projeto>\notes-ai\glossario.md` no formato `- SIGLA: significado`. **Mostre ao usuário o que vai salvar antes de salvar.** Não copie senhas, dados pessoais sensíveis nem conteúdo confidencial; só o necessário para entender reuniões (nomes, papéis, siglas).
7. **Microfone (Windows):** lembre o usuário de liberar em Configurações > Privacidade > Microfone > "aplicativos da área de trabalho".
8. **Verificar**, igual ao passo 7 de "Sincronizar", e abra o app.
9. **Fechar** com 3 a 5 linhas: onde ficou instalado, como abrir, o básico de uso (anotar, Rascunho com Ctrl+Espaço, Organizar) e que, para atualizar depois, basta pedir "sincroniza".

Nunca faça push para este repositório e nunca envie dados do usuário para fora da máquina.

## Sincronizar (quando o usuário pedir "sincroniza")

Objetivo: trazer a versão nova do GitHub, manter as integrações locais e deixar o app ajustado a esta máquina. Siga na ordem e relate o resultado no fim.

No Linux, troque `.venv\Scripts\python.exe` por `.venv/bin/python`, `%APPDATA%\NotesAI` por `~/.config/notes-ai` e `abrir.bat` por `.venv/bin/python -m notes_ai`.

1. **Fechar o app** (senão a versão velha continua rodando): encerre o processo `pythonw.exe -m notes_ai`.
2. **Guardar o estado local**: `git status`. Se houver mudança não commitada em arquivos do app, commite no branch `integracoes` (crie se não existir) com uma mensagem clara. Nunca commite reuniões, áudio, `config.json` ou `perfil.md`.
3. **Puxar a versão nova**: `git fetch origin`.
   - Sem integrações locais: `git switch main` e `git pull --ff-only`.
   - Com integrações: no branch `integracoes`, `git rebase origin/main`. Em conflito, preserve a intenção das duas partes. Se não for possível, pare, aborte o rebase (`git rebase --abort`) e explique o conflito ao usuário.
4. **Dependências**: `uv pip install --python .venv\Scripts\python.exe -r requirements.txt`.
5. **Ajustar ao hardware.** Mexa só no `%APPDATA%\NotesAI\config.json`, nunca no código:
   - Veja processador (núcleos), RAM e se há GPU NVIDIA (`nvidia-smi`).
   - `whisper_modelo`: sem GPU, use `small` (referência: ~0,7x a duração do áudio num i5/i7 de 13ª geração, 12 threads). Com CPU bem mais forte ou se o usuário aceitar esperar mais, `large-v3-turbo` (~0,95x, erra menos nome próprio). Abaixo de 8 núcleos ou 8 GB de RAM, `base`.
   - `whisper_threads`: 0 (automático) costuma bastar. Se o PC ficar travando durante a transcrição, use núcleos − 4.
   - Modelo novo do Whisper: baixe com `.venv\Scripts\python.exe -m notes_ai.baixar_modelos <modelo>`.
   - Campos novos que a versão nova trouxer em `config.PADRAO` entram sozinhos com o valor padrão. Só ajuste se fizer sentido para esta máquina.
6. **Ligar à pasta do projeto.** O app salva as reuniões e roda o "Organizar" dentro de `pasta_projeto` (no `config.json`). Ela precisa ser **a pasta do projeto do Codex onde o usuário pediu o "sincroniza"**, a mesma que tem o contexto e o RAG dele.
   - Se `pasta_projeto` aponta para outro lugar ou para uma pasta que não existe, corrija para o caminho absoluto deste projeto.
   - Se já havia reuniões na pasta antiga (`<pasta antiga>\notes-ai\`), **mova** a subpasta `notes-ai` para o projeto novo. Não apague nada.
   - Confirme que `notes-ai/` não vai parar no Git de nenhum dos dois repositórios: se o projeto do usuário for um repositório Git, coloque `notes-ai/` no `.gitignore` dele, a menos que o usuário peça o contrário.
7. **Verificar**:
   - `.venv\Scripts\python.exe -c "import notes_ai.servidor"` precisa rodar sem erro;
   - `.venv\Scripts\python.exe -m notes_ai.motores "diga oi em uma palavra"` precisa responder;
   - abra o app (`abrir.bat`) e confira se a janela aparece.
8. **Conferir o log** (`%APPDATA%\NotesAI\logs\notes-ai.log`): erros recentes que a versão nova possa ter corrigido ou causado.
9. **Relatar** em poucas linhas: versão nova (`git log -1 --oneline`), o que mudou, se as integrações continuam, o que foi ajustado no `config.json` (incluindo a pasta do projeto) e qualquer problema.

## Testar

```bash
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python -m notes_ai          # abre o app
.venv/bin/python -m notes_ai.motores "diga oi"   # testa o motor de IA
```
