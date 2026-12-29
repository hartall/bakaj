#!/usr/bin/env python3
"""Kontrola modulow panelu bez ich uruchamiania: python tools/zaleznosci.py [--mapa]

1. nazwy, ktorych nikt nie zdefiniowal (literowka albo zapomniany import)
2. odwolania modul.nazwa do czegos, czego modul nie ma
3. warstwy (WARSTWY): kazda korzysta tylko z siebie i z nizszych; core, storage i integrations nie znaja modulow lezacych obok panel.py,
   a te moduly nie znaja jobs ani api
4. kola zaleznosci, liczac importy wewnatrz funkcji
"""
import ast, builtins, os, symtable, sys

PANEL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'panel')
# Kolo przechodzi przez kino_ex (Lista zyczen), ktorego nie wolno zmieniac. Wieksze kolo ani zadne nowe nie przejdzie.
ZNANE_KOLA = [{'kino', 'kino_ex', 'roje', 'torrenty'}]
WARSTWY = ('core', 'storage', 'integrations', 'services', 'jobs', 'api')
STALE = set(dir(builtins)) | {'__file__', '__name__', '__doc__', '__builtins__', '__spec__'}


def warstwa(m):
    """Numer warstwy albo None dla modulu obok panel.py."""
    return WARSTWY.index(m.split('.')[1]) if m.startswith('bakaj.') else None


def wolno(kto, co):
    a, b = warstwa(kto), warstwa(co)
    if kto == 'panel':
        return True
    if a is None:
        return b is None or b < 4
    return a >= 3 if b is None else b <= a


def moduly(panel=PANEL):
    w = {}
    for d, podfoldery, pliki in os.walk(panel):
        if d == panel:
            podfoldery[:] = [x for x in podfoldery if x == 'bakaj']
        for n in pliki:
            if n.endswith('.py'):
                p = os.path.join(d, n)
                m = os.path.relpath(p, panel)[:-3].replace(os.sep, '.').removesuffix('.__init__')
                with open(p, encoding='utf-8') as f:
                    w[m] = ast.parse(f.read()), p
    return w


def importy(drzewo, znane):
    """(modul, nazwa lokalna) z calego pliku oprocz bloku uruchamianego jako program."""
    def wezly(w):
        for x in ast.iter_child_nodes(w):
            if isinstance(x, ast.If) and isinstance(x.test, ast.Compare) and getattr(x.test.left, 'id', '') == '__name__':
                continue
            yield x
            yield from wezly(x)
    for x in wezly(drzewo):
        if isinstance(x, ast.Import):
            for a in x.names:
                if a.name in znane:
                    yield a.name, a.asname or a.name
        elif isinstance(x, ast.ImportFrom):
            for a in x.names:
                pelna = '%s.%s' % (x.module, a.name)
                if pelna in znane:
                    yield pelna, a.asname or a.name
                elif x.module in znane:
                    yield x.module, None


def globalne(drzewo):
    """Nazwy, ktore modul ma po wczytaniu, takze ustawiane przez global."""
    w = {a.asname or a.name.split('.')[0] for x in ast.walk(drzewo) if isinstance(x, (ast.Import, ast.ImportFrom)) for a in x.names}
    w |= {x.name for x in drzewo.body if isinstance(x, (ast.FunctionDef, ast.ClassDef))}
    w |= {n for x in ast.walk(drzewo) if isinstance(x, ast.Global) for n in x.names}
    for x in drzewo.body:
        if not isinstance(x, (ast.FunctionDef, ast.ClassDef)):
            w |= {y.id for y in ast.walk(x) if isinstance(y, ast.Name) and isinstance(y.ctx, ast.Store)}
            w |= {y.name for y in ast.walk(x) if isinstance(y, (ast.FunctionDef, ast.ClassDef, ast.ExceptHandler))}
    return w


def kola(graf):
    nr, dol, stos, w = {}, {}, [], []

    def idz(x):
        nr[x] = dol[x] = len(nr)
        stos.append(x)
        for y in graf[x]:
            if y not in nr:
                idz(y)
                dol[x] = min(dol[x], dol[y])
            elif y in stos:
                dol[x] = min(dol[x], nr[y])
        if dol[x] == nr[x]:
            k = set()
            while x not in k:
                k.add(stos.pop())
            if len(k) > 1:
                w.append(k)
    for x in graf:
        if x not in nr:
            idz(x)
    return w


def sprawdz(panel=PANEL):
    m, bledy, graf = moduly(panel), [], {}
    nazwy = {n: globalne(d) for n, (d, _) in m.items()}
    for n, (drzewo, plik) in sorted(m.items()):
        lista = list(importy(drzewo, m))
        graf[n] = {x for x, _ in lista}
        for x in graf[n]:
            if not wolno(n, x):
                bledy.append('%s nie moze importowac %s' % (n, x))
        with open(plik, encoding='utf-8') as f:
            tabele = [symtable.symtable(f.read(), plik, 'exec')]
        for t in tabele:
            tabele += t.get_children()
            for s in t.get_symbols():
                if s.is_referenced() and s.is_global() and s.get_name() not in nazwy[n] | STALE:
                    bledy.append('%s: nieznana nazwa %s (w %s)' % (n, s.get_name(), t.get_name()))
        alias = {l: x for x, l in lista if l}
        zaslonione = {a.arg for x in ast.walk(drzewo) if isinstance(x, ast.arguments) for a in x.args + x.kwonlyargs} | {
            x.id for x in ast.walk(drzewo) if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store)}
        for x in ast.walk(drzewo):
            if isinstance(x, ast.Attribute) and isinstance(x.value, ast.Name) and x.value.id in alias and x.value.id not in zaslonione:
                cel = alias[x.value.id]
                if x.attr not in nazwy[cel] and not x.attr.startswith('__') and '%s.%s' % (cel, x.attr) not in m:
                    bledy.append('%s, wiersz %d: %s nie ma %s' % (n, x.lineno, cel, x.attr))
            elif isinstance(x, ast.ImportFrom) and x.module in m:
                bledy += ['%s: %s nie ma %s' % (n, x.module, a.name) for a in x.names if a.name not in nazwy[x.module] and '%s.%s' % (x.module, a.name) not in m]
    for k in kola(graf):
        if not any(k <= z for z in ZNANE_KOLA):
            bledy.append('kolo zaleznosci: ' + ', '.join(sorted(k)))
    return bledy, graf


if __name__ == '__main__':
    bledy, graf = sprawdz(next((a for a in sys.argv[1:] if a[0] != '-'), PANEL))
    if '--mapa' in sys.argv:
        for n, x in sorted(graf.items()):
            print('%-26s %s' % (n, ' '.join(sorted(x))))
    print('\n'.join(bledy) or 'Zaleznosci w porzadku: %d modulow' % len(graf))
    sys.exit(bool(bledy))
