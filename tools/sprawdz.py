#!/usr/bin/env python3
"""Kontrola przed wgraniem: python tools/sprawdz.py

1. panel.html zgadza sie ze zrodlami w web/
2. skladnia Pythona w panel/, tools/ i kiosk/jam-pilot
3. skladnia JavaScriptu: caly skrypt strony i kazdy plik osobno (w przegladarce bez okna)
4. nawiasy klamrowe w kazdym pliku CSS
5. granice miedzy ekranami (granice.py)
6. $('nazwa') w skryptach: element o takim id musi byc na stronie
7. dwie funkcje o tej samej nazwie: caly skrypt strony ma wspolne nazwy, wiec druga po cichu zastapilaby pierwsza
Skladni telewizor.lua nie sprawdza. Kod programu nie jest uruchamiany.
"""
import glob, html, json, os, re, shutil, subprocess, sys, tempfile

import buduj

sys.path.insert(0, os.path.join(buduj.KORZEN, 'panel'))
import granice, jezyk, zaleznosci

K = buduj.KORZEN
PRZEGLADARKI = [r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe', r'C:\Program Files\Microsoft\Edge\Application\msedge.exe',
                r'C:\Program Files\Google\Chrome\Application\chrome.exe', 'chromium', 'google-chrome']
bledy = []


def tekst(p):
    with open(p, encoding='utf-8') as f:
        return f.read()


def python():
    pliki = [p for d in ('panel', 'tools', 'tests') for p in sorted(glob.glob(os.path.join(K, d, '**', '*.py'), recursive=True))] + [os.path.join(K, 'kiosk', 'jam-pilot')]
    for p in pliki:
        try:
            compile(tekst(p), p, 'exec')
        except (SyntaxError, ValueError) as e:
            bledy.append('Python %s, wiersz %s: %s' % (os.path.relpath(p, K), getattr(e, 'lineno', '?'), e))
    print('Python: %d plikow' % len(pliki))


def css(uzyte):
    n = [u for u in uzyte if u.endswith('.css')]
    for u in n:
        t = re.sub(r'/\*.*?\*/|"[^"\n]*"|\'[^\'\n]*\'', '', tekst(os.path.join(buduj.WEB, u)), flags=re.S)
        if t.count('{') != t.count('}'):
            bledy.append('CSS web/%s: %d otwartych i %d zamknietych nawiasow' % (u, t.count('{'), t.count('}')))
    print('CSS: %d plikow' % len(n))


def js(strona, uzyte):
    kod = {'caly skrypt %d strony' % (i + 1): s for i, s in enumerate(re.findall(r'<script[^>]*>(.*?)</script>', strona.decode('utf-8'), re.S))}
    en = jezyk.przetlumacz(strona.decode('utf-8'))
    kod.update({'angielski skrypt %d strony' % (i + 1): s for i, s in enumerate(re.findall(r'<script[^>]*>(.*?)</script>', en, re.S))})
    kod.update({'web/' + u: tekst(os.path.join(buduj.WEB, u)) for u in uzyte if u.endswith('.js')})
    prog = next((p for p in PRZEGLADARKI if os.path.isfile(p) or shutil.which(p)), None)
    if not prog:
        return bledy.append('JavaScript: nie znaleziono Edge, Chrome ani Chromium, wiec skladnia nie jest sprawdzona')
    dane = json.dumps(kod).replace('<', '\\u003c')
    # new Function tylko sprawdza skladnie; kod nie jest wykonywany
    strona_testu = ('<!doctype html><meta charset="utf-8"><pre id="w"></pre><script>const k=%s,z=[];for(const n in k)try{new Function(k[n])}'
                    'catch(e){z.push(n+": "+e.message)}document.getElementById("w").textContent="WYNIK"+JSON.stringify(z)+"KONIEC"</script>' % dane)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        p = os.path.join(t, 'test.html')
        with open(p, 'w', encoding='utf-8') as f:
            f.write(strona_testu)
        r = subprocess.run([prog, '--headless=new', '--disable-gpu', '--no-first-run', '--user-data-dir=' + os.path.join(t, 'profil'), '--dump-dom',
                            'file:///' + p.replace(os.sep, '/').lstrip('/')], capture_output=True, timeout=120)
    m = re.search(r'<pre id="w">WYNIK(.*?)KONIEC</pre>', r.stdout.decode('utf-8', 'replace'), re.S)
    if not m:
        return bledy.append('JavaScript: przegladarka nie zwrocila wyniku')
    bledy.extend('JavaScript ' + x for x in json.loads(html.unescape(m[1])))
    print('JavaScript: %d skryptow' % len(kod))


def powtorzone(uzyte):
    gdzie = {}
    for u in uzyte:
        if u.endswith('.js'):
            for n in re.findall(r'^(?:async )?function (\w+)', tekst(os.path.join(buduj.WEB, u)), re.M):
                gdzie.setdefault(n, []).append(u)
    bledy.extend('JavaScript: funkcja %s jest w kilku miejscach: %s' % (n, ', '.join(l)) for n, l in gdzie.items() if len(l) > 1)


def brakujace(strona):
    t = strona.decode('utf-8')
    sa = set(re.findall(r'''\bid=\\?["']?([A-Za-z][\w-]*)''', t)) | set(re.findall(r'''(?:\bid:\s*|\.id=)['"]([\w-]+)''', t))
    bledy.extend("JavaScript: $('%s'), a takiego elementu nie ma na stronie" % n for n in sorted(set(re.findall(r"\$\('([A-Za-z][\w-]*)'\)", t)) - sa))


if __name__ == '__main__':
    strona, uzyte = buduj.zloz()
    if buduj.czytaj(buduj.WYNIK) != strona:
        bledy.append('panel/panel.html nie zgadza sie z web/; uruchom tools/buduj.py')
    python()
    bledy.extend('Zaleznosci: ' + x for x in zaleznosci.sprawdz()[0])
    bledy.extend('Granice: ' + x for x in granice.sprawdz())
    css(uzyte)
    powtorzone(uzyte)
    brakujace(strona)
    js(strona, uzyte)
    for b in bledy:
        print('BLAD:', b)
    print('NIE WGRYWAC' if bledy else 'WSZYSTKO W PORZADKU')
    sys.exit(bool(bledy))
