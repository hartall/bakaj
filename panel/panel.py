#!/usr/bin/env python3
"""Uruchamia panel: serwer HTTPS na porcie 8090 i zadania w tle. Tylko siec domowa.

Adresy /api sa w bakaj/api/trasy.py, petle w bakaj/jobs/rejestr.py, a zasady dzialania w bakaj/services.
"""
import os
import kopia
if __name__ == '__main__':
    os.umask(0o022)
    kopia.zastosuj()  # przed wczytaniem modulow, ktore trzymaja ustawienia w pamieci
import jezyk  # aktualizuj.py sprawdza nowa wersje przez panel.jezyk, panel.Strona, panel.GET, panel.POST i wiersz PORT = ...
from bakaj.api import serwer, sesje
from bakaj.api.strona import Strona
from bakaj.api.trasy import GET, POST
from bakaj.jobs import rejestr

PORT = 8090

if __name__ == '__main__':
    s = serwer.Serwer(PORT, Strona)
    rejestr.start(sesje.polaczenia)
    s.serve_forever()
