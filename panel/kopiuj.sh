#!/bin/bash
# qBittorrent po zakonczeniu pobierania: kopiuj.sh "tagi" "sciezka".
# Tylko dopisuje zadanie do kolejki; kopiowaniem zajmuje sie panel (panel.py).
umask 022
K=${KOLEJKA:-/config/kolejka}
mkdir -p "$K"
t=$(mktemp "$K/.nowe.XXXXXX") && printf '%s\0%s' "$1" "$2" > "$t" && mv -- "$t" "$K/$(date +%s)-${t##*.}"
