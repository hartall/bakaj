#!/bin/sh
# Wlacza w panelu mediow zapis polecen z terminala i sprawdzanie serwerow DHCP. Uruchom: sudo sh siec-instaluj.sh
# Cofniecie: sudo sh siec-instaluj.sh usun
set -eu
[ "$(id -u)" = 0 ] || { echo "Uruchom przez sudo."; exit 1; }
TU=$(dirname "$(readlink -f "$0")")
RC=/etc/bash.bashrc
LIB=/usr/local/lib/panel-siec

if [ "${1:-}" = usun ]; then
    sed -i '/^# panel mediow: polecenia$/,/^# panel mediow: koniec$/d' "$RC"
    rm -f /etc/sudoers.d/panel-siec /usr/local/sbin/panel-siec "$LIB/komendy.sh"
    rmdir "$LIB" 2>/dev/null || true
    echo "Usunieto. Zapisane wczesniej polecenia znikna z dziennika systemu z czasem."
    exit 0
fi

bash -n "$TU/siec-komendy.sh"
install -o root -g root -m 755 "$TU/siec-root.py" /usr/local/sbin/panel-siec
install -d -o root -g root -m 755 "$LIB"
install -o root -g root -m 644 "$TU/siec-komendy.sh" "$LIB/komendy.sh"

T=$(mktemp)
echo 'hartall ALL=(root) NOPASSWD: /usr/local/sbin/panel-siec dhcp' > "$T"
visudo -cqf "$T"
install -o root -g root -m 440 "$T" /etc/sudoers.d/panel-siec
rm -f "$T"

if ! grep -q '^# panel mediow: polecenia$' "$RC"; then
    cp -p "$RC" "$RC.przed-panelem"
    printf '\n# panel mediow: polecenia\n[ -r %s/komendy.sh ] && . %s/komendy.sh\n# panel mediow: koniec\n' "$LIB" "$LIB" >> "$RC"
fi
/usr/local/sbin/panel-siec dhcp | grep -q serwery
echo "GOTOWE. Polecenia beda zapisywane w terminalach otwartych od teraz. Odswiez panel mediow."
