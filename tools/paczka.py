#!/usr/bin/env python3
"""Paczka do wgrania w Ustawienia -> Aktualizacja systemu: python tools/paczka.py

Najpierw uruchamia tools/sprawdz.py. Zawartosc wybiera ta sama lista, z ktorej korzysta aktualizator (panel/aktualizuj.py).
"""
import io, os, re, subprocess, sys, tarfile

import buduj

PANEL = os.path.join(buduj.KORZEN, 'panel')
sys.path.insert(0, PANEL)
import aktualizuj


def zbuduj(cel):
    with tarfile.open(cel, 'w:gz') as t:
        for n in aktualizuj.wszystkie(PANEL):
            b = buduj.czytaj(aktualizuj.gdzie(PANEL, n))
            i = tarfile.TarInfo('panel-mediow/' + n)
            i.size, i.mode, i.mtime = len(b), 0o755 if n.endswith('.sh') else 0o644, int(os.path.getmtime(aktualizuj.gdzie(PANEL, n)))
            t.addfile(i, io.BytesIO(b))


if __name__ == '__main__':
    if subprocess.run([sys.executable, '-B', os.path.join(buduj.KORZEN, 'tools', 'sprawdz.py')]).returncode:
        raise SystemExit('Paczki nie zbudowano.')
    wersja = re.search(rb"const panelReleases=\[\s*\['([\d.]+)'", buduj.czytaj(buduj.WYNIK))[1].decode()
    os.makedirs(os.path.join(buduj.KORZEN, 'dist'), exist_ok=True)
    cel = os.path.join(buduj.KORZEN, 'dist', 'bakaj-%s.tar.gz' % wersja)
    zbuduj(cel)
    print('Paczka: %s, %.1f MB (limit panelu 10 MB)' % (cel, os.path.getsize(cel) / 1e6))
