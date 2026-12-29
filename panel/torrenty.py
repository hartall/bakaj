"""Torrenty na pulpicie: lista z qBittorrenta, dodawanie przez hotfolder, usuwanie."""
import base64, binascii, hashlib, json, os, re, time
import codziennie, historia, roje
from narzedzia import linie
from bakaj.core.bledy import Blad
from bakaj.storage import jsony

TU = os.path.dirname(os.path.abspath(__file__))
HOTFOLDERY = os.path.join(os.path.dirname(TU), 'torrenty')
KOLEJKA = os.path.join(TU, 'kolejka')
KLOG = os.path.join(TU, 'kopiuj.log')
MAKS = 10_000_000


# ---------- plik .torrent ----------
def bdekoduj(b, i=0, glebokosc=0):
    """Zwraca (wartosc, koniec); slowniki maja dodatkowo klucz None: {klucz: (od, do)}."""
    if glebokosc > 40:
        raise ValueError
    z = b[i:i + 1]
    if z == b'i':
        k = b.index(b'e', i)
        return int(b[i + 1:k]), k + 1
    if z in (b'l', b'd'):
        lista, zakresy, i = [], [], i + 1
        while b[i:i + 1] != b'e':
            od = i
            w, i = bdekoduj(b, i, glebokosc + 1)
            lista.append(w)
            zakresy.append((od, i))
        if z == b'l':
            return lista, i + 1
        if len(lista) % 2 or not all(isinstance(k, bytes) for k in lista[::2]):
            raise ValueError
        s = dict(zip(lista[::2], lista[1::2]))
        s[None] = dict(zip(lista[::2], zakresy[1::2]))
        return s, i + 1
    k = b.index(b':', i, i + 12)
    n = int(b[i:k])
    if n < 0 or k + 1 + n > len(b):
        raise ValueError
    return b[k + 1:k + 1 + n], k + 1 + n


def opisz(b):
    """(nazwa, mozliwe identyfikatory) z tresci pliku .torrent."""
    try:
        t, koniec = bdekoduj(b)
        info = t[b'info']
        nazwa = info[b'name'].decode('utf-8', 'replace').strip()
        od, do = t[None][b'info']
        if not nazwa or b'piece length' not in info:
            raise ValueError
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        raise Blad('To nie jest prawidłowy plik .torrent.')
    return nazwa, {hashlib.sha1(b[od:do]).hexdigest(), hashlib.sha256(b[od:do]).hexdigest()[:40]}


# ---------- lista ----------
def pobierz(qb):
    try:
        return json.loads(qb('torrents/info'))
    except ValueError:
        raise Blad('qBittorrent zwrócił nieczytelną odpowiedź.')


def nazwa_na_dysku(t):
    return os.path.basename(str(t.get('content_path') or '').rstrip('/')) or t['name']


def zadanie(t):
    """(numer, tagi) zadania kopiowania tego pobrania, ktore trwa albo czeka. None, gdy go nie ma."""
    try:
        for n in sorted(os.listdir(KOLEJKA)):
            if n[0] != '.':
                with open(os.path.join(KOLEJKA, n), encoding='utf-8', errors='surrogateescape') as f:
                    cz = f.read().split('\0')
                if os.path.basename(cz[-1].rstrip('/')) == nazwa_na_dysku(t):
                    return n, [x.strip() for x in cz[0].split(',')]
    except OSError:
        pass
    return None


def w_kolejce(t):
    """Czy kopiowanie tego pobrania do biblioteki jeszcze trwa albo czeka."""
    return zadanie(t) is not None


def postep_kopii(z, razem):
    """Ile juz skopiowano: rozmiar roboczego folderu, ktory panel.kopiuj tworzy obok celu."""
    ustawienia = jsony.wczytaj(codziennie.TAGI, {})
    for tag in z[1]:
        cel = ustawienia.get(tag, {}).get('cel')
        tmp = cel and os.path.join(codziennie.pelna(cel), '.kopia.' + z[0])
        if not tmp or not os.path.isdir(tmp):
            continue
        ile = 0
        for g, _, pl in os.walk(tmp):
            for x in pl:
                try:
                    ile += os.lstat(os.path.join(g, x)).st_size
                except OSError:
                    pass
        return {'trwa': True, 'folder': cel, 'gotowe': min(ile, razem), 'razem': razem}
    return {'trwa': False}


def lista(qb):
    dziennik = [l for l in linie(KLOG, 5000) if ' SKOPIOWANO: ' in l or ' POMINIETO' in l]
    wynik, torrenty = [], pobierz(qb)
    zapisane = historia.uzupelnij([(nazwa_na_dysku(t), t) for t in torrenty])
    roj = roje.obserwuj(torrenty)
    for t in torrenty:
        n = nazwa_na_dysku(t)
        z = zadanie(t)
        czeka = z is not None
        wynik.append({
            **roj.get(t['hash'], {}), 'hash': t['hash'], 'nazwa': t['name'], 'rozmiar': t.get('size', 0), 'postep': t.get('progress', 0),
            'pobieranie': t.get('dlspeed', 0), 'wysylanie': t.get('upspeed', 0), 'stan': t.get('state', ''),
            'seedy': t.get('num_seeds', 0), 'seedy_razem': t.get('num_complete', -1),
            'peery': t.get('num_leechs', 0), 'peery_razem': t.get('num_incomplete', -1),
            'zostalo': t.get('eta', 8640000), 'tagi': t.get('tags', ''), 'dodany': t.get('added_on', 0),
            'kopiowanie': czeka, 'kopia': postep_kopii(z, t.get('size', 0)) if czeka else None, 'zapisany': n in zapisane,
            'bezpieczny': t.get('progress', 0) >= 1 and not czeka and historia.bezpieczny(n),
            'skopiowany': any(l.endswith('(z: %s)' % n) or l.endswith('/' + n) for l in dziennik)})
    wynik.sort(key=lambda t: (t['postep'] >= 1, -t['dodany']))
    return {'torrenty': wynik}


def pliki(qb, d):
    """Pliki w torrencie z rozmiarami, tak jak podaje je qBittorrent."""
    h = str(d.get('hash', ''))
    t = next((x for x in pobierz(qb) if x['hash'] == h), None)
    if not re.fullmatch(r'[0-9a-f]{40,64}', h) or not t:
        raise Blad('Tego torrenta nie ma już na liście.')
    try:
        l = json.loads(qb('torrents/files?hash=' + h))
        return {'nazwa': t['name'], 'ile': len(l), 'razem': sum(x['size'] for x in l), 'pliki': [
            {'plik': x['name'], 'b': x['size'], 'p': x.get('progress', 0), 'pomin': x.get('priority') == 0} for x in l[:3000]]}
    except (ValueError, KeyError, TypeError):
        raise Blad('qBittorrent zwrócił nieczytelną odpowiedź.')


# ---------- dodawanie i usuwanie ----------
def potwierdz_dodanie(qb, skroty, limit=15):
    # The hotfolder is asynchronous; use the exact torrent infohash, not its name.
    koniec = time.monotonic() + limit
    while True:
        try:
            if any(skroty & {x['hash'], x.get('infohash_v1'), str(x.get('infohash_v2') or '-')[:40]} for x in pobierz(qb)):
                return True
        except Exception:
            pass
        if time.monotonic() >= koniec:
            return False
        time.sleep(0.5)

def dodaj(qb, d):
    tag = str(d.get('tag', ''))
    t = jsony.wczytaj(codziennie.TAGI).get(tag)
    if not t or not t.get('hotfolder'):
        raise Blad('Wybierz tag, który ma włączony hotfolder.')
    try:
        b = base64.b64decode(str(d.get('tresc', '')), validate=True)
    except (binascii.Error, ValueError):
        raise Blad('Plik dotarł uszkodzony. Spróbuj jeszcze raz.')
    if len(b) > MAKS:
        raise Blad('Plik .torrent jest za duży (ponad 10 MB).')
    nazwa, skroty = opisz(b)
    obecne = pobierz(qb)
    for x in obecne:  # przy okazji sprawdza, czy qBittorrent dziala
        if skroty & {x['hash'], x.get('infohash_v1'), str(x.get('infohash_v2') or '-')[:40]}:
            raise Blad('Torrent „%s” jest już na liście.' % nazwa)
    if d.get('mimo') is not True:
        jest = historia.szukaj(nazwa, skroty, [x['name'] for x in obecne])
        if jest:
            return {'duplikat': nazwa, 'gdzie': jest}
    folder = os.path.join(HOTFOLDERY, tag)
    if not os.path.isdir(folder):
        raise Blad('Nie ma hotfolderu dla tagu „%s”. Zapisz tagi jeszcze raz.' % tag)
    plik = re.sub(r'[^\w .()\[\]-]', '_', nazwa).strip('. ')[:60] or 'torrent'
    plik = os.path.join(folder, '%s-%s' % (plik, min(skroty)[:8]))
    with open(plik + '.czesc', 'wb') as f:  # qBittorrent widzi dopiero gotowy plik
        f.write(b)
    os.replace(plik + '.czesc', plik + '.torrent')
    komunikat = 'Wysłano „%s” do hotfolderu „%s”. Pojawi się na liście za kilka sekund.' % (nazwa, tag)
    if d.get('potwierdz') is True:
        potwierdzone = potwierdz_dodanie(qb, skroty)
        return {'potwierdzone': potwierdzone, 'komunikat': 'Dodano „%s” do qBittorrent.' % nazwa if potwierdzone else komunikat}
    return komunikat


def usun(qb, d):
    h, pliki = str(d.get('hash', '')), d.get('pliki') is True
    t = next((x for x in pobierz(qb) if x['hash'] == h), None)
    if not re.fullmatch(r'[0-9a-f]{40,64}', h) or not t:
        raise Blad('Tego torrenta nie ma już na liście.')
    if pliki and w_kolejce(t):
        raise Blad('Ten torrent jest właśnie kopiowany do biblioteki. Usuń go, gdy kopiowanie się skończy.')
    qb('torrents/delete', {'hashes': h, 'deleteFiles': 'true' if pliki else 'false'})
    for _ in range(10):
        time.sleep(0.4)
        if all(x['hash'] != h for x in pobierz(qb)):
            return 'Usunięto „%s”%s.' % (t['name'], ' razem z pobranymi plikami' if pliki else ' z listy. Pobrane pliki zostały')
    raise Blad('qBittorrent nie usunął torrenta. Spróbuj jeszcze raz.')
