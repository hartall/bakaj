"""Godzina codziennego nadawania nazw: wpis codziennie.py w crontabie uzytkownika."""
import os, re, subprocess, threading
from bakaj.core.bledy import Blad
from bakaj.core.sciezki import PANEL

CRONTAB = ['crontab']
CRON_CMD = '/usr/bin/python3 %s/codziennie.py >/dev/null 2>>%s/codziennie.log' % (PANEL, PANEL)
CRON_RE = re.compile(r'^(#?)\s*(\d+) (\d+) \* \* \* .*codziennie\.py')
blok = threading.Lock()


def _wiersze():
    w = subprocess.run(CRONTAB + ['-l'], capture_output=True, text=True, env=dict(os.environ, LC_ALL='C'))
    if w.returncode and 'no crontab' not in w.stderr:
        raise Blad('Nie udało się odczytać harmonogramu.')
    return w.stdout.splitlines() if not w.returncode else []


def odczytaj():
    for l in _wiersze():
        m = CRON_RE.match(l)
        if m:
            return {'wlaczony': not m[1], 'godzina': '%02d:%02d' % (int(m[3]), int(m[2]))}
    return {'wlaczony': False, 'godzina': '04:00'}


def zapisz(h):
    m = re.fullmatch(r'([01]\d|2[0-3]):([0-5]\d)', str(h.get('godzina', '')))
    if not m:
        raise Blad('Podaj prawidłową godzinę.')
    with blok:
        linie = [l for l in _wiersze() if not CRON_RE.match(l)]
        linie.append('%s%d %d * * * %s' % ('' if h.get('wlaczony') is True else '#', int(m[2]), int(m[1]), CRON_CMD))
        w = subprocess.run(CRONTAB + ['-'], input='\n'.join(linie) + '\n', capture_output=True, text=True)
        if w.returncode:
            raise Blad('Nie udało się zapisać harmonogramu.')
    return 'Zapisano harmonogram.'
