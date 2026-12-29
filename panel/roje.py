"""Log seedow i peerow niedokonczonych torrentow: kiedy kogo ostatnio widziano i czy jest na co czekac."""
import os, re, sqlite3, sys, threading, time
from bakaj.core.bledy import Blad
from bakaj.core.sciezki import DANE
from bakaj.storage import bazy as sqlite

BAZA = os.path.join(DANE, 'roje.db')
CO = 60                # sekundy miedzy sprawdzeniami w tle
MARTWY_PO = 3600       # tyle sekund szukania bez nikogo
DNI = 90
AKTYWNE = {'downloading', 'forcedDL', 'stalledDL', 'metaDL', 'forcedMetaDL'}
blok = threading.RLock()
probka = {}            # hash -> czas ostatniej probki (tylko w pamieci)
zapis = {'t': 0, 'sprzatanie': 0}
stan = {}              # hash -> wiersz tabeli roje


def baza():
    return sqlite.polaczenie(BAZA, blok)


def start():
    os.makedirs(DANE, mode=0o700, exist_ok=True)
    with baza() as b:
        b.execute('CREATE TABLE IF NOT EXISTS roje (hash TEXT PRIMARY KEY, dodany INTEGER, sekundy REAL, seed_t INTEGER, peer_t INTEGER, t INTEGER)')
        b.execute('CREATE TABLE IF NOT EXISTS godziny (hash TEXT, godz INTEGER, seedy INTEGER, peery INTEGER, tracker INTEGER, PRIMARY KEY (hash, godz))')
        stan.clear()
        stan.update({w['hash']: dict(w) for w in b.execute('SELECT * FROM roje')})


# ---------- zbieranie ----------
def obserwuj(torrenty, teraz=None):
    """Dopisuje stan z listy qBittorrenta. Zwraca {hash: dane dla strony}."""
    if teraz is None:
        try:
            import kino_ex
            kino_ex.completed(torrenty)
        except Exception as e:
            print('Powiadomienia pobierania:',type(e).__name__,flush=True)
    t, wynik = int(teraz or time.time()), {}
    with blok:
        godziny = []
        for x in torrenty:
            h = x['hash']
            if x.get('progress', 0) >= 1:
                continue
            s = stan.get(h)
            if not s or s['dodany'] != x.get('added_on', 0):  # nowy albo dodany ponownie
                s = stan[h] = {'hash': h, 'dodany': x.get('added_on', 0), 'sekundy': 0.0, 'seed_t': None, 'peer_t': None, 't': t}
                probka.pop(h, None)
            if x.get('state') in AKTYWNE:
                if h in probka:
                    s['sekundy'] += max(0, min(t - probka[h], 2 * CO))
                probka[h] = t
                godziny.append((h, t // 3600, x.get('num_seeds', 0), x.get('num_leechs', 0), max(x.get('num_complete', -1), -1)))
            else:
                probka.pop(h, None)
            # qBittorrent sam pamieta pelna kopie w roju i ostatnia wymiane danych, takze sprzed uruchomienia panelu
            seed = t if x.get('num_seeds', 0) > 0 else x.get('seen_complete', 0)
            peer = t if x.get('num_leechs', 0) > 0 else x.get('last_activity', 0) if x.get('downloaded', 0) > 0 else 0
            s['seed_t'] = max(s['seed_t'] or 0, seed if 0 < seed <= t else 0) or None
            s['peer_t'] = max(s['peer_t'] or 0, peer if 0 < peer <= t else 0) or None
            s['t'] = t
            wynik[h] = dla_strony(s, x, t)
        if t - zapis['t'] >= 30:
            zapis['t'] = t
            try:
                zapisz(godziny, t)
            except sqlite3.Error as e:
                print('roje: %r' % e, file=sys.stderr, flush=True)
    return wynik


def zapisz(godziny, t):
    with baza() as b:
        b.executemany('INSERT OR REPLACE INTO roje VALUES (:hash, :dodany, :sekundy, :seed_t, :peer_t, :t)', [s for s in stan.values() if s['t'] == t])
        b.executemany('INSERT INTO godziny VALUES (?,?,?,?,?) ON CONFLICT (hash, godz) DO UPDATE SET seedy = max(seedy, excluded.seedy),'
                      ' peery = max(peery, excluded.peery), tracker = max(tracker, excluded.tracker)', godziny)
        if t - zapis['sprzatanie'] > 86400:
            zapis['sprzatanie'] = t
            b.execute('DELETE FROM godziny WHERE godz < ?', (t // 3600 - DNI * 24,))
            b.execute('DELETE FROM roje WHERE t < ?', (t - DNI * 86400,))
            for h in [h for h, s in stan.items() if s['t'] < t - DNI * 86400]:
                del stan[h]


def temu(kiedy, t):
    """Minuty od zdarzenia, zaokraglone tak, jak pokaze je strona."""
    if not kiedy:
        return None
    m = max(0, t - kiedy) // 60
    return m if m < 60 else m // 60 * 60 if m < 2880 else m // 1440 * 1440


def dla_strony(s, x, t):
    tracker = x.get('num_complete', -1)
    martwy = not s['seed_t'] and not s['peer_t'] and tracker <= 0 and s['sekundy'] >= MARTWY_PO and not x.get('downloaded', 0)
    return {'seed_temu': temu(s['seed_t'], t), 'peer_temu': temu(s['peer_t'], t), 'martwy': martwy, 'dostepnosc': round(x.get('availability', -1), 2)}


def petla(polaczenia):
    """polaczenia() zwraca zalogowane polaczenia z qBittorrentem. Haslo odrzucone raz nie jest probowane ponownie, zeby nie zablokowac logowania."""
    import torrenty
    zle = {}
    while True:
        try:
            for qb in polaczenia():
                if zle.get(id(qb), (None, 0))[1] > time.time():
                    continue
                try:
                    obserwuj(torrenty.pobierz(qb))
                    break
                except Exception as e:
                    na_stale = re.match('Zły login|qBittorrent zablokował', str(e))
                    zle[id(qb)] = (qb, float('inf') if na_stale else time.time() + 300)  # trzymamy qb, zeby id sie nie powtorzylo
        except Exception as e:
            print('roje: %r' % e, file=sys.stderr, flush=True)
        time.sleep(CO)


# ---------- strona ----------
def pokaz(d):
    h = str(d.get('hash', ''))
    with baza() as b:
        s = stan.get(h)
        if not s:
            raise Blad('Nie ma jeszcze danych o tym torrencie.')
        w = b.execute('SELECT godz, seedy, peery, tracker FROM godziny WHERE hash = ? AND godz >= ? ORDER BY godz DESC LIMIT 336', (h, s['dodany'] // 3600)).fetchall()
    return {'dodany': s['dodany'], 'sekundy': int(s['sekundy']), 'seed_t': s['seed_t'], 'peer_t': s['peer_t'],
            'godziny': [dict(x, t=x['godz'] * 3600) for x in w]}


GET = {}
POST = {'/api/roj': pokaz}
