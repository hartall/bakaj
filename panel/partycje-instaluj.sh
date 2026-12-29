#!/bin/sh
# Wlacza w panelu mediow Disk Managera. Uruchom: sudo sh partycje-instaluj.sh
# Instaluje brakujace programy: smartmontools (S.M.A.R.T.) oraz narzedzia do partycji i systemow plikow. Zadnego dysku nie zmienia.
# Cofniecie: sudo sh partycje-instaluj.sh usun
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
BRAK=
[ -x /usr/sbin/sfdisk ] || BRAK="$BRAK fdisk"
[ -x /usr/sbin/ntfsresize ] || BRAK="$BRAK ntfs-3g"
[ -x /usr/sbin/fsck.exfat ] || BRAK="$BRAK exfatprogs"
[ -x /usr/sbin/fsck.vfat ] || BRAK="$BRAK dosfstools"
[ -z "$BRAK" ] || apt-get -o DPkg::Lock::Timeout=120 install -y --no-install-recommends $BRAK
install -o root -g root -m 755 "$TU/partycje-root.py" /usr/local/sbin/panel-dyski

T=$(mktemp)
echo 'hartall ALL=(root) NOPASSWD: /usr/local/sbin/panel-dyski ""' > "$T"
visudo -cqf "$T"
install -o root -g root -m 440 "$T" /etc/sudoers.d/panel-dyski
rm -f "$T"

echo '{"akcja":"nic"}' | /usr/local/sbin/panel-dyski | grep -q blad
echo "GOTOWE. Odswiez Disk Managera w panelu."
