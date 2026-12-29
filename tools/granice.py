#!/usr/bin/env python3
"""Granice miedzy ekranami dla funkcji przeniesionych do web/shared: python tools/granice.py

1. shared/features, core/api, core/magazyn i core/format nie znaja HTML ani tego, ktory ekran jest wlaczony
2. adresy serwera przeniesionych funkcji (ADRESY) wywoluje tylko shared/features
3. pliki przeniesionych funkcji (WIDOKI) nie pytaja o tryb i nie siegaja do drugiego interfejsu
Po przeniesieniu kolejnej funkcji dopisz jej adresy i widoki. Listy zyczen (web/legacy) nie sprawdza.
"""
import os, re, sys

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'web')
ADRESY = ('torrenty', 'historia', 'torrent-pliki', 'torrent-usun', 'torrent-dodaj', 'roj', 'pogoda', 'waluty',
          'biblioteka', 'duplikat', 'duplikat-usun', 'biblioteka-film-usun', 'jf-moje')
WIDOKI = {'desktop/js/biblioteka.js': r"\btv[A-Z]\w*", 'desktop/js/strony-wynikow.js': r"\btv[A-Z]\w*|'tv'", 'tv/js/biblioteka.js': r"\$\('b[A-Z]\w*'\)|'komputer'",
          'desktop/js/torrenty.js': r"\btv[A-Z]\w*|'tv'", 'tv/js/pulpit.js': r"\$\('t[A-Z]\w*List\w*'\)|'komputer'", 'tv/js/naglowek.js': r"'komputer'", 'mobile/js/telefon.js': r"'komputer'", 'shared/ui/torrenty-okna.js': r"\btv[A-Z]\w*"}
BEZ_WIDOKU = ('shared/core/api.js', 'shared/core/magazyn.js', 'shared/core/format.js')
EKRAN = r'\b(?:document|localStorage|TV|KIOSK|TELEFON|ekran|el|svg|ikona)\b|\$\('


def bez_tekstow(t):
    """Kod bez komentarzy w osobnych wierszach i bez tresci napisow."""
    t = re.sub(r'^\s*//.*$', '', t, flags=re.M)
    return re.sub(r"'(?:[^'\\\n]|\\.)*'", lambda m: m[0] if re.fullmatch(r"'[\w-]{1,20}'", m[0]) else "''", t)


def sprawdz(web=WEB):
    bledy = []
    for d, _, pliki in os.walk(web):
        for n in sorted(pliki):
            p = os.path.relpath(os.path.join(d, n), web).replace(os.sep, '/')
            if not n.endswith('.js') or p.startswith('legacy/'):
                continue
            with open(os.path.join(d, n), encoding='utf-8') as f:
                t = bez_tekstow(f.read())
            cecha = p.startswith('shared/features/')
            if cecha or p in BEZ_WIDOKU:
                bledy += ['%s: nie moze uzywac %s' % (p, x) for x in sorted(set(re.findall(EKRAN, t)))]
            if not cecha:
                bledy += ["%s: api('%s') nalezy do shared/features" % (p, a) for a in ADRESY if "api('%s'" % a in t]
            if p in WIDOKI:
                bledy += ['%s: siega do drugiego ekranu albo pyta o tryb: %s' % (p, x) for x in sorted(set(re.findall(WIDOKI[p] + r'|\bTV\b', t)))]
    bledy += ['brak pliku web/' + p for p in (*WIDOKI, *BEZ_WIDOKU) if not os.path.isfile(os.path.join(web, p))]
    return bledy


if __name__ == '__main__':
    b = sprawdz()
    print('\n'.join('BLAD: ' + x for x in b) or 'OK: granice ekranow zachowane')
    sys.exit(bool(b))
