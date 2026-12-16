#!/bin/sh
set -eu
desktop=$(xdg-user-dir DESKTOP)
if [ -z "$desktop" ] || [ "$desktop" = "$HOME" ]; then
    echo 'Configurer le dossier Bureau de cette session avant de créer le raccourci.' >&2
    exit 1
fi
install -Dm755 /usr/share/applications/MySelfieAI.desktop "$desktop/MySelfieAI.desktop"
printf '%s\n' "$desktop/MySelfieAI.desktop"
