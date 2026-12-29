"""Rozmiar logow, kasowanie i limit 30 dni."""
import datetime, os, re, sys, threading, time
import alerty, codziennie, monitor, pomiary, skany, smb
from bakaj.core.bledy import Blad

TU = os.path.dirname(os.path.abspath(__file__))
KLOG = os.path.join(TU, 'kopiuj.log')
DNI = 30
blok = threading.Lock()  # dopisywanie do kopiuj.log i jego przycinanie
DATA = re.compile(r'(\d{4}-\d\d-\d\d) \d\d:\d\d')
SMB = [p + k for p in (smb.LOG_AUTH, smb.LOG_SMBD) for k in ('', '.old')]


def rozmiar(*p):
    w = 0
    for x in p:
        try:
            w += os.path.getsize(x)
        except OSError:
            pass
    return w


def pierwsza_data(p):
    try:
        with open(p, encoding='utf-8', errors='replace') as f:
            for l in f:
                m = DATA.match(l)
                if m:
                    return m[1]
    except OSError:
        pass


def przytnij(p, dni=DNI):
    """Usuwa z poczatku pliku wpisy starsze niz limit. Wiersze bez daty naleza do poprzedniego wpisu."""
    granica = (datetime.date.today() - datetime.timedelta(days=dni)).isoformat()
    try:
        with open(p, encoding='utf-8', errors='surrogateescape') as f:
            linie = f.readlines()
    except OSError:
        return
    i = next((i for i, l in enumerate(linie) if DATA.match(l) and DATA.match(l)[1] >= granica), len(linie))
    if i:
        with open(p + '.tmp', 'w', encoding='utf-8', errors='surrogateescape') as f:
            f.writelines(linie[i:])
        os.replace(p + '.tmp', p)


def smb_gotowe():
    try:
        return bool(smb.root({'akcja': 'logi'}).get('logi'))
    except Blad:
        return False


def data(t):
    return datetime.date.fromtimestamp(t).isoformat() if t else None


def db_size(path):
    return rozmiar(*(str(path)+s for s in ('','-journal','-wal','-shm')))


def network_size():
    return db_size(monitor.BAZA)+sum(rozmiar(os.path.join(d,n))
        for d in (skany.SKANY,skany.PODATNOSCI) if os.path.isdir(d) for n in skany.pliki(d))


def posters():
    import biblioteka
    root=biblioteka.PLAKATY
    if os.path.islink(root):
        return
    for folder,pattern in ((root,r'[a-fA-F0-9]{32}-[0-9]+\.jpg'),(os.path.join(root,'tmdb'),r'[A-Za-z0-9]{10,60}\.jpg')):
        if os.path.islink(folder) or not os.path.isdir(folder):
            continue
        with os.scandir(folder) as files:
            for f in files:
                if re.fullmatch(pattern,f.name) and f.is_file(follow_symlinks=False):
                    yield f.path


def stores():
    import biblioteka,kino,bazy,wtyczki,narzedzia,aktywnosc
    return {'repertuar':(kino.PLIK,kino.blok),'oferty':(kino.DOSTEP,kino.blok),
            'apiCache':(bazy.PAMIEC,bazy.blok),'indeks':(biblioteka.PLIK,biblioteka.blok),
            'plugi':(wtyczki.LOG,wtyczki.blok),'speed':(narzedzia.WYNIKI,narzedzia.zadania_blok),
            'logowania':(aktywnosc.PANEL,aktywnosc.blok)}


def extra_rows():
    import historia,roje,kino_ex
    for key,module,table,col in [('pobrania',historia,'pobrania','kiedy'),('roje',roje,'roje','t')]:
        with module.baza() as c:
            n,t=c.execute('SELECT count(*),min('+col+') FROM '+table).fetchone()
            if key=='roje':
                n+=c.execute('select count(*) from godziny').fetchone()[0]
        yield dict(id=key,rozmiar=db_size(module.BAZA),od=data(t),mozna=bool(n))
    sizes={k:rozmiar(path) for k,(path,_) in stores().items()}
    sizes['plakaty']=sum(rozmiar(x) for x in posters())
    sizes['wynikiEx']=rozmiar(kino_ex.cache())
    for key,size in sizes.items():
        yield dict(id=key,rozmiar=size,od=None,mozna=bool(size))


def remove_file(path):
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass


def clear_extra(key):
    import historia,roje,kino_ex
    if key in ('roje','pobrania'):
        with (roje if key=='roje' else historia).baza() as c:
            if key=='roje':
                c.execute('DELETE FROM godziny')
                c.execute('DELETE FROM roje')
                roje.stan.clear()
                roje.probka.clear()
            else:
                c.execute('DELETE FROM pobrania')
                historia.kopie.clear()
            c.commit()
            c.execute('VACUUM')
    elif key=='plakaty':
        for path in posters():
            remove_file(path)
    elif key=='wynikiEx':
        with kino_ex.LOCK:
            if kino_ex.STATE['busy'] or kino_ex.CINEMA['busy']:
                raise Blad('Poczekaj na zakończenie skanu.')
            remove_file(kino_ex.cache())
            for state in (kino_ex.STATE,kino_ex.CINEMA):
                state.update(results={},message='',last=0,done=0,total=0)
    else:
        path,lock=stores()[key]
        with lock:
            remove_file(path)
    return 'Wyczyszczono wybrane dane.'


def historia_wydan():
    import kino_ex
    with kino_ex.db() as c:
        count, oldest = c.execute('SELECT COUNT(*), MIN(stamp) FROM seen').fetchone()
        titles = c.execute('SELECT COUNT(*) FROM baseline').fetchone()[0]
    path = str(kino_ex.cache().with_name('torrent-history.sqlite3'))
    size = rozmiar(*(path + ext for ext in ('', '-journal', '-wal', '-shm')))
    return dict(id='wydania', rozmiar=size, od=data(oldest), mozna=bool(titles or count),
                tytuly=titles, wydania=count)


def reset_wydan():
    import kino_ex
    if not kino_ex.WORKER.acquire(blocking=False):
        raise Blad('Trwa skanowanie. Spróbuj ponownie po zakończeniu skanu.')
    try:
        with kino_ex.db() as c:
            c.execute('BEGIN IMMEDIATE')
            c.execute('DELETE FROM seen')
            c.execute('DELETE FROM baseline')
            c.execute('DELETE FROM scan_new')
            c.execute("DELETE FROM queue WHERE f!='download'")
            c.commit()
            c.execute('VACUUM')
    finally:
        kino_ex.WORKER.release()
    return 'Wyczyszczono historię wydań. Następny skan utworzy nową historię.'


def stan():
    with alerty.blok:
        start = min((a['start'] for a in alerty.historia), default=None)
    gotowe = smb_gotowe()
    return {'logi': [
        {'id': 'pomiary', 'rozmiar': rozmiar(pomiary.DB, pomiary.DB + '-journal'), 'od': data(pomiary.najstarszy()), 'mozna': True},
        {'id': 'alerty', 'rozmiar': rozmiar(alerty.LISTA), 'od': data(start), 'mozna': True},
        historia_wydan(), *extra_rows(),
        {'id': 'torrenty', 'rozmiar': rozmiar(KLOG), 'od': pierwsza_data(KLOG), 'mozna': True},
        {'id': 'nazwy', 'rozmiar': rozmiar(codziennie.LOG), 'od': pierwsza_data(codziennie.LOG), 'mozna': True},
        {'id': 'siec', 'rozmiar': network_size(), 'od': data(monitor.najstarszy()), 'mozna': True},
        {'id': 'smb', 'rozmiar': rozmiar(*SMB), 'od': None, 'mozna': gotowe}],
        'instalator': '' if gotowe else 'sudo sh ' + os.path.join(TU, 'udzialy-instaluj.sh')}


def czysc_nazwy():
    try:
        with codziennie.blokada(czekaj=False):
            open(codziennie.LOG, 'w').close()
    except BlockingIOError:
        raise Blad('Trwa sprawdzanie nazw. Spróbuj, gdy się skończy.')


def czysc_torrenty():
    with blok:
        open(KLOG, 'w').close()


CZYSC = {'pomiary': pomiary.wyczysc, 'alerty': alerty.wyczysc, 'torrenty': czysc_torrenty, 'nazwy': czysc_nazwy, 'siec': skany.wyczysc,
         'smb': lambda: smb.root({'akcja': 'logi', 'dni': 0})}


def wyczysc(d):
    co = d.get('co')
    if co in ('roje','pobrania','plakaty','wynikiEx') or co in stores():
        return clear_extra(co)
    if co == 'wydania':
        return reset_wydan()
    if co == 'wszystkie':
        lista = [n for n in CZYSC if n != 'smb' or smb_gotowe()]
    elif co in CZYSC:
        lista = [co]
    else:
        raise Blad('Nieznany log.')
    for n in lista:
        CZYSC[n]()
    if co == 'wszystkie' and 'smb' not in lista:
        return 'Wyczyszczono logi oprócz logowań SMB, które wymagają aktualizacji pomocnika.'
    return 'Wyczyszczono wszystkie logi.' if co == 'wszystkie' else 'Wyczyszczono log.'


def pilnuj():
    time.sleep(30)
    while True:
        def nazwy():
            with codziennie.blokada():
                przytnij(codziennie.LOG)

        def torrenty():
            with blok:
                przytnij(KLOG)

        def lista_alertow():
            with alerty.blok:
                alerty.zapisz_liste()
        for f in (pomiary.przytnij, monitor.przytnij, lista_alertow, torrenty, nazwy, lambda: smb.root({'akcja': 'logi', 'dni': DNI})):
            try:
                f()
            except Blad:
                pass  # starszy pomocnik SMB nie zna tej czynnosci
            except Exception as e:
                print('logi: %r' % e, file=sys.stderr, flush=True)
        time.sleep(6 * 3600)
