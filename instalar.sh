#!/usr/bin/env bash
# Instala o Notes AI no Linux. Precisa do uv (https://docs.astral.sh/uv/).
# Uso: ./instalar.sh [--sem-atalho]
set -euo pipefail
cd "$(dirname "$0")"
APP="$(pwd)"

uv venv .venv -p 3.12
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python -m notes_ai.baixar_modelos small

if [[ "${1:-}" != "--sem-atalho" ]]; then
  # Atalho no menu de aplicativos e na área de trabalho, com a logo
  ATALHO="[Desktop Entry]
Type=Application
Name=Notes AI
Comment=Bloco de notas para reuniões
Exec=$APP/.venv/bin/python -m notes_ai
Path=$APP
Icon=$APP/notes_ai/static/logo.png
Terminal=false
Categories=Office;"
  mkdir -p ~/.local/share/applications
  echo "$ATALHO" > ~/.local/share/applications/notes-ai.desktop
  DESK="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
  if [[ -d "$DESK" ]]; then
    echo "$ATALHO" > "$DESK/notes-ai.desktop"
    chmod +x "$DESK/notes-ai.desktop"
    gio set "$DESK/notes-ai.desktop" metadata::trusted true 2>/dev/null || true
  fi
fi

echo
echo "Pronto. Abra pelo atalho \"Notes AI\" ou com: $APP/.venv/bin/python -m notes_ai"
