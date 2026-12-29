#!/usr/bin/env python3
"""Paczka i opis wydania na GitHub: python tools/wydanie.py v1.78.0
Uruchamia to GitHub Actions (.github/workflows/wydanie.yml) po wyslaniu znacznika. Opis powstaje z listy zmian w panelu, po polsku i angielsku."""
import os, re, sys

import buduj, paczka
import jezyk


def opis(strona):
    """(wersja, tekst) najnowszego wpisu z panelReleases."""
    m = re.search(r"const panelReleases=\[\s*\['([\d.]+)','[\d.]+',\[(.*?)\]\],?\n", strona, re.S)
    zmiany = re.findall(r"'((?:[^'\\]|\\.)*)'", m[2])
    wiersze = lambda l: ''.join('- %s\n' % x for x in l)
    return m[1], '%s\n## English\n\n%s' % (wiersze(zmiany), wiersze(jezyk.JS.get(x, x) for x in zmiany))


if __name__ == '__main__':
    wersja, tekst = opis(buduj.czytaj(buduj.WYNIK).decode('utf-8'))
    if len(sys.argv) > 1 and sys.argv[1] != 'v' + wersja:
        raise SystemExit('Znacznik %s nie pasuje do wersji %s.' % (sys.argv[1], wersja))
    dist = os.path.join(buduj.KORZEN, 'dist')
    os.makedirs(dist, exist_ok=True)
    paczka.zbuduj(os.path.join(dist, 'bakaj-%s.tar.gz' % wersja))
    with open(os.path.join(dist, 'opis.md'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(tekst)
    print('Wydanie %s gotowe w dist.' % wersja)
