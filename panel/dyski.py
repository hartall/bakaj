"""Disk Manager: dyski, partycje, S.M.A.R.T. i testy. Odczyt listy nie wymaga uprawnien.

Zmiany i testy wykonuje /usr/local/sbin/panel-dyski (root), instalowany przez woluminy-instaluj.sh. To on ostatecznie pilnuje,
zeby dysku systemowego i biblioteki filmow nie dalo sie sformatowac; ochrona liczona tutaj sluzy tylko do pokazania na ekranie.
"""
import json, os, re, shutil, subprocess, sys, threading, time
from bakaj.core.bledy import Blad
from bakaj.core.sciezki import DANE
from bakaj.storage import jsony
from narzedzia import polecenie
import szyfry

TU = os.path.dirname(os.path.abspath(__file__))
POMOCNIK = '/usr/local/sbin/panel-dyski'
FSTAB = '/etc/fstab'
MB = 1 << 20
KOLUMNY = 'NAME,PATH,TYPE,SIZE,FSTYPE,LABEL,UUID,PARTUUID,PARTLABEL,MOUNTPOINTS,MODEL,SERIAL,TRAN,ROTA,RM,PTTYPE,PARTTYPE,PARTTYPENAME,START,PARTN,FSSIZE,FSUSED,RO'
SYSTEMOWE = ('/', '/boot', '/boot/firmware', '/usr', '/var', '/home', '[SWAP]')
NASZ = 'x-bakaj'  # znacznik wierszy dopisanych do fstab przez panel, ten sam co w woluminy-root.py
TYPY = ('formatuj', 'usun', 'utworz', 'dysk', 'tabela', 'rozmiar', 'etykieta', 'podlacz', 'folder', 'odlacz')
BEZPIECZNE = ('etykieta', 'podlacz', 'folder', 'odlacz')  # nie kasuja danych, wiec wolno je robic na chronionym dysku
TESTY = {'smart-test': 'Szybki test S.M.A.R.T.', 'skan': 'Skan powierzchni', 'predkosc': 'Test prędkości'}
# Numery atrybutow, ktorych znaczenie jest wspolne dla wiekszosci producentow. Reszta zostaje pod nazwa z dysku.
ATRYBUTY = {1: 'Błędy odczytu (wskaźnik)', 3: 'Czas rozpędzania', 4: 'Uruchomienia silnika', 5: 'Realokowane sektory', 7: 'Błędy pozycjonowania (wskaźnik)',
            9: 'Czas pracy (godziny)', 10: 'Ponowne rozpędzania', 12: 'Cykle zasilania', 187: 'Błędy nie do naprawienia', 188: 'Przekroczenia czasu poleceń',
            190: 'Temperatura obudowy', 192: 'Nagłe wyłączenia', 193: 'Cykle parkowania głowic', 194: 'Temperatura', 197: 'Sektory oczekujące', 198: 'Sektory nie do odczytania',
            199: 'Błędy transmisji (kabel)', 241: 'Zapisane dane', 242: 'Odczytane dane'}
DZIENNIK = os.path.join(DANE, 'dyski-dziennik.json')  # co zmieniono na dyskach i z jakim wynikiem; bez hasel, kluczy i numerow seryjnych
# Partycje, bez ktorych inny komputer moze przestac dzialac. Kasowanie pojedynczej wymaga zgody (pole 'zgoda').
ROLE = {'c12a7328-f81f-11d2-ba4b-00a0c93ec93b': 'efi', '0xef': 'efi', 'e3c9e316-0b5c-4db8-817d-f92df00215ae': 'msr', 'de94bba4-06d1-4d40-a16a-bfd50179d6ac': 'naprawa', '0x27': 'naprawa',
        '426f6f74-0000-11aa-aa11-00306543ecac': 'naprawa', '0x12': 'oem', '21686148-6449-6e6f-744e-656564454649': 'rozruch',
        '5808c8aa-7e8f-42e0-85d2-e1e90434cfb3': 'dynamiczny', 'af9b60a0-1431-4f62-bc68-3311714a69ad': 'dynamiczny', '0x42': 'dynamiczny'}
CHRONIONE = ('efi', 'msr', 'naprawa', 'oem', 'rozruch')
GROZNE = (5, 187, 197, 198)  # wartosc powyzej zera oznacza uszkodzone miejsca na dysku
blok = threading.Lock()
zapis = threading.Lock()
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
    nasze_otwarte = [szyfry.otwarty(x) for x in wszystko if szyfry.otwarty(x)]
    if any(x['type'] not in ('disk', 'part') and x not in nasze_otwarte for x in wszystko):
        return 'biblioteka'
    trafione = [w for x in wszystko for w in staly(x, wpisy)]
    if nasze_otwarte and not trafione:
        return 'otwarty'  # BitLocker odblokowany z panelu; przed zmiana panel sam go zamyka (zamknij_otwarte)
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


def opis_szyfru(x, znane):
    s = znane.get(x['path'])
    return {'rodzaj': s[0], 'pewne': s[1], 'otwarty': bool(szyfry.otwarty(x))} if s else None


def rola(c):
    return ROLE.get((c.get('parttype') or '').lower(), '')


def mapa(d, wpisy=(), znane={}):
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
        m, uzyte = zajetosc(szyfry.otwarty(c) or c)
        opis, stale = str(c.get('parttypename') or ''), staly(c, wpisy)
        wynik.append({'wolne': False, 'start': start, 'rozmiar': c['size'], 'urzadzenie': c['name'], 'etykieta': c.get('label') or '', 'fs': c.get('fstype') or '',
                      'punkt': m, 'uzyte': uzyte, 'rola': rola(c), 'numer': c.get('partn'), 'szyfr': opis_szyfru(c, znane), 'staly': bool(stale), 'nasz': bool(stale) and all(w in nasze() for w in stale), 'rozruch': 'EFI' in opis or m.startswith('/boot')})
        gdzie = max(gdzie, start + c['size'])
    puste(gdzie, d['size'] - MB)
    return wynik


def lista():
    try:
        l = json.loads(polecenie(['lsblk', '-J', '-b', '-o', KOLUMNY]))['blockdevices']
    except (ValueError, KeyError):
        raise Blad('Nie udało się odczytać listy dysków.')
    wpisy, wynik, znane = z_fstab(), [], szyfry.rozpoznaj(l)
    for d in l:
        if d['type'] != 'disk' or not d['size'] or not re.fullmatch(r'/dev/(sd[a-z]{1,2}|nvme\d+n\d+|mmcblk\d+)', d['path']):
            continue
        nazwa = (d.get('model') or '').strip()
        r = rodzaj(d)
        wynik.append({'sciezka': d['path'], 'serial': d.get('serial') or '', 'rozmiar': d['size'], 'model': nazwa or ('Karta SD' if r == 'SD' else 'Dysk bez nazwy'), 'rodzaj': r,
                      'tabela': {'gpt': 'GPT', 'dos': 'MBR'}.get(d.get('pttype'), ''), 'ochrona': ochrona(d, wpisy), 'fs': d.get('fstype') or '', 'odczyt': bool(d.get('ro')), 'czesci': mapa(d, wpisy, znane),
                      'rozszerzona': any((c.get('parttype') or '') in ('0x5', '0xf', '0x85') for c in d.get('children') or []),
                      'szyfr': opis_szyfru(d, znane), 'punkt': zajetosc(szyfry.otwarty(d) or d)[0]})
    wynik.sort(key=lambda d: (d['ochrona'] == 'system', d['sciezka']))
    for n, d in enumerate(wynik):
        d['numer'] = n
    return wynik


def bajty(p):
    try:
        with open(p, 'rb') as f:
            return f.read(200000)
    except OSError:
        return None


def stan():
    gotowe = os.path.exists(POMOCNIK)
    return {'gotowe': gotowe, 'stary': gotowe and bajty(POMOCNIK) != bajty(os.path.join(TU, 'woluminy-root.py')), 'dziennik': dziennik()[:50],
            'polecenie': 'sudo sh ' + os.path.join(TU, 'woluminy-instaluj.sh'), 'dyski': lista(), 'praca': dict(praca), 'szyfry': szyfry.stan()}


def dziennik():
    try:
        return jsony.wczytaj(DZIENNIK, [])
    except (OSError, ValueError):
        return []


def zapisz_dziennik(typ, d, op, blad='', **x):
    """Jeden wykonany krok. Nieudany zapis dziennika nie moze przerwac pracy na dysku."""
    c = next((c for c in d['czesci'] if op.get('start') is not None and c['start'] == op['start']), None)
    w = {'kiedy': int(time.time()), 'typ': typ, 'dysk': d['model'], 'numer': d['numer'], 'rozmiar': op.get('nowy') or op.get('rozmiar') or d['rozmiar'],
         'nazwa': '' if not c or c['wolne'] else c['etykieta'] or c['urzadzenie'], 'fs': op.get('fs') or '', 'blad': blad, **x}
    try:
        with zapis:
            jsony.zapisz(DZIENNIK, [w, *dziennik()][:500])
    except OSError as e:
        print('dziennik dyskow: %r' % e, file=sys.stderr, flush=True)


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
    if praca.get('typ') == 'pliki':
        return 'Trwa sprawdzanie systemu plików na dysku.'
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
    praca.update({'postep': 0, **poczatek}, trwa=True, zle=False, numer=time.time())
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


def zamknij_otwarte(n):
    """Zamyka odblokowanego BitLockera na dysku, ktory zaraz sie zmieni. Gdy ktos z niego korzysta, blad przerywa prace przed zmiana."""
    d = wybrany({'dysk': n})
    if d['ochrona'] == 'otwarty':
        for c in [dict(d, start=0), *d['czesci']]:
            if (c.get('szyfr') or {}).get('otwarty'):
                szyfry.root({'akcja': 'zablokuj', 'dysk': n, 'op': {'start': c['start'], 'rozmiar': c['rozmiar']}})


def spelnione(d, op):
    """Czy uklad dysku odczytany z systemu zgadza sie z tym, co mialo powstac."""
    t, l = op['typ'], [c for c in d['czesci'] if not c['wolne']]
    c = next((c for c in l if c['start'] == op.get('start')), None)
    if t == 'usun':
        return not c
    if t == 'tabela':
        return not l and d['tabela'] == {'gpt': 'GPT', 'dos': 'MBR'}[op['tabela']]
    if t == 'dysk':
        return len(l) == 1 and l[0]['fs'] == op['fs']
    if t in ('utworz', 'formatuj'):
        return bool(c) and c['fs'] == op['fs']
    if t == 'rozmiar':
        return bool(c) and c['rozmiar'] == op['nowy']
    if t in ('podlacz', 'folder'):
        return bool(c) and c['punkt'] == '/mnt/' + op['nazwa']
    if t == 'odlacz':
        return bool(c) and not c['staly']
    return True  # etykieta: vfat zmienia ja na wielkie litery, a bledy zglasza sam program


def potwierdz(x, op, prob=12):
    for n in range(prob):
        if spelnione(wybrany({'dysk': x}), op):
            return
        time.sleep(.5)
    raise Blad('System nie potwierdził tej zmiany. Odśwież listę dysków i sprawdź, co się zmieniło.')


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
        if x['ochrona'] == 'system' or x['ochrona'] not in ('', 'otwarty') and o['typ'] not in BEZPIECZNE:
            raise Blad('Ten dysk jest chroniony: jest na nim system albo biblioteka filmów. Nic nie zmieniono.')
        if o['typ'] in ('formatuj', 'usun', 'rozmiar') and o.get('zgoda') is not True:
            c = next((c for c in x['czesci'] if c['start'] == o.get('start')), None)
            if c and c.get('rola') in CHRONIONE:
                raise Blad('Partycja „%s” jest chroniona, bo używa jej system innego komputera. Najpierw kliknij „Zdejmij ochronę”.' % (c['etykieta'] or c['urzadzenie']))
        zlecenia.append((numer(x), {k: o[k] for k in ('typ', 'start', 'rozmiar', 'nowy', 'fs', 'etykieta', 'tabela', 'nazwa', 'jednostka', 'pelne') if k in o}))
    haslo()

    def rob():
        for n, (x, op) in enumerate(zlecenia):
            praca.update(postep=n / len(zlecenia), krok=n)
            przed = None
            try:
                if op['typ'] not in ('podlacz', 'odlacz'):
                    zamknij_otwarte(x)
                przed = wybrany({'dysk': x})
                root({'akcja': 'zmien', 'dysk': x, 'op': op})
                potwierdz(x, op)
                zapisz_dziennik(op['typ'], przed, op)
            except Blad as e:
                if przed:
                    zapisz_dziennik(op['typ'], przed, op, blad=str(e))
                raise Blad('Zmiana %d z %d się nie udała. %s' % (n + 1, len(zlecenia), e))
        return {'tekst': 'Wykonano zmiany: %d.' % len(zlecenia), 'postep': 1, 'krok': len(zlecenia)}
    w_tle({'typ': 'zmiany', 'dysk': '', 'tekst': 'Zmieniam dyski…', 'ile': len(zlecenia), 'krok': 0}, rob)
    return 'Zmiany ruszyły.'


# ---------- rozmiar, sprawdzanie plikow, skanowanie i odlaczanie ----------
def cel(d):
    return {k: d.get(k) for k in ('start', 'rozmiar')}


def zakres(d):
    if trwa():
        raise Blad('Inna operacja na dyskach jeszcze trwa.')
    w = root({'akcja': 'zakres', 'dysk': numer(wybrany(d)), 'op': cel(d)})
    return {'min': w['min'], 'max': w['max']}


def sprawdz_pliki(d, haslo):
    x, napraw = wybrany(d), d.get('napraw') is True
    if napraw:
        haslo()

    def rob():
        typ = 'naprawa' if napraw else 'sprawdzenie'
        try:
            w = root({'akcja': 'sprawdz', 'dysk': numer(x), 'op': dict(cel(d), napraw=napraw)})
        except Blad as e:
            zapisz_dziennik(typ, x, cel(d), blad=str(e))
            raise
        zapisz_dziennik(typ, x, cel(d), wynik=w['wynik'])
        return {'tekst': {'czysty': 'Nie znaleziono błędów w systemie plików.', 'bledy': 'System plików ma błędy.', 'naprawione': 'Naprawa zakończona.',
                          'blad': 'Nie udało się sprawdzić systemu plików.'}[w['wynik']], 'postep': 1, 'wynik': w['wynik'], 'szczegoly': w['szczegoly'], 'start': d.get('start')}
    w_tle({'typ': 'pliki', 'dysk': x['sciezka'], 'tekst': 'Naprawiam system plików…' if napraw else 'Sprawdzam system plików…', 'postep': None}, rob)  # programy nie podaja postepu, wiec nie ma paska
    return 'Sprawdzanie ruszyło.'


def skanuj(d):
    pamiec.clear()
    szyfry.pamiec.update(klucz=None)
    return root({'akcja': 'skanuj'})['ok']


def wyjmij(d):
    x = wybrany(d)
    zamknij_otwarte(numer(x))
    try:
        w = root({'akcja': 'wyjmij', 'dysk': numer(x)})
    except Blad as e:
        zapisz_dziennik('wyjmij', x, {}, blad=str(e))
        raise
    zapisz_dziennik('wyjmij', x, {})
    return w['ok']


# ---------- zaszyfrowane dyski ----------
def szyfr_polecenie(akcja, d, **op):
    x = wybrany(d)
    return szyfry.root({'akcja': akcja, 'dysk': numer(x), 'op': {'start': d.get('start'), 'rozmiar': d.get('rozmiar'), **op}})


def odblokuj(d):
    w = szyfr_polecenie('odblokuj', d, klucz=szyfry.czysty_klucz(d.get('klucz')))
    return {'tekst': w['ok'], 'sciezka': w['folder']}


def zablokuj(d):
    return szyfr_polecenie('zablokuj', d)['ok']


GET = {'/api/dyski': stan}
POST = {'/api/dyski-zakres': zakres, '/api/dyski-skanuj': skanuj, '/api/dyski-wyjmij': wyjmij, '/api/szyfr-odblokuj': odblokuj, '/api/szyfr-zablokuj': zablokuj, '/api/dyski-test': testuj, '/api/dyski-stop': przerwij}  # zmiany wymagaja hasla, wiec sa w trasy.py
