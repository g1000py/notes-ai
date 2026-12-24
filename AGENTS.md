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
   - ajuste de comportamento: `config.json` e `perfil.md`;
   - contexto: `AGENTS.md` e os arquivos do projeto do Codex que a pasta `pasta_projeto` aponta. O "Organizar" roda o Codex lá dentro, em modo só-leitura.
2. Se precisar mudar código, faça num **branch** (`git switch -c integracao-x`) e mande para quem mantém o repositório incorporar. Não edite direto no `main`.
3. Nunca coloque chaves, senhas ou dados de reunião no repositório.

## Sincronizar (quando o usuário pedir "sincroniza")

Objetivo: trazer a versão nova do GitHub, manter as integrações locais e deixar o app ajustado a esta máquina. Siga na ordem e relate o resultado no fim.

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
7. **Contato de suporte.** Confira `email_suporte` e `whatsapp_suporte` no `config.json`.
   - Se algum estiver vazio, **avise no relatório final**, em destaque: *"Falta configurar o contato de suporte (WhatsApp e e-mail de quem cuida do app). Sem isso, o botão Relatar problema só oferece Copiar."*
   - Se o usuário passar os dados na conversa, preencha (`whatsapp_suporte`: só números, com DDI e DDD, ex. `5511999999999`).
   - Esses dados ficam só no `config.json`, nunca no repositório.
8. **Verificar**:
   - `.venv\Scripts\python.exe -c "import notes_ai.servidor"` precisa rodar sem erro;
   - `.venv\Scripts\python.exe -m notes_ai.motores "diga oi em uma palavra"` precisa responder;
   - abra o app (`abrir.bat`) e confira se a janela aparece.
9. **Conferir o log** (`%APPDATA%\NotesAI\logs\notes-ai.log`): erros recentes que a versão nova possa ter corrigido ou causado.
10. **Relatar** em poucas linhas: versão nova (`git log -1 --oneline`), o que mudou, se as integrações continuam, o que foi ajustado no `config.json` (incluindo a pasta do projeto), o aviso de contato de suporte se faltar, e qualquer problema.

## Testar

```bash
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python -m notes_ai          # abre o app
.venv/bin/python -m notes_ai.motores "diga oi"   # testa o motor de IA
```
