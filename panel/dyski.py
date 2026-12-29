"""Disk Manager: dyski, partycje, S.M.A.R.T. i testy. Odczyt listy nie wymaga uprawnien.

Zmiany i testy wykonuje /usr/local/sbin/panel-dyski (root), instalowany przez nosniki-instaluj.sh. To on ostatecznie pilnuje,
zeby dysku systemowego i biblioteki filmow nie dalo sie sformatowac; ochrona liczona tutaj sluzy tylko do pokazania na ekranie.
"""
import json, os, re, shutil, subprocess, sys, threading, time
from bakaj.core.bledy import Blad
from narzedzia import polecenie

TU = os.path.dirname(os.path.abspath(__file__))
POMOCNIK = '/usr/local/sbin/panel-dyski'
FSTAB = '/etc/fstab'
MB = 1 << 20
KOLUMNY = 'NAME,PATH,TYPE,SIZE,FSTYPE,LABEL,UUID,PARTUUID,PARTLABEL,MOUNTPOINTS,MODEL,SERIAL,TRAN,ROTA,RM,PTTYPE,PARTTYPE,PARTTYPENAME,START,PARTN,FSSIZE,FSUSED'
SYSTEMOWE = ('/', '/boot', '/boot/firmware', '/usr', '/var', '/home', '[SWAP]')
NASZ = 'x-bakaj'  # znacznik wierszy dopisanych do fstab przez panel, ten sam co w nosniki-root.py
TYPY = ('formatuj', 'usun', 'utworz', 'dysk', 'etykieta', 'podlacz', 'odlacz')
BEZPIECZNE = ('etykieta', 'podlacz', 'odlacz')  # nie kasuja danych, wiec wolno je robic na chronionym dysku
TESTY = {'smart-test': 'Szybki test S.M.A.R.T.', 'skan': 'Skan powierzchni', 'predkosc': 'Test prędkości'}
# Numery atrybutow, ktorych znaczenie jest wspolne dla wiekszosci producentow. Reszta zostaje pod nazwa z dysku.
ATRYBUTY = {1: 'Błędy odczytu (wskaźnik)', 3: 'Czas rozpędzania', 4: 'Uruchomienia silnika', 5: 'Realokowane sektory', 7: 'Błędy pozycjonowania (wskaźnik)',
            9: 'Czas pracy (godziny)', 10: 'Ponowne rozpędzania', 12: 'Cykle zasilania', 187: 'Błędy nie do naprawienia', 188: 'Przekroczenia czasu poleceń',
            190: 'Temperatura obudowy', 192: 'Nagłe wyłączenia', 193: 'Cykle parkowania głowic', 194: 'Temperatura', 197: 'Sektory oczekujące', 198: 'Sektory nie do odczytania',
            199: 'Błędy transmisji (kabel)', 241: 'Zapisane dane', 242: 'Odczytane dane'}
GROZNE = (5, 187, 197, 198)  # wartosc powyzej zera oznacza uszkodzone miejsca na dysku
blok = threading.Lock()
praca = {}  # ostatnia albo trwajaca operacja, pokazywana na ekranie
proces = None
pamiec = {}  # sciezka i numer dysku: (kiedy, wynik S.M.A.R.T.)


# ---------- lista ----------
def z_fstab():
    try:
        with open(FSTAB, encoding='utf-8') as f:
            return [l.split()[0].replace('"', '') for l in f if l.strip() and not l.lstrip().startswith('#')]
    except OSError:
        return []


def nasze():
    try:
        with open(FSTAB, encoding='utf-8') as f:
            l = [x.split() for x in f if x.strip() and not x.lstrip().startswith('#')]
    except OSError:
        return set()
    return {x[0] for x in l if len(x) > 3 and NASZ in x[3].split(',')}


def staly(x, wpisy):
    nazwy = {x['path'], *('%s=%s' % (k.upper(), x.get(k)) for k in ('uuid', 'partuuid', 'label', 'partlabel') if x.get(k))}
    return [w for w in wpisy if w in nazwy or w.startswith('/dev/') and os.path.realpath(w) == x['path']]


def ochrona(d, wpisy):
    wszystko, stos = [], [d]
    while stos:
        x = stos.pop()
        wszystko.append(x)
        stos += x.get('children') or []
    if any(m in SYSTEMOWE for x in wszystko for m in x.get('mountpoints') or []):
        return 'system'
    if any(x['type'] not in ('disk', 'part') for x in wszystko):
        return 'biblioteka'
    trafione = [w for x in wszystko for w in staly(x, wpisy)]
    return '' if not trafione else 'stale' if all(w in nasze() for w in trafione) else 'biblioteka'


def rodzaj(d):
    if d['path'].startswith('/dev/mmcblk'):
        return 'SD'
    if d['path'].startswith('/dev/nvme'):
        return 'NVMe'
    return 'USB' if d.get('tran') == 'usb' else 'HDD' if d.get('rota') else 'SSD'


def zajetosc(c):
    m = next((m for m in c.get('mountpoints') or [] if m and m.startswith('/')), '')
    if m:
        try:
            u = shutil.disk_usage(m)
            return m, u.used
        except OSError:
            pass
    return m, None


def mapa(d, wpisy=()):
    """Partycje i puste miejsca od 100 MB, w kolejnosci na dysku."""
    wynik, gdzie = [], MB
    czesci = sorted((c for c in d.get('children') or [] if c['type'] == 'part'), key=lambda c: c.get('start') or 0)
    rozszerzone = [c for c in czesci if (c.get('parttype') or '') in ('0x5', '0xf', '0x85')]

    def puste(od, do):
        od, do = -(-od // MB) * MB, do // MB * MB
        if d.get('pttype') in ('gpt', 'dos') and not rozszerzone and do - od >= 100 * MB:
            wynik.append({'wolne': True, 'start': od, 'rozmiar': do - od})
    for c in czesci:
        if c in rozszerzone:
            continue
        start = (c.get('start') or 0) * 512
        puste(gdzie, start)
        m, uzyte = zajetosc(c)
        opis, stale = str(c.get('parttypename') or ''), staly(c, wpisy)
        wynik.append({'wolne': False, 'start': start, 'rozmiar': c['size'], 'urzadzenie': c['name'], 'etykieta': c.get('label') or '', 'fs': c.get('fstype') or '',
                      'punkt': m, 'uzyte': uzyte, 'staly': bool(stale), 'nasz': bool(stale) and all(w in nasze() for w in stale), 'rozruch': 'EFI' in opis or m.startswith('/boot')})
        gdzie = max(gdzie, start + c['size'])
    puste(gdzie, d['size'] - MB)
    return wynik


def lista():
    try:
        l = json.loads(polecenie(['lsblk', '-J', '-b', '-o', KOLUMNY]))['blockdevices']
    except (ValueError, KeyError):
        raise Blad('Nie udało się odczytać listy dysków.')
    wpisy, wynik = z_fstab(), []
    for d in l:
        if d['type'] != 'disk' or not d['size'] or not re.fullmatch(r'/dev/(sd[a-z]{1,2}|nvme\d+n\d+|mmcblk\d+)', d['path']):
            continue
        nazwa = (d.get('model') or '').strip()
        r = rodzaj(d)
        wynik.append({'sciezka': d['path'], 'serial': d.get('serial') or '', 'rozmiar': d['size'], 'model': nazwa or ('Karta SD' if r == 'SD' else 'Dysk bez nazwy'), 'rodzaj': r,
                      'tabela': {'gpt': 'GPT', 'dos': 'MBR'}.get(d.get('pttype'), ''), 'ochrona': ochrona(d, wpisy), 'fs': d.get('fstype') or '', 'czesci': mapa(d, wpisy)})
    return sorted(wynik, key=lambda d: (d['ochrona'] == 'system', d['sciezka']))


def bajty(p):
    try:
        with open(p, 'rb') as f:
            return f.read(200000)
    except OSError:
        return None


def stan():
    gotowe = os.path.exists(POMOCNIK)
    return {'gotowe': gotowe, 'stary': gotowe and bajty(POMOCNIK) != bajty(os.path.join(TU, 'nosniki-root.py')),
            'polecenie': 'sudo sh ' + os.path.join(TU, 'nosniki-instaluj.sh'), 'dyski': lista(), 'praca': dict(praca)}


# ---------- pomocnik ----------
def root(d, postep=None):
    """Wysyla polecenie i zwraca ostatnia odpowiedz. Wejscie zostaje otwarte, bo jego zamkniecie przerywa skan."""
    global proces
    if not os.path.exists(POMOCNIK):
        raise Blad('Najpierw włącz Disk Managera poleceniem pokazanym na ekranie.')
    p = subprocess.Popen(['sudo', '-n', POMOCNIK], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding='utf-8')
    w = None
    if postep:
        proces = p
    try:
        p.stdin.write(json.dumps(d) + '\n')
        p.stdin.flush()
        for l in p.stdout:
            w = json.loads(l)
            if postep and 'postep' in w:
                postep(w)
    except (OSError, ValueError):
        w = None
    finally:
        if postep:
            proces = None
        try:
            p.stdin.close()
        except OSError:
            pass
        p.wait()
    if not isinstance(w, dict) or not ('ok' in w or 'blad' in w or 'smart' in w):
        raise Blad('Pomocnik dysków nie odpowiada. Uruchom polecenie włączające jeszcze raz.')
    if 'blad' in w:
        raise Blad(w['blad'])
    return w


def wybrany(d):
    x = d.get('dysk') if isinstance(d.get('dysk'), dict) else {}
    for y in lista():
        if all(y[k] == x.get(k) for k in ('sciezka', 'serial', 'rozmiar')):
            return y
    raise Blad('Tego dysku już nie ma. Odśwież listę dysków.')


def numer(d):
    return {k: d[k] for k in ('sciezka', 'serial', 'rozmiar')}


# ---------- S.M.A.R.T. ----------
def ocen(s):
    """Surowy wynik smartctl -> to, co pokazuje ekran. Bez wymyslonych procentow: procent zycia podaja tylko dyski NVMe."""
    w = {'stan': 'dobry', 'temperatura': (s.get('temperature') or {}).get('current'), 'godziny': (s.get('power_on_time') or {}).get('hours'),
         'cykle': s.get('power_cycle_count'), 'zapisane': None, 'zycie': None, 'parametry': [], 'test': None}
    for a in (s.get('ata_smart_attributes') or {}).get('table') or []:
        surowa = a.get('raw') or {}
        zle = a['id'] in GROZNE and (surowa.get('value') or 0) > 0 or bool(a.get('when_failed'))
        w['parametry'].append({'numer': a['id'], 'opis': ATRYBUTY.get(a['id'], str(a.get('name') or '').replace('_', ' ')), 'wartosc': a.get('value'), 'prog': a.get('thresh'),
                               'surowa': str(surowa.get('string') or ''), 'zle': zle})
        if a['id'] == 241 and 'LBA' in str(a.get('name')):
            w['zapisane'] = (surowa.get('value') or 0) * (s.get('logical_block_size') or 512)
    n = s.get('nvme_smart_health_information_log')
    if n:
        w['zapisane'] = (n.get('data_units_written') or 0) * 512000
        w['zycie'] = max(0, 100 - (n.get('percentage_used') or 0))
        for opis, k, zle in (('Ostrzeżenie dysku', 'critical_warning', True), ('Zużycie dysku (%)', 'percentage_used', False), ('Zapas pamięci (%)', 'available_spare', False),
                             ('Błędy zapisu i odczytu', 'media_errors', True), ('Cykle zasilania', 'power_cycles', False), ('Nagłe wyłączenia', 'unsafe_shutdowns', False)):
            if k in n:
                w['parametry'].append({'numer': None, 'opis': opis, 'wartosc': None, 'prog': None, 'surowa': str(n[k]), 'zle': bool(zle and n[k])})
    if any(p['zle'] for p in w['parametry']):
        w['stan'] = 'uwaga'
    if (s.get('smart_status') or {}).get('passed') is False:
        w['stan'] = 'zly'
    t = ((s.get('ata_smart_data') or {}).get('self_test') or {}).get('status') or {}
    if 'remaining_percent' in t:
        w['test'] = {'trwa': True, 'postep': 1 - t['remaining_percent'] / 100}
    elif (s.get('nvme_self_test_log') or {}).get('current_self_test_operation', {}).get('value'):
        w['test'] = {'trwa': True, 'postep': (s['nvme_self_test_log'].get('current_self_test_completion_percent') or 0) / 100}
    else:
        l = ((s.get('ata_smart_self_test_log') or {}).get('standard') or {}).get('table') or (s.get('nvme_self_test_log') or {}).get('table') or []
        if l:
            x = l[0].get('status') or l[0].get('self_test_result') or {}
            w['test'] = {'trwa': False, 'dobry': x['passed'] if 'passed' in x else x.get('value') == 0,
                         'godzina': (l[0].get('lifetime_hours') or l[0].get('power_on_hours'))}
    return w


def pusty(s):
    """Obudowa USB, ktora nie przepuszcza S.M.A.R.T., potrafi odpowiedziec samymi zerami. Prawdziwy dysk ma choc jedno wlaczenie, temperature albo zapas."""
    n = s.get('nvme_smart_health_information_log')
    return not s.get('ata_smart_attributes') and not any((n or {}).get(k) for k in ('power_cycles', 'power_on_hours', 'data_units_read', 'available_spare', 'temperature'))


def smart(d):
    x = wybrany(d)
    klucz = (x['sciezka'], x['serial'])
    stare = pamiec.get(klucz)
    if stare and time.monotonic() - stare[0] < 60 and d.get('swieze') is not True:
        return stare[1]
    s = root({'akcja': 'smart', 'dysk': numer(x)})['smart']
    w = ocen(s) if s and not pusty(s) else {'stan': '', 'parametry': []}
    pamiec[klucz] = (time.monotonic(), w)
    return w


# ---------- praca w tle ----------
def trwa():
    return blok.locked()


def opis_pracy():
    """Co teraz dzieje sie na dyskach, jednym zdaniem dla uzytkownika; '' gdy nic."""
    if not trwa():
        return ''
    if praca.get('typ') == 'skan':
        p, z = praca.get('postep'), praca.get('zostalo')
        return 'Trwa skan powierzchni dysku: %d%%, jeszcze około %d min.' % (p * 100, max(1, round(z / 60))) if p and z else 'Trwa skan powierzchni dysku.'
    return 'Trwa test prędkości dysku.' if praca.get('typ') == 'predkosc' else 'Trwają zmiany na dyskach w Disk Managerze.'


def w_tle(poczatek, f):
    """f(postep) dziala w osobnym watku; naraz tylko jedna praca."""
    if not blok.acquire(blocking=False):
        raise Blad('Inna operacja na dyskach jeszcze trwa.')

    def rob():
        try:
            w = f()
            praca.update(w, trwa=False, zle=False)
        except Blad as e:
            praca.update(trwa=False, zle=True, tekst=str(e))
        except Exception as e:
            print('dyski: %r' % e, file=sys.stderr, flush=True)
            praca.update(trwa=False, zle=True, tekst='Nieoczekiwany błąd: %s.' % type(e).__name__)
        finally:
            praca['koniec'] = time.time()
            pamiec.clear()
            blok.release()
    praca.clear()
    praca.update(poczatek, trwa=True, zle=False, postep=0, numer=time.time())
    threading.Thread(target=rob, name='dyski', daemon=True).start()


def testuj(d):
    typ = d.get('typ')
    if typ not in TESTY:
        raise Blad('Nieznany test.')
    x = wybrany(d)
    if typ == 'smart-test':
        w = root({'akcja': typ, 'dysk': numer(x)})
        pamiec.clear()
        return w['ok']

    def rob():
        w = root({'akcja': typ, 'dysk': numer(x)}, lambda p: praca.update(postep=p['postep'], uszkodzone=p.get('zle'), zostalo=p.get('zostalo')))
        return {'tekst': w['ok'], 'postep': None if w.get('przerwane') else 1, 'uszkodzone': w.get('zle'), 'odczyt': w.get('odczyt'), 'zapis': w.get('zapis')}
    w_tle({'typ': typ, 'dysk': x['sciezka'], 'tekst': TESTY[typ]}, rob)
    return 'Test dysku ruszył.'


def przerwij(d):
    p = proces
    if not p or praca.get('typ') not in ('skan', 'predkosc'):
        raise Blad('Nie ma czego przerwać.')
    p.stdin.close()
    return 'Przerywam test…'


def zastosuj(d, haslo):
    kolejka = d.get('kolejka')
    if not isinstance(kolejka, list) or not 1 <= len(kolejka) <= 30:
        raise Blad('Kolejka zmian jest pusta.')
    zlecenia = []
    for o in kolejka:
        if not isinstance(o, dict) or o.get('typ') not in TYPY:
            raise Blad('Nieznana czynność.')
        x = wybrany(o)
        if x['ochrona'] == 'stale' and o['typ'] not in BEZPIECZNE:
            raise Blad('Ten dysk jest podłączony na stałe. Najpierw odłącz jego partycje.')
        if x['ochrona'] == 'system' or x['ochrona'] and o['typ'] not in BEZPIECZNE:
            raise Blad('Ten dysk jest chroniony: jest na nim system albo biblioteka filmów. Nic nie zmieniono.')
        zlecenia.append((numer(x), {k: o[k] for k in ('typ', 'start', 'rozmiar', 'fs', 'etykieta', 'tabela', 'nazwa') if k in o}))
    haslo()

    def rob():
        for n, (x, op) in enumerate(zlecenia):
            praca.update(postep=n / len(zlecenia), krok=n)
            try:
                root({'akcja': 'zmien', 'dysk': x, 'op': op})
            except Blad as e:
                raise Blad('Zmiana %d z %d się nie udała. %s' % (n + 1, len(zlecenia), e))
        return {'tekst': 'Wykonano zmiany: %d.' % len(zlecenia), 'postep': 1, 'krok': len(zlecenia)}
    w_tle({'typ': 'zmiany', 'dysk': '', 'tekst': 'Zmieniam dyski…', 'ile': len(zlecenia), 'krok': 0}, rob)
    return 'Zmiany ruszyły.'


GET = {'/api/dyski': stan}
POST = {'/api/dyski-test': testuj, '/api/dyski-stop': przerwij}  # zmiany wymagaja hasla, wiec sa w trasy.py
