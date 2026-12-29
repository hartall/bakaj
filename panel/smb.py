"""SMB Manager: udzialy, uzytkownicy i logowania SMB dla panelu. Odczyt udzialow nie wymaga uprawnien.

Zmiany wykonuje /usr/local/sbin/panel-smb (root), instalowany przez udzialy-instaluj.sh. To on sprawdza wszystkie dane.
"""
import datetime, json, os, re, shutil, socket, subprocess
import dyski, siec
from narzedzia import linie, polecenie
from bakaj.core.bledy import Blad

POMOCNIK = '/usr/local/sbin/panel-smb'
LOG_AUTH = '/var/log/samba/log.logowania'
LOG_SMBD = '/var/log/samba/log.smbd'
TU = os.path.dirname(os.path.abspath(__file__))
BAZA_SD = os.path.expanduser('~/udostepnione')  # ta sama co w udzialy-root.py
POLA = {'dodaj': ('nazwa', 'haslo', 'rola'), 'haslo': ('nazwa', 'haslo'), 'usun': ('nazwa',), 'restart': (), 'udzial-usun': ('nazwa',),
        'udzial': ('stary', 'nazwa', 'komentarz', 'dysk', 'folder', 'gosc', 'ukryty', 'kosz', 'tylko_odczyt', 'maska_plikow', 'maska_folderow', 'dostep')}
POWODY = {'NT_STATUS_WRONG_PASSWORD': 'złe hasło', 'NT_STATUS_NO_SUCH_USER': 'nie ma takiego użytkownika',
          'NT_STATUS_ACCOUNT_DISABLED': 'konto wyłączone', 'NT_STATUS_ACCOUNT_LOCKED_OUT': 'konto zablokowane'}


def udzialy(tekst):
    """Wynik testparm -s -> [(nazwa, {opcja: wartosc})]"""
    wynik, u = [], None
    for l in tekst.splitlines():
        m = re.fullmatch(r'\[(.+)\]', l.strip())
        if m:
            u = None if m[1].lower() in ('global', 'printers', 'print$', 'homes') else {}
            if u is not None:
                wynik.append((m[1], u))
        elif u is not None and '=' in l:
            k, v = (x.strip() for x in l.split('=', 1))
            u[k] = v
    return wynik


def lista(x, k):
    return x.get(k, '').replace(',', ' ').split()


def tak(x, k, domyslnie=False):
    return x[k].lower() in ('yes', 'true', '1') if k in x else domyslnie


def opis_udzialu(n, x, punkty, konta):
    sciezka, ukryty = x.get('path', ''), not tak(x, 'browseable', True)
    dysk = next((p for p in sorted(punkty, key=len, reverse=True) if sciezka == p or sciezka.startswith(p + '/')), '')
    kto, tylko, zapis = lista(x, 'valid users'), lista(x, 'read list'), lista(x, 'write list')
    odczyt = tak(x, 'read only', True)

    def poziom(k):
        if kto and k not in kto:
            return ''
        return 'zapis' if k in zapis or not (odczyt and zapis) and k not in tylko else 'odczyt'  # przy „tylko do odczytu dla wszystkich” ekran i tak pokazuje odczyt
    return {'nazwa': n, 'etykieta': x.get('comment', ''), 'sciezka': sciezka, 'cel': dysk, 'folder': sciezka[len(dysk) + 1:] or '/' if dysk else '', 'jest': os.path.isdir(sciezka),
            'ukryty': ukryty, 'gosc': tak(x, 'guest ok'), 'kosz': 'recycle' in lista(x, 'vfs objects'), 'tylko_odczyt': odczyt and not zapis,
            'maska_plikow': x.get('create mask', '0744'), 'maska_folderow': x.get('directory mask', '0755'), 'wszyscy': not kto, 'dostep': {k: poziom(k) for k in konta}}


def foldery(p):
    try:
        with os.scandir(p) as l:
            return sorted(e.name for e in l if e.name[0] not in '.#@' and e.is_dir(follow_symlinks=False) and e.name != 'lost+found')[:200]
    except OSError:
        return []


def miejsca():
    """Podlaczone dyski, na ktorych mozna udostepniac foldery. Na karcie systemowej tylko w jednym folderze."""
    wynik = []
    for d in dyski.lista():
        for c in d['czesci']:
            if c.get('szyfr'):  # BitLocker otwarty na chwile i tylko do odczytu
                continue
            m = c.get('punkt') or ''
            if m != '/' and not re.match(r'/(mnt|media|srv)/', m):
                continue
            try:
                u = shutil.disk_usage(m)
            except OSError:
                continue
            baza = BAZA_SD if m == '/' else m
            wynik.append({'cel': baza, 'model': d['model'], 'fs': c['fs'], 'wolne': u.free, 'rozmiar': u.total, 'folder': foldery(baza)})  # klucze z listy POMIN w jezyk.py
    return wynik


def root(d):
    if not os.path.exists(POMOCNIK):
        raise Blad('Najpierw włącz SMB Managera poleceniem pokazanym w panelu.')
    try:
        r = subprocess.run(['sudo', '-n', POMOCNIK], input=json.dumps(d), capture_output=True, text=True, timeout=40)
        w = json.loads(r.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        raise Blad('Pomocnik SMB nie odpowiada. Uruchom instalator jeszcze raz.')
    if 'blad' in w:
        raise Blad(w['blad'])
    return w


def wersja():
    m = re.search(r'Version (\d+\.\d+(?:\.\d+)?)', polecenie(['smbd', '--version']))
    return m[1] if m else ''


def stan():
    tekst, gotowe = polecenie(['testparm', '-s']), os.path.exists(POMOCNIK)
    w = {'nazwa': socket.gethostname(), 'gotowe': gotowe, 'stary': gotowe and dyski.bajty(POMOCNIK) != dyski.bajty(os.path.join(TU, 'udzialy-root.py')), 'blad': '',
         'wersja': wersja(), 'dziala': polecenie(['systemctl', 'is-active', 'smbd']).strip() == 'active',
         'adresy': [{'ip': a.split('/')[0], 'typ': k['typ']} for k in siec.karty() for a in k['adresy']],
         'uzytkownicy': [], 'sesje': [], 'dyski': miejsca(), 'plik': tekst.strip(), 'instalator': 'sudo sh ' + os.path.join(TU, 'udzialy-instaluj.sh')}
    if gotowe:
        try:
            w.update(root({'akcja': 'stan'}))
        except Blad as e:
            w['blad'] = str(e)
    punkty, konta = [d['cel'] for d in w['dyski']], [u['nazwa'] for u in w['uzytkownicy']]
    w['udzialy'] = [opis_udzialu(n, x, punkty, konta) for n, x in udzialy(tekst)]
    return w


def zmien(d):
    a = d.get('akcja')
    if a not in POLA:
        raise Blad('Nieznana czynność.')
    return root({'akcja': a, **{k: d.get(k) for k in POLA[a]}})['ok']


def logi():
    wynik = []
    for l in linie(LOG_AUTH + '.old', 10000) + linie(LOG_AUTH, 10000):
        i = l.find('{"timestamp"')
        if i < 0:
            continue
        try:
            j = json.loads(l[i:])
            a = j['Authentication']
            t = datetime.datetime.strptime(j['timestamp'], '%Y-%m-%dT%H:%M:%S.%f%z').astimezone()
        except (ValueError, KeyError, TypeError):
            continue
        ip = re.sub(r'^ipv[46]:|:\d+$', '', str(a.get('remoteAddress') or ''))
        kto = a.get('mappedAccount') or a.get('clientAccount') or 'nieznany'
        st = str(a.get('status'))
        ok = st == 'NT_STATUS_OK'
        klucz = (kto, ip, st)
        # jedno podlaczenie Windows to zwykle kilka logowan naraz
        if wynik and wynik[-1]['klucz'] == klucz and (t - wynik[-1]['t']).total_seconds() < 60:
            continue
        host = a.get('workstation')
        wynik.append({'klucz': klucz, 't': t, 'czas': t.strftime('%Y-%m-%d %H:%M:%S'), 'zrodlo': 'smb', 'zle': not ok,
                      'tekst': '%s: %s z %s%s%s' % ('Logowanie' if ok else 'NIEUDANE logowanie', kto, ip,
                                                    ' (%s)' % host.strip('\\') if host else '',
                                                    '' if ok else ', ' + POWODY.get(st, st))})
    for w in wynik:
        del w['klucz'], w['t']
    czas = ''
    for l in linie(LOG_SMBD, 10000):
        m = re.match(r'\[(\d{4})/(\d\d)/(\d\d) (\d\d:\d\d:\d\d)', l)
        if m:
            czas = '%s-%s-%s %s' % m.groups()
        m = re.search(r'Denied connection from (\S+)', l)
        if m:
            wynik.append({'czas': czas, 'zrodlo': 'smb', 'zle': True, 'tekst': 'Odrzucone połączenie, adres spoza listy dozwolonych: ' + m[1]})
    return wynik[-4000:]
