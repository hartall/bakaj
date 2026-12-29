#!/usr/bin/env python3
"""Wszystkie testy, do osmiu naraz: python tools/testy.py"""
import concurrent.futures, os, subprocess, sys, unittest

KORZEN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def lista(zestaw):
    for t in zestaw:
        yield from lista(t) if isinstance(t, unittest.TestSuite) else [t.id()]


def uruchom(nazwy):
    r = subprocess.run([sys.executable, '-B', '-m', 'unittest', *nazwy], cwd=KORZEN, capture_output=True, text=True, encoding='utf-8', errors='replace',
                       env=dict(os.environ, PYTHONIOENCODING='utf-8'))
    return nazwy, r.returncode, r.stderr


if __name__ == '__main__':
    sys.path.insert(0, KORZEN)
    sys.stderr = open(os.devnull, 'w')  # komunikaty watkow panelu przy samym wczytywaniu testow
    wszystkie = list(lista(unittest.defaultTestLoader.loadTestsFromNames(
        ['tests.' + n[:-3] for n in sorted(os.listdir(os.path.join(KORZEN, 'tests'))) if n.startswith('test_') and n.endswith('.py')])))
    wolne = [n for n in wszystkie if '.Instalacja.' in n or '.Start.' in n]  # kazdy ma wlasny folder, port i proces, a glownie czeka
    grupy = [[n] for n in wolne] + [[n for n in wszystkie if n not in wolne]]
    with concurrent.futures.ThreadPoolExecutor(8) as p:
        wyniki = list(p.map(uruchom, grupy))
    for nazwy, kod, tekst in wyniki:
        if kod:
            print('NIEUDANE:', ', '.join(nazwy), '\n' + tekst[-3000:])
    zle = sum(bool(k) for _, k, _ in wyniki)
    print('Testy: %d, %s' % (len(wszystkie), 'grupy z bledem: %d' % zle if zle else 'wszystkie przeszly'), flush=True)
    os._exit(bool(zle))