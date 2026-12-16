#!/usr/bin/env bash
set -euo pipefail
if [[ $# != 1 || ! -f $1 ]]; then
    printf 'Usage : %s /chemin/MySelfieAI-Linux-amd64.deb\n' "$0" >&2
    exit 1
fi
sudo apt install "$(realpath -- "$1")"
