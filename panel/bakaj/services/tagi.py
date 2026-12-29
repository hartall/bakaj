"""Tagi: folder docelowy, polskie nazwy i hotfolder w qBittorrencie."""
import json, os, re, threading
import codziennie
from bakaj.core.bledy import Blad
from bakaj.core.sciezki import PANEL, TAGI
from bakaj.storage.jsony import wczytaj, zapisz

TORRENTY = os.path.join(os.path.dirname(PANEL), 'torrenty')
WATCHED = os.path.join(PANEL, 'qBittorrent', 'watched_folders.json')
blok = threading.Lock()


def tagi():
    return wczytaj(TAGI)


def sprawdz(lista):
    if not isinstance(lista, list) or len(lista) > 50:
        raise Blad('Nieprawidłowe dane.')
    wynik, male = {}, set()
    for t in lista:
        n, cel = str(t.get('tag', '')).strip(), str(t.get('cel', '')).strip().strip('/')
        if not re.fullmatch(r'\w(?:[\w .-]{0,38}[\w-])?', n):
            raise Blad('Nazwa tagu „%s” jest nieprawidłowa. Użyj liter, cyfr, spacji, - i _.' % n[:40])
        if n.lower() in male:
            raise Blad('Tag „%s” jest wpisany dwa razy.' % n)
        male.add(n.lower())
        cz = cel.split('/')
        if not cel or any(not c or c != c.strip() or c[0] in '.@#' or c[-1] == '.' or re.search(r'[<>:"\\|?*\x00-\x1f]', c) for c in cz):
            raise Blad('Podaj prawidłowy folder docelowy dla tagu „%s”, np. Plex/Filmy.' % n)
        if cz[0].lower() in ('pobrane', 'lost+found'):
            raise Blad('Folder „%s” jest zajęty przez pobieranie. Wybierz inny dla tagu „%s”.' % (cz[0], n))
        dysk = os.path.realpath(codziennie.korzen(cel))
        d = os.path.realpath(os.path.join(dysk, cel))
        if os.path.isdir(dysk) and d != os.path.join(dysk, *cz) or (os.path.lexists(d) and not os.path.isdir(d)):
            raise Blad('„%s” nie jest zwykłym folderem na dysku.' % cel)
        wynik[n] = {'cel': cel, 'nazwy': t.get('nazwy') is True, 'hotfolder': t.get('hotfolder') is True}
    for a in wynik.values():
        for b in wynik.values():
            if b['cel'].startswith(a['cel'] + '/'):
                raise Blad('Folder „%s” zawiera inny folder docelowy „%s”. Wybierz rozłączne foldery.' % (a['cel'], b['cel']))
    return wynik


def zapisz_tagi(qb, lista):
    with blok:
        if not codziennie.dysk_jest():
            raise Blad('Dysk nie jest podłączony, nic nie zmieniono.')
        nowe, stare = sprawdz(lista), tagi()
        for n, t in nowe.items():
            if not codziennie.podlaczony(t['cel']) and stare.get(n, {}).get('cel') != t['cel']:
                raise Blad('Dysk %d nie jest podłączony. Podłącz go albo wybierz inny folder dla tagu „%s”.' % (codziennie.numer(t['cel']) or 1, n))
        qb('app/version')  # najpierw upewnij sie, ze qBittorrent dziala
        for t in nowe.values():
            if codziennie.podlaczony(t['cel']):
                os.makedirs(codziennie.pelna(t['cel']), exist_ok=True)
        codziennie.nowe_foldery({t['cel'] for t in nowe.values() if t['nazwy']} -
                                {t['cel'] for t in stare.values() if t['nazwy']})
        zapisz(TAGI, nowe)
        dodane, usuniete = set(nowe) - set(stare), set(stare) - set(nowe)
        if dodane:
            qb('torrents/createTags', {'tags': ','.join(sorted(dodane))})
        if usuniete:
            qb('torrents/deleteTags', {'tags': ','.join(sorted(usuniete))})
        w = wczytaj(WATCHED, {})
        przed = json.dumps(w, sort_keys=True)
        zbedne = [n for n in stare if not nowe.get(n, {}).get('hotfolder')]
        for n in zbedne:
            w.pop('/torrenty/' + n, None)
        for n, t in nowe.items():
            if t['hotfolder']:
                os.makedirs(os.path.join(TORRENTY, n), exist_ok=True)
                w.setdefault('/torrenty/' + n, {'add_torrent_params': {
                    'tags': [n], 'save_path': '/downloads', 'use_auto_tmm': False, 'stopped': False}, 'recursive': False})
        if json.dumps(w, sort_keys=True) == przed:
            return 'Zapisano.'
        zapisz(WATCHED, w)
        qb.restart()
        po = wczytaj(WATCHED, {})
        if set(po) != set(w):
            raise Blad('Zapisano tagi, ale qBittorrent nie przyjął zmian w hotfolderach.')
        for n in zbedne:
            try:
                os.rmdir(os.path.join(TORRENTY, n))  # tylko pusty
            except OSError:
                pass
        return 'Zapisano. qBittorrent uruchomił się ponownie z nowymi hotfolderami.'


def foldery_dysku():
    wynik = []
    try:
        for a in sorted(os.scandir(codziennie.DYSK), key=lambda e: e.name.lower()):
            if a.name[0] in '.@#' or a.name in ('pobrane', 'lost+found') or not a.is_dir(follow_symlinks=False):
                continue
            pod = [b.name for b in os.scandir(a.path) if b.name[0] not in '.@#' and b.is_dir(follow_symlinks=False)]
            wynik += [a.name] + ['%s/%s' % (a.name, b) for b in sorted(pod, key=str.lower)[:30]]
    except OSError:
        pass
    return wynik[:300]
