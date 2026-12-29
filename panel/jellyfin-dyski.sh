#!/bin/sh
# Pokazuje Jellyfinowi wszystkie dyski podlaczone w /mnt, tylko do odczytu. Uruchom raz: sudo sh jellyfin-dyski.sh
# Dopisuje jedna linie do compose.yaml i uruchamia Jellyfina ponownie. Dyski podlaczone pozniej widzi juz bez tego polecenia.
set -eu
[ "$(id -u)" = 0 ] || { echo "Uruchom przez sudo."; exit 1; }
TU=$(dirname "$(readlink -f "$0")")
BAZA=$(dirname "$TU")
PLIK="$BAZA/compose.yaml"
LINIA='/mnt:/dyski:ro,rslave'
[ -f "$PLIK" ] && [ ! -L "$PLIK" ] || { echo "Nie ma pliku $PLIK."; exit 1; }
if systemctl is-active --quiet panel-akt-praca; then echo "Aktualizacja wlasnie trwa. Sprobuj, gdy sie skonczy."; exit 1; fi

kontenery() { docker compose -p media-server --project-directory "$BAZA" -f "$PLIK" "$@"; }

if grep -Fq "$LINIA" "$PLIK"; then
    echo "Jellyfin ma juz te ustawienia."
else
    ILE=$(grep -Ec '^[[:space:]]*-[[:space:]]*"?/mnt/media/?:/media(:[a-z,]+)?"?[[:space:]]*$' "$PLIK" || true)
    [ "$ILE" = 1 ] || { echo "Nie znam ukladu pliku $PLIK. Niczego nie zmieniono."; exit 1; }
    STARY=$(mktemp)
    cat "$PLIK" > "$STARY"
    # cat zamiast sed -i zachowuje wlasciciela i prawa pliku
    NOWY=$(mktemp)
    sed -E 's#^([[:space:]]*-[[:space:]]*)"?/mnt/media/?:/media(:[a-z,]+)?"?[[:space:]]*$#&\n\1'"$LINIA"'#' "$STARY" > "$NOWY"
    cat "$NOWY" > "$PLIK"
    rm -f "$NOWY"
    if ! kontenery config -q; then
        cat "$STARY" > "$PLIK"
        echo "Nowe ustawienia sa nieprawidlowe. Przywrocono poprzednie."
        exit 1
    fi
    if ! kontenery up -d --no-deps jellyfin; then
        cat "$STARY" > "$PLIK"
        kontenery up -d --no-deps jellyfin || true
        echo "Jellyfin nie uruchomil sie z nowymi ustawieniami. Przywrocono poprzednie."
        exit 1
    fi
    rm -f "$STARY"
fi
# aktualizacje z panelu uzywaja zatwierdzonej kopii compose.yaml, wiec trzeba ja odswiezyc
[ ! -x /usr/local/sbin/panel-akt ] || sh "$TU/akt-instaluj.sh"
echo "GOTOWE. Wroc do zakladki Foldery i tagi w panelu."
