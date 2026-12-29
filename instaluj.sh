#!/bin/bash
# BAKAJ: instalacja na Raspberry Pi OS (64-bit, Debian 13). Uruchom jako zwykly uzytkownik, bez sudo.
#   z internetu:  curl -fsSL https://raw.githubusercontent.com/hartall/bakaj/main/instaluj.sh | bash
#   z folderu:    bash instaluj.sh
# Skrypt pobiera program, gdy nie ma go obok, i uruchamia instalator/instaluj.py, ktory o wszystko pyta.
set -euo pipefail
REPO=${BAKAJ_REPO:-hartall/bakaj}
TMP_BAKAJ=""

glowna() {
    [ "$(id -u)" != 0 ] || { echo "Uruchom bez sudo, jako zwykly uzytkownik. Instalator sam poprosi o haslo."; exit 1; }
    command -v python3 >/dev/null || { echo "Brakuje programu python3. Potrzebny jest Raspberry Pi OS (64-bit)."; exit 1; }
    ( : </dev/tty ) 2>/dev/null || { echo "Uruchom instalator w oknie terminala."; exit 1; }

    local tu=""
    if [ -n "${BASH_SOURCE[0]:-}" ] && [ -f "${BASH_SOURCE[0]}" ]; then
        tu=$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")
    fi
    if [ -z "$tu" ] || [ ! -f "$tu/instalator/instaluj.py" ]; then
        case "$REPO" in *@*) echo "Obok skryptu nie ma folderu instalator. Skopiuj caly folder BAKAJ."; exit 1;; esac
        TMP_BAKAJ=$(mktemp -d)
        trap 'rm -rf "$TMP_BAKAJ"' EXIT  # zmienna globalna: sprzatanie dziala juz po wyjsciu z funkcji
        local tmp=$TMP_BAKAJ
        echo "Pobieram BAKAJ z github.com/$REPO"
        curl -fL --retry 3 --proto '=https' -o "$tmp/bakaj.tar.gz" "https://codeload.github.com/$REPO/tar.gz/refs/heads/main"
        mkdir "$tmp/bakaj"
        tar -xzf "$tmp/bakaj.tar.gz" -C "$tmp/bakaj" --strip-components=1
        tu=$tmp/bakaj
    fi
    python3 "$tu/instalator/instaluj.py" "$@" </dev/tty
}

glowna "$@"  # calosc w funkcji, zeby przerwane pobieranie nie wykonalo polowy skryptu
