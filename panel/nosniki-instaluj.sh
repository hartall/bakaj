#!/bin/sh
# Wlacza w panelu mediow Disk Managera. Uruchom: sudo sh nosniki-instaluj.sh
# Instaluje smartmontools (odczyt S.M.A.R.T.), jesli go nie ma. Zadnego dysku nie zmienia.
# Cofniecie: sudo sh nosniki-instaluj.sh usun
set -eu
[ "$(id -u)" = 0 ] || { echo "Uruchom przez sudo."; exit 1; }
TU=$(dirname "$(readlink -f "$0")")

if [ "${1:-}" = usun ]; then
    rm -f /etc/sudoers.d/panel-dyski /usr/local/sbin/panel-dyski
    echo "Usunieto. Program smartmontools zostal; mozna go odinstalowac: sudo apt remove smartmontools"
    exit 0
fi

if ! command -v smartctl >/dev/null; then
    apt-get -o DPkg::Lock::Timeout=120 install -y --no-install-recommends smartmontools
    # panel sam czyta stan dyskow, staly nadzorca nie jest potrzebny
    systemctl disable --now smartmontools.service >/dev/null 2>&1 || true
fi
install -o root -g root -m 755 "$TU/nosniki-root.py" /usr/local/sbin/panel-dyski

T=$(mktemp)
echo 'hartall ALL=(root) NOPASSWD: /usr/local/sbin/panel-dyski ""' > "$T"
visudo -cqf "$T"
install -o root -g root -m 440 "$T" /etc/sudoers.d/panel-dyski
rm -f "$T"

echo '{"akcja":"nic"}' | /usr/local/sbin/panel-dyski | grep -q blad
echo "GOTOWE. Odswiez Disk Managera w panelu."
