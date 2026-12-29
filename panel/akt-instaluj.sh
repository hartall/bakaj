#!/bin/sh
# Wlacza w panelu mediow instalowanie aktualizacji systemu, Jellyfina i qBittorrenta. Uruchom: sudo sh akt-instaluj.sh
# Uruchom ponownie po kazdej zmianie compose.yaml, zeby zatwierdzic nowy plik.
# Cofniecie: sudo sh akt-instaluj.sh usun
set -eu
[ "$(id -u)" = 0 ] || { echo "Uruchom przez sudo."; exit 1; }
TU=$(dirname "$(readlink -f "$0")")
LIB=/usr/local/lib/panel-akt
JED=/etc/systemd/system/panel-akt-wznow.service

usun() {
    systemctl disable panel-akt-wznow.service >/dev/null 2>&1 || true
    rm -f /etc/sudoers.d/panel-akt /usr/local/sbin/panel-akt "$JED" "$LIB/compose.yaml" "$LIB/pusty.env"
    rmdir "$LIB" 2>/dev/null || true
    systemctl daemon-reload
}

if systemctl is-active --quiet panel-akt-praca; then
    echo "Aktualizacja wlasnie trwa. Sprobuj, gdy sie skonczy."
    exit 1
fi
if [ "${1:-}" = usun ]; then
    usun
    echo "Usunieto. Kopie danych sprzed aktualizacji zostaly w /var/lib/panel-akt."
    exit 0
fi

install -o root -g root -m 755 "$TU/akt-root.py" /usr/local/sbin/panel-akt
install -d -o root -g root -m 755 "$LIB" /var/lib/panel-akt
install -o root -g root -m 644 "$(dirname "$TU")/compose.yaml" "$LIB/compose.yaml"
install -o root -g root -m 644 /dev/null "$LIB/pusty.env"

if ! /usr/local/sbin/panel-akt sprawdz; then
    usun
    echo "Nie wlaczono aktualizacji. Nic innego sie nie zmienilo."
    exit 1
fi

cat > "$JED" <<'KONIEC'
[Unit]
Description=Panel mediow: dokonczenie aktualizacji przerwanej zanikiem pradu
After=docker.service network-online.target
Wants=network-online.target

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/panel-akt praca dokoncz

[Install]
WantedBy=multi-user.target
KONIEC
chmod 644 "$JED"
systemctl daemon-reload
systemctl enable panel-akt-wznow.service >/dev/null 2>&1

T=$(mktemp)
echo 'hartall ALL=(root) NOPASSWD: /usr/local/sbin/panel-akt ""' > "$T"
visudo -cqf "$T"
install -o root -g root -m 440 "$T" /etc/sudoers.d/panel-akt
rm -f "$T"
echo "GOTOWE. Odswiez panel mediow."
