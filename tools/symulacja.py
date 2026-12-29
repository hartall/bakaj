#!/usr/bin/env python3
"""Buduje dist/symulacja-aktualizacji.html: ekran aktualizacji na udawanym serwerze. Jeden plik, bez sieci; wystarczy go otworzyc.

    python tools/symulacja.py

Styl, HTML i kod okien sa brane z web/, wiec symulacja zawsze pokazuje to samo co panel."""
import os, re

KORZEN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WSPOLNE = {'shared/js/podstawy.js': ('function powiedz', 'function el(', 'async function akcja'),
           'desktop/js/ustawienia-system-i-kopia.js': ('const kuData', 'const kuB64', 'async function paWolne')}


def web(n):
    with open(os.path.join(KORZEN, 'web', *n.split('/')), encoding='utf-8') as f:
        return f.read()


def wiersze(n, poczatki):
    l = web(n).splitlines()
    for p in poczatki:
        i = next(i for i, x in enumerate(l) if x.startswith(p))
        yield l[i]
        while p.startswith('async') and not l[i].rstrip().endswith('}'):  # te funkcje maja po kilka wierszy
            i += 1
            yield l[i]


def zbuduj():
    style = re.findall(r'\{\{([\w./-]+\.css)\}\}', web('strona.html'))
    with open(os.path.join(KORZEN, 'tools', 'symulacja-serwer.js'), encoding='utf-8') as f:
        serwer = f.read()
    js = ["const $=i=>document.getElementById(i);let zegar;const kuZapiszPlik=async()=>{};"]
    for n, p in WSPOLNE.items():
        js += wiersze(n, p)
    js += [web(n) for n in ('shared/core/api.js', 'shared/core/format.js', 'desktop/js/aktualizacja-panelu.js')] + [serwer]
    return ('<!DOCTYPE html>\n<html lang="pl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>BAKAJ – symulacja aktualizacji</title><style>\n%s\n'
            '#symulacja{max-width:1180px;margin:0 auto;padding:24px}#symGuziki{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 18px}</style></head><body><div id="symulacja"><h1>Symulacja aktualizacji BAKAJ</h1>'
            '<p>Wszystko jest udawane. Hasło „zle” pokazuje błąd hasła, a każde inne działa.</p><div id="symGuziki"></div>%s</div><div id="komunikat" role="status" hidden></div>%s<script>\n%s\n</script></body></html>\n'
            % ('\n'.join(map(web, style)), web('desktop/html/aktualizacja-panelu.html'), web('desktop/html/aktualizacja-okno.html'), '\n'.join(js)))


if __name__ == '__main__':
    p = os.path.join(KORZEN, 'dist', 'symulacja-aktualizacji.html')
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(zbuduj())
    print('Gotowe: ' + p)
