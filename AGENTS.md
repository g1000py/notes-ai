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

## Regra importante para integrações

Este repositório é atualizado de fora: `atualizar.bat` faz `git pull` e **se recusa a rodar se algum arquivo do app foi alterado nesta máquina**.

Por isso, antes de editar código:

1. Prefira integrar **sem mexer no app**:
   - ajuste de comportamento: `config.json` e `perfil.md`;
   - contexto: `AGENTS.md` e os arquivos do projeto do Codex que a pasta `pasta_projeto` aponta. O "Organizar" roda o Codex lá dentro, em modo só-leitura.
2. Se precisar mudar código, faça num **branch** (`git switch -c integracao-x`) e mande para quem mantém o repositório incorporar. Não edite direto no `main`.
3. Nunca coloque chaves, senhas ou dados de reunião no repositório.

## Testar

```bash
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python -m notes_ai          # abre o app
.venv/bin/python -m notes_ai.motores "diga oi"   # testa o motor de IA
```
