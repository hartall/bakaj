#!/bin/sh
# Wlacza w panelu mediow rozpoznawanie zaszyfrowanych dyskow i odblokowanie BitLockera. Uruchom: sudo sh szyfr-instaluj.sh
# Instaluje cryptsetup i ntfs-3g, jesli ich nie ma. Zadnego dysku nie zmienia.
# Cofniecie: sudo sh szyfr-instaluj.sh usun
set -eu
[ "$(id -u)" = 0 ] || { echo "Uruchom przez sudo."; exit 1; }
TU=$(dirname "$(readlink -f "$0")")

if [ "${1:-}" = usun ]; then
    rm -f /etc/sudoers.d/panel-szyfr /usr/local/sbin/panel-szyfr
    echo "Usunieto. Programy cryptsetup i ntfs-3g zostaly."
    exit 0
fi

BRAK=
[ -x /usr/sbin/cryptsetup ] || [ -x /sbin/cryptsetup ] || BRAK=cryptsetup-bin
command -v ntfs-3g >/dev/null || BRAK="$BRAK ntfs-3g"
[ -z "$BRAK" ] || apt-get -o DPkg::Lock::Timeout=120 install -y --no-install-recommends $BRAK
install -o root -g root -m 755 "$TU/szyfr-root.py" /usr/local/sbin/panel-szyfr

T=$(mktemp)
echo 'hartall ALL=(root) NOPASSWD: /usr/local/sbin/panel-szyfr ""' > "$T"
visudo -cqf "$T"
install -o root -g root -m 440 "$T" /etc/sudoers.d/panel-szyfr
rm -f "$T"

echo '{"akcja":"nic"}' | /usr/local/sbin/panel-szyfr | grep -q blad
echo "GOTOWE. Odswiez Disk Managera w panelu."
