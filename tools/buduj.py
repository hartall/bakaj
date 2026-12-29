#!/usr/bin/env python3
"""Skleja web/strona.html i pliki, ktore wymienia, w panel/panel.html.

    python tools/buduj.py            buduje strone
    python tools/buduj.py --sprawdz  niczego nie zapisuje; blad, gdy panel.html nie zgadza sie ze zrodlami

W szablonie {{folder/plik}} oznacza tresc pliku z web/ bez ostatniego konca wiersza.
Kolejnosc plikow w szablonie ma znaczenie: pozniejsze style wygrywaja, a skrypty maja wspolne nazwy.
"""
import os, re, sys

KORZEN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(KORZEN, 'web')
WYNIK = os.path.join(KORZEN, 'panel', 'panel.html')
ZNACZNIK = re.compile(rb'\{\{([\w./-]+\.(?:css|js|html))\}\}')


def czytaj(p):
    with open(p, 'rb') as f:
        return f.read()


def zloz():
    """Zwraca (strona, lista uzytych plikow)."""
    uzyte = []

    def wstaw(m):
        n = m[1].decode()
        if '..' in n or n in uzyte:
            raise SystemExit('BLAD: zla albo powtorzona sciezka w szablonie: ' + n)
        uzyte.append(n)
        try:
            b = czytaj(os.path.join(WEB, *n.split('/')))
        except FileNotFoundError:
            raise SystemExit('BLAD: brak pliku web/' + n)
        if b'\r' in b:
            raise SystemExit('BLAD: konce wierszy Windows w web/%s; zapisz plik z LF.' % n)
        return b[:-1] if b.endswith(b'\n') else b

    strona = ZNACZNIK.sub(wstaw, czytaj(os.path.join(WEB, 'strona.html')))
    na_dysku = {os.path.relpath(os.path.join(d, p), WEB).replace(os.sep, '/')
                for d, _, pliki in os.walk(WEB) for p in pliki if p.endswith(('.css', '.js', '.html'))}
    pominiete = sorted(na_dysku - set(uzyte) - {'strona.html'})
    if pominiete:
        raise SystemExit('BLAD: plikow nie ma w szablonie web/strona.html: ' + ', '.join(pominiete))
    return strona, uzyte


def main(argumenty):
    strona, uzyte = zloz()
    if '--sprawdz' in argumenty:
        if czytaj(WYNIK) != strona:
            raise SystemExit('BLAD: panel/panel.html nie zgadza sie z web/. Uruchom tools/buduj.py.')
        print('OK: panel.html zgadza sie z %d plikami w web/' % len(uzyte))
        return
    tmp = WYNIK + '.tmp'
    with open(tmp, 'wb') as f:
        f.write(strona)
    os.replace(tmp, WYNIK)
    print('Zbudowano panel/panel.html z %d plikow, %d bajtow' % (len(uzyte), len(strona)))


if __name__ == '__main__':
    main(sys.argv[1:])
