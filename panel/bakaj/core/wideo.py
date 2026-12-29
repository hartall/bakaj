"""Ktore pliki sa filmem, a ktore zwiastunem, probka albo dodatkiem."""
import os, re

WIDEO = r'\.(mkv|mp4|avi|m4v|mov|ts|m2ts|wmv|mpg|mpeg|webm)$'
DODATKI = re.compile(r'(^|[\W_])(sample|trailer|zwiastun|(cd|dis[ck])[ ._-]?[2-9])([\W_]|$)', re.I)
KATALOGI = {'@eadir', 'sample', 'samples', 'extras', 'featurettes', 'trailers', 'behind the scenes'}
FILM = re.compile(WIDEO[:-1] + r'$|\.(iso|img|vob|m2ts|flv|divx|rmvb|ogm|ogv|3gp|asf|strm)$', re.I)
PLYTA = re.compile(r'\.(vob|m2ts)$', re.I)  # pocieta plyta: wiele plikow, jeden film


def wideo(p):
    """Glowne pliki filmowe w folderze (albo sam plik), bez zwiastunow i probek."""
    if not os.path.isdir(p):
        return [p]
    w = []
    for g, kat, pliki in os.walk(p):
        kat[:] = [k for k in kat if k.lower() not in KATALOGI and k[0] != '.']
        for n in pliki:
            if n[0] != '.' and FILM.search(n):
                x = os.path.join(g, n)
                w.append((os.path.getsize(x), x))
    if w and all(PLYTA.search(x) for _, x in w):
        w = [max(w)]
    if len(w) > 1:
        naj = max(w)[0]
        w = [(r, x) for r, x in w if r >= naj / 10 and not DODATKI.search(os.path.basename(x))] or [max(w)]
    return sorted(x for _, x in w)
