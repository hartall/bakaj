"""Przygotowanie dysku do pracy z BAKAJ: standardowe foldery, tagi z hotfolderami oraz biblioteki i dostep kont w Jellyfinie.

Na kazdym dysku sa te same foldery: dyskN_rodzic, dyskN_dziecko i dyskN_wspolne, a w kazdym filmy i seriale.
Numer dysku jest zapisany w nazwach folderow, wiec nie zmienia sie po przepieciu do innego portu. Glowny dysk (DYSK) ma zawsze numer 1.
Niczego nie usuwa i nie przenosi. Kazdy krok sprawdza, co juz jest, wiec mozna go bezpiecznie powtorzyc.
"""
import os, re, shutil, sys, threading, time
import codziennie, dyski
from bakaj.core.bledy import Blad
from bakaj.core.sciezki import DANE, PANEL
from bakaj.integrations import jellyfin
from bakaj.services import praca, tagi
from bakaj.storage import jsony

GRUPY, RODZAJE = ('rodzic', 'dziecko', 'wspolne'), (('filmy', 'movies'), ('seriale', 'tvshows'))
NAZWY = {('rodzic', 'filmy'): 'Filmy (Rodzic)', ('rodzic', 'seriale'): 'Seriale (Rodzic)', ('dziecko', 'filmy'): 'Filmy (Dziecko)', ('dziecko', 'seriale'): 'Seriale (Dziecko)',
         ('wspolne', 'filmy'): 'Filmy', ('wspolne', 'seriale'): 'Seriale'}
ROLE = os.path.join(DANE, 'jellyfin-role.json')  # wybor uzytkownika: identyfikator konta -> rodzic albo dziecko
SKRYPT = os.path.join(PANEL, 'jellyfin-dyski.sh')
KROKI = (('foldery', 'Foldery na dysku'), ('tagi', 'Tagi i hotfoldery'), ('biblioteki', 'Biblioteki w Jellyfin'), ('konta', 'Dostęp kont w Jellyfin'))
stan_pracy = {'trwa': False, 'dysk': '', 'kroki': [], 'blad': '', 'gotowe': False}
blok = threading.Lock()


def plan(n):
    """Szesc folderow dysku numer n."""
    return [{'grupa': g, 'rodzaj': r, 'typ': typ, 'cel': 'dysk%d_%s/%s' % (n, g, r), 'tag': 'dysk%d-%s-%s' % (n, g, r)} for g in GRUPY for r, typ in RODZAJE]


def bez(i):
    return str(i or '').replace('-', '').lower()


# ---------- dyski ----------
def numery(punkt):
    """Numery ze standardowych folderow na dysku."""
    try:
        return sorted({n for e in os.scandir(punkt) if e.is_dir(follow_symlinks=False) for n in [codziennie.numer(e.name)] if n})
    except OSError:
        return []


def wolny_numer(punkt):
    """Glowny dysk ma 1. Kolejne dostaja pierwszy numer, ktorego nie ma na zadnym dysku ani w tagach, takze odpietych dyskow."""
    if punkt == codziennie.DYSK:
        return 1
    zajete = {1, *(n for k in codziennie.korzenie() for n in numery(k)), *(codziennie.numer(t['cel']) for t in tagi.tagi().values())}
    return next(n for n in range(2, 100) if n not in zajete)


def podlaczone():
    """Dyski z danymi, bez systemowego. Dysk bez folderu ma pusty punkt."""
    wynik = []
    for d in dyski.lista():
        if d['ochrona'] == 'system':
            continue
        cz = [c for c in d['czesci'] if not c['wolne'] and not c['rozruch'] and c['fs'] not in ('', 'swap')]
        z = [c for c in cz if c['punkt'] == codziennie.DYSK or os.path.dirname(c['punkt']) == codziennie.MNT and c['punkt']]
        for c in z or [max(cz, key=lambda c: c['rozmiar'], default=None)]:
            wynik.append({'punkt': c['punkt'] if c and c in z else '', 'nazwa': c and c['etykieta'] or d['model'], 'model': d['model'], 'rozmiar': c['rozmiar'] if c else d['rozmiar'],
                          'staly': bool(c and c['staly']), 'fs': c['fs'] if c else '', 'usb': d['rodzaj'] == 'USB'})
    return sorted(wynik, key=lambda x: (x['punkt'] != codziennie.DYSK, x['punkt'] == '', x['punkt']))


# ---------- Jellyfin ----------
# Konto z taka nazwa jest zawsze kontem dziecka, niezaleznie od zapisanej roli i od tego, co przysle przegladarka.
DZIECIECE = re.compile(r'\b(dzieck|dzieci\b|child|kids?\b)', re.I)


def konta():
    """Wlaczone konta z rola. Administrator zawsze widzi wszystko, wiec jest rodzicem."""
    zapisane, wynik = jsony.wczytaj(ROLE, {}), []
    for u in jellyfin.api('GET', '/Users', timeout=8):
        p = u.get('Policy') or {}
        if not p.get('IsDisabled'):
            admin, i = p.get('IsAdministrator') is True, bez(u.get('Id'))
            stale = not admin and bool(DZIECIECE.search(u.get('Name', '')))
            wynik.append({'id': i, 'login': u.get('Name', ''), 'admin': admin, 'stale': stale, 'rola': 'rodzic' if admin or not stale and zapisane.get(i) == 'rodzic' else 'dziecko', 'p': p})
    return sorted(wynik, key=lambda k: (not k['admin'], k['login'].lower()))


def widzi(k, i):
    p, i = k['p'], bez(i)
    return i not in map(bez, p.get('BlockedMediaFolders') or []) and (p.get('EnableAllFolders') is True or i in map(bez, p.get('EnabledFolders') or []))


def dostepny(sciezka):
    """Czy Jellyfin widzi folder w swoim kontenerze."""
    try:
        jellyfin.api('POST', '/Environment/ValidatePath', {'Path': sciezka, 'IsFile': False}, timeout=8)
        return True
    except jellyfin.Brak:
        return False


def z_jellyfina():
    """(konta, biblioteki, powod). Powod mowi, czemu nie da sie ustawic Jellyfina."""
    jellyfin.jako(None)
    try:
        return konta(), jellyfin.api('GET', '/Library/VirtualFolders', timeout=8), ''
    except Blad as e:
        return [], [], 'Konto Jellyfina połączone z BAKAJ musi być administratorem.' if '(403)' in str(e) else str(e)


def grupy_biblioteki(b):
    """Standardowe grupy, ktorych foldery sa w bibliotece."""
    czesci = [c for m in b.get('Locations') or [] for c in m.split('/') if codziennie.numer(c)]
    return {c.split('_', 1)[1] for c in czesci}


def z_folderem(biblioteki, sciezka):
    return next((b for b in biblioteki if sciezka in (b.get('Locations') or [])), None)


# ---------- stan ----------
def stan():
    lista_kont, biblioteki, powod = z_jellyfina()
    znane, wynik, zajete, widziane = tagi.tagi(), [], {}, {}
    for d in podlaczone():
        p = d['punkt']
        opis = {**d, 'numer': None, 'stan': 'niepodlaczony', 'wolne': None, 'foldery': [], 'jellyfin': None}
        wynik.append(opis)
        if not p:
            continue
        try:
            opis['wolne'] = shutil.disk_usage(p).free
        except OSError:
            continue
        n = numery(p)
        opis['numer'] = n[0] if n else wolny_numer(p)
        if len(n) > 1 or n and n[0] in zajete:
            opis['stan'] = 'konflikt'
            continue
        zajete[opis['numer']] = p
        jf = codziennie.do_jellyfina(p)
        if not powod:
            try:
                widziane[p] = opis['jellyfin'] = dostepny(jf)
            except Blad as e:
                powod = str(e)
        for x in plan(opis['numer']):
            t, b = znane.get(x['tag']) or {}, z_folderem(biblioteki, jf + '/' + x['cel'])
            kto = [k['login'] for k in lista_kont if b and widzi(k, b.get('ItemId'))]
            ma = [k['login'] for k in lista_kont if k['rola'] == 'rodzic' or x['grupa'] != 'rodzic']
            opis['foldery'].append({k: x[k] for k in ('grupa', 'rodzaj', 'cel', 'tag')} | {
                'jest': os.path.isdir(os.path.join(p, x['cel'])), 'tag_jest': t.get('cel') == x['cel'], 'biblioteka': b.get('Name', '') if b else '', 'widza': kto, 'dostep': bool(b) and kto == ma})
        f = opis['foldery']
        opis['stan'] = ('gotowy' if all(x['jest'] and x['tag_jest'] and (powod or x['dostep']) for x in f) else 'braki' if n else
                        'odczyt' if not os.access(p, os.W_OK | os.X_OK) else 'nowy')
    return {'dyski': wynik, 'konta': [{k: v for k, v in x.items() if k != 'p'} for x in lista_kont], 'jellyfin': powod, 'praca': postep(),
            'polecenie': 'sudo sh ' + SKRYPT if not powod and False in widziane.values() else ''}


# ---------- przygotowanie ----------
def foldery(punkt, lista):
    nowe = 0
    for x in lista:
        for p in (os.path.join(punkt, x['cel'].split('/')[0]), os.path.join(punkt, x['cel'])):
            if os.path.islink(p) or os.path.lexists(p) and not os.path.isdir(p):
                raise Blad('Na dysku jest już „%s”, ale to nie jest zwykły folder. Zmień jego nazwę i spróbuj ponownie.' % os.path.basename(p))
            if not os.path.isdir(p):
                try:
                    os.mkdir(p)
                except OSError as e:
                    raise Blad('Nie udało się utworzyć folderu %s: %s.' % (os.path.relpath(p, punkt), e.strerror))
                nowe += 1
    return 'Utworzone: %d' % nowe if nowe else 'Wszystkie już były'


def zrob_tagi(qb, lista):
    obecne = tagi.tagi()
    brak = [x for x in lista if obecne.get(x['tag'], {}).get('cel') != x['cel']]
    if not brak:
        return 'Wszystkie już były'
    nazwy = {x['tag'].lower() for x in brak}
    # ustawienia innych tagow zostaja; tag o tej samej nazwie, ale z innym folderem, wskazuje teraz standardowy
    tagi.zapisz_tagi(qb, [dict(t, tag=n) for n, t in obecne.items() if n.lower() not in nazwy] +
                     [{'tag': x['tag'], 'cel': x['cel'], 'nazwy': x['rodzaj'] == 'filmy', 'hotfolder': True} for x in brak])
    return 'Utworzone: %d' % len(brak)


def zapisz_dostep(k, wlacz=(), wylacz=(), wszystkie=()):
    """Ustawia liste bibliotek konta. Jellyfin zastepuje caly zestaw uprawnien, wiec odsylam go w calosci."""
    p, wl, wy = k['p'], {bez(i): i for i in wlacz}, set(map(bez, wylacz))
    mam = {bez(i): i for i in (wszystkie if p.get('EnableAllFolders') is True else p.get('EnabledFolders') or [])}
    maja = {i: v for i, v in {**mam, **wl}.items() if i not in wy}
    blokady = [i for i in p.get('BlockedMediaFolders') or [] if bez(i) not in wl]
    if p.get('EnableAllFolders') is not True and set(maja) == set(mam) and len(blokady) == len(p.get('BlockedMediaFolders') or []):
        return False
    k['p'] = {**p, 'EnableAllFolders': False, 'EnabledFolders': list(maja.values()), 'BlockedMediaFolders': blokady}
    jellyfin.api('POST', '/Users/%s/Policy' % k['id'], k['p'])
    return True


def zrob_biblioteki(punkt, lista):
    """Dolacza foldery do bibliotek albo je zaklada. Zanim powstanie biblioteka rodzica, konta dzieci traca dostep do przyszlych bibliotek."""
    ludzie, biblioteki, powod = z_jellyfina()
    if powod:
        raise Blad(powod)
    dzieci, nowe = [k for k in ludzie if k['rola'] == 'dziecko'], 0
    dla_rodzica = [b.get('ItemId') for b in biblioteki if 'rodzic' in grupy_biblioteki(b)]
    for k in dzieci:
        if k['p'].get('EnableAllFolders') is True:
            zapisz_dostep(k, wylacz=dla_rodzica, wszystkie=[b.get('ItemId') for b in biblioteki])
    for x in lista:
        sciezka = codziennie.do_jellyfina(punkt) + '/' + x['cel']
        if z_folderem(biblioteki, sciezka):
            continue
        typowe = [b for b in biblioteki if b.get('CollectionType') == x['typ']]
        cel = next((b for b in typowe if grupy_biblioteki(b) == {x['grupa']}), None)
        nazwa = NAZWY[x['grupa'], x['rodzaj']]
        if not cel:  # wczesniejsza biblioteka o tej nazwie, ale tylko wspolna, ktora dzieci juz widza: nie pokazujemy im nic nowego
            cel = next((b for b in typowe if x['grupa'] == 'wspolne' and b.get('Name') == nazwa and not grupy_biblioteki(b) and all(widzi(k, b.get('ItemId')) for k in dzieci)), None)
        if cel:
            jellyfin.api('POST', '/Library/VirtualFolders/Paths', {'Name': cel['Name'], 'PathInfo': {'Path': sciezka}}, timeout=60)
            cel['Locations'] = (cel.get('Locations') or []) + [sciezka]
        else:
            if any(b.get('Name', '').lower() == nazwa.lower() for b in biblioteki):
                nazwa = '%s (%s)' % (x['rodzaj'].capitalize(), 'Wspólne') if x['grupa'] == 'wspolne' else nazwa + ' BAKAJ'
            jellyfin.api('POST', '/Library/VirtualFolders', {'LibraryOptions': {'PreferredMetadataLanguage': 'pl', 'MetadataCountryCode': 'PL', 'EnableRealtimeMonitor': True}},
                         timeout=60, name=nazwa, collectionType=x['typ'], paths=sciezka, refreshLibrary='false')
            biblioteki.append({'Name': nazwa, 'CollectionType': x['typ'], 'Locations': [sciezka]})
        nowe += 1
    for _ in range(20):  # identyfikator pojawia sie chwile po utworzeniu
        obecne = jellyfin.api('GET', '/Library/VirtualFolders')
        if all((z_folderem(obecne, codziennie.do_jellyfina(punkt) + '/' + x['cel']) or {}).get('ItemId') for x in lista):
            return 'Dołączone foldery: %d' % nowe if nowe else 'Wszystkie już były'
        time.sleep(2)
    raise Blad('Jellyfin nie przyjął folderów. Spróbuj ponownie za chwilę.')


def zrob_konta():
    ludzie, biblioteki, powod = z_jellyfina()
    if powod:
        raise Blad(powod)
    grupy = [(b.get('ItemId'), grupy_biblioteki(b)) for b in biblioteki]
    standard, tylko_rodzic = [i for i, g in grupy if g], [i for i, g in grupy if 'rodzic' in g]
    for k in ludzie:
        if k['rola'] == 'rodzic' and k['p'].get('EnableAllFolders') is not True:
            zapisz_dostep(k, wlacz=standard)
        elif k['rola'] == 'dziecko':
            zapisz_dostep(k, wlacz=[i for i in standard if i not in tylko_rodzic], wylacz=tylko_rodzic, wszystkie=[i for i, _ in grupy])
    ludzie = z_jellyfina()[0]
    if not ludzie or any(widzi(k, i) != (k['rola'] == 'rodzic' or i not in tylko_rodzic) for k in ludzie for i in standard):
        raise Blad('Jellyfin nie zapisał dostępu kont. Sprawdź je w Jellyfin: Kokpit → Użytkownicy.')
    try:
        jellyfin.api('POST', '/Library/Refresh')
    except Blad:
        pass  # Jellyfin i tak sprawdza biblioteki sam
    return ', '.join('%s: %s' % (k['login'], 'wszystko' if k['rola'] == 'rodzic' else 'dziecko i wspólne') for k in ludzie)


def postep():
    return dict(stan_pracy, kroki=[dict(k) for k in stan_pracy['kroki']])


def zapisz_role(wybor, zgoda=()):
    """zgoda: konta, dla ktorych osoba w osobnym pytaniu potwierdzila dostep do filmow dla doroslych."""
    znane = {k['id']: k for k in z_jellyfina()[0]}
    if not isinstance(wybor, dict) or any(i not in znane or r not in ('rodzic', 'dziecko') for i, r in wybor.items()):
        raise Blad('Lista kont Jellyfina zmieniła się. Odśwież stronę.')
    if any(znane[i]['admin'] and r != 'rodzic' for i, r in wybor.items()):
        raise Blad('Konto administratora zawsze widzi wszystko, więc nie może być kontem dziecka.')
    for i, r in wybor.items():
        k = znane[i]
        if r == 'rodzic' and k['stale']:
            raise Blad('Konto „%s” jest kontem dziecka, więc nie może widzieć filmów tylko dla dorosłych.' % k['login'])
        if r == 'rodzic' and k['rola'] != 'rodzic' and i not in (zgoda if isinstance(zgoda, (list, tuple)) else ()):
            raise Blad('Potwierdź, że konto „%s” może widzieć filmy tylko dla dorosłych.' % k['login'])
    if wybor:
        os.makedirs(DANE, exist_ok=True)
        jsony.zapisz(ROLE, {**jsony.wczytaj(ROLE, {}), **wybor})


def przygotuj(qb, d):
    """Uruchamia prace w tle. Postep oddaje stan() i postep()."""
    x = next((x for x in stan()['dyski'] if x['punkt'] and x['punkt'] == d.get('dysk')), None)
    if not x:
        raise Blad('Tego dysku nie ma już na liście. Odśwież stronę.')
    if not codziennie.dysk_jest():
        raise Blad('Główny dysk nie jest podłączony. Trafiają na niego pobierane pliki, więc bez niego nie da się przygotować innego.')
    if x['stan'] == 'konflikt':
        raise Blad('Na tym dysku są foldery z numerem, którego używa już inny dysk.')
    if x['stan'] == 'odczyt':
        raise Blad('Ten dysk jest tylko do odczytu.')
    if not x['staly']:
        raise Blad('Najpierw podłącz ten dysk na stałe w Disk Managerze. Inaczej zniknie po ponownym uruchomieniu Raspberry Pi.')
    if praca.stan['trwa']:
        raise Blad('Trwa sprawdzanie nazw albo folderów z filmami. Spróbuj, gdy się skończy.')
    zapisz_role(d.get('role') or {}, d.get('zgoda') or ())
    with blok:
        if stan_pracy['trwa']:
            raise Blad('Przygotowanie dysku już trwa.')
        stan_pracy.update(trwa=True, dysk=x['punkt'], blad='', gotowe=False, kroki=[{'id': i, 'nazwa': n, 'stan': 'czeka', 'opis': ''} for i, n in KROKI])
    threading.Thread(target=_watek, args=(qb, x['punkt'], plan(x['numer'])), daemon=True).start()
    return postep()


def _watek(qb, punkt, lista):
    robota = {'foldery': lambda: foldery(punkt, lista), 'tagi': lambda: zrob_tagi(qb, lista), 'biblioteki': lambda: zrob_biblioteki(punkt, lista), 'konta': zrob_konta}
    pomin = ''
    try:
        for k in stan_pracy['kroki']:
            if k['id'] == 'biblioteki':
                pomin = z_jellyfina()[2] or ('' if dostepny(codziennie.do_jellyfina(punkt)) else 'Jellyfin nie widzi jeszcze tego dysku.')
            if pomin:
                k.update(stan='pominiety', opis=pomin)
                continue
            k['stan'] = 'trwa'
            k['opis'] = robota[k['id']]()
            k['stan'] = 'ok'
        stan_pracy['gotowe'] = not pomin
    except Exception as e:
        if not isinstance(e, Blad):
            print('przygotowanie: %r' % e, file=sys.stderr, flush=True)
        k.update(stan='blad', opis='')
        stan_pracy['blad'] = str(e) if isinstance(e, Blad) else 'Nieoczekiwany błąd: %s' % type(e).__name__
    finally:
        stan_pracy['trwa'] = False
