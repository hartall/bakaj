"""Zadanie uruchomione przyciskiem, z podgladem postepu. Naraz dziala jedno."""
import os, sys, threading
import codziennie
from bakaj.core.bledy import Blad
from bakaj.core.sciezki import DYSK
from bakaj.core.wideo import FILM
from bakaj.services.tagi import tagi

stan = {'trwa': False, 'nr': 0, 'linie': [], 'i': 0, 'n': 0, 'ok': None}
blok = threading.Lock()


def postep():
    return dict(stan, linie=stan['linie'][-2000:])


def uruchom(funkcja):
    with blok:
        if stan['trwa']:
            raise Blad('Poprzednie sprawdzanie jeszcze trwa.')
        stan.update(trwa=True, nr=stan['nr'] + 1, linie=[], i=0, n=0, ok=None)

    def pisz(tekst, i=0, n=0):
        stan['linie'].append('%s%s' % ('[%d/%d] ' % (i, n) if n else '', tekst))
        stan.update(i=i, n=n)

    def watek():
        ok = False
        try:
            ok, opis = funkcja(pisz)
        except Exception as e:
            print('praca: %r' % e, file=sys.stderr, flush=True)
            opis = 'Nieoczekiwany błąd: %s' % type(e).__name__
        stan['linie'] += ['', '=== PODSUMOWANIE ==='] + opis.split('\n')
        stan.update(ok=ok, trwa=False)
    threading.Thread(target=watek, daemon=True).start()
    return 'Uruchomiono.'


def bez_filmow(pisz):
    """Szuka folderow, w ktorych (takze glebiej) nie ma zadnego pliku wideo. Niczego nie zmienia."""
    if not codziennie.dysk_jest():
        return False, 'Dysk nie jest podłączony.'
    lista, puste, bledy = [], [], 0
    for f in sorted({t['cel'] for t in tagi().values()}):
        d = os.path.join(DYSK, f)
        if not os.path.isdir(d):
            pisz('%s: brak folderu, pomijam' % f)
            continue
        ile = [(f + '/' + n, p) for n, p in codziennie.pozycje(d) if os.path.isdir(p)]
        pisz('%s: folderów %d' % (f, len(ile)))
        lista += ile
    for i, (n, p) in enumerate(lista, 1):
        film, pliki, bajty, zle = False, 0, 0, []
        for g, kat, pl in os.walk(p, onerror=zle.append):
            kat[:] = [k for k in kat if k != '@eaDir']
            if any(FILM.search(x) for x in pl):
                film = True
                break
            for x in pl:
                pliki += 1
                try:
                    bajty += os.lstat(os.path.join(g, x)).st_size
                except OSError:
                    pass
        stan.update(i=i, n=len(lista))
        if film:
            continue
        if zle:
            bledy += 1
            pisz('%s: nie da się odczytać' % n, i, len(lista))
            continue
        opis = '%s (%s)' % (n, 'plików: %d, %.1f MB' % (pliki, bajty / 1e6) if pliki else 'całkiem pusty')
        puste.append(opis)
        pisz('BEZ FILMU ' + opis, i, len(lista))
    opis = ['Sprawdzone foldery: %d. Bez filmu: %d.%s' % (len(lista), len(puste), ' Nie do odczytania: %d.' % bledy if bledy else '')]
    return True, '\n'.join(opis + ['  ' + x for x in puste] + (['Niczego nie usunięto.'] if puste else []))
