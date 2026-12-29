#!/bin/sh
# Wlacza w panelu mediow SMB Managera: udzialy, konta SMB i dziennik logowan. Uruchom: sudo sh udzialy-instaluj.sh
# Cofniecie: sudo sh udzialy-instaluj.sh usun
set -eu
[ "$(id -u)" = 0 ] || { echo "Uruchom przez sudo."; exit 1; }
TU=$(dirname "$(readlink -f "$0")")
SMB=/etc/samba/smb.conf
KOPIA=/etc/samba/smb.conf.przed-panelem

if [ "${1:-}" = usun ]; then
    sed -i '/^# panel mediow$/,/^include = \/etc\/samba\/panel.conf$/d' "$SMB"
    # udzialy i dostep do nich wracaja do smb.conf, zeby po usunieciu panelu nadal dzialaly
    [ ! -e /etc/samba/panel.conf ] || { echo; cat /etc/samba/panel.conf; } >> "$SMB"
    rm -f /etc/sudoers.d/panel-smb /usr/local/sbin/panel-smb /etc/samba/panel.conf
    smbcontrol all reload-config
    echo "Usunieto. Udzialy i konta SMB dzialaja dalej, ich ustawienia sa w smb.conf."
    exit 0
fi

install -o root -g root -m 755 "$TU/udzialy-root.py" /usr/local/sbin/panel-smb

T=$(mktemp)
echo 'hartall ALL=(root) NOPASSWD: /usr/local/sbin/panel-smb ""' > "$T"
visudo -cqf "$T"
install -o root -g root -m 440 "$T" /etc/sudoers.d/panel-smb
rm -f "$T"

if [ ! -e /etc/samba/panel.conf ]; then
    printf '[global]\n   log level = 0 auth_json_audit:3@/var/log/samba/log.logowania\n' > /etc/samba/panel.conf
    chmod 644 /etc/samba/panel.conf
fi
if ! grep -q '^include = /etc/samba/panel.conf$' "$SMB"; then
    PRZED=$(testparm -s 2>/dev/null | grep -c '^\[')
    cp -p "$SMB" "$KOPIA"
    printf '\n# panel mediow\n[global]\ninclude = /etc/samba/panel.conf\n' >> "$SMB"
    PO=$(testparm -s 2>/dev/null | grep -c '^\[' || true)
    if [ "$PRZED" != "$PO" ]; then
        cp -p "$KOPIA" "$SMB"
        echo "Samba nie przyjela zmiany, przywrocono poprzednia konfiguracje."
        exit 1
    fi
fi
smbcontrol all reload-config
echo '{"akcja":"stan"}' | /usr/local/sbin/panel-smb | grep -q uzytkownicy
# udzialy z smb.conf przechodza do panel.conf bez zmiany nazw, folderow i dostepu; przy bledzie pomocnik przywraca oba pliki
W=$(echo '{"akcja":"przejmij"}' | /usr/local/sbin/panel-smb)
case "$W" in *'"ok"'*) ;; *) echo "Nie udalo sie przejac udzialow, dzialaja jak dotad: $W"; exit 1;; esac
echo "GOTOWE. Odswiez panel mediow."
