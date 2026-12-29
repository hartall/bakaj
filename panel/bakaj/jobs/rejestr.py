"""Jedyna lista tego, co dziala w tle przez caly czas pracy panelu. Nowa petla ma byc dopisana tutaj."""
import sys, threading, time
import alerty, ekran, historia, jf, kino, kopia, logi, monitor, narzedzia, plany, pomiary, premiery, roje, siec, wtyczki
from bakaj.services import kopiowanie


def kolejka():
    while True:
        try:
            kopiowanie.obsluz_kolejke()
        except Exception as e:
            print('kolejka: %r' % e, file=sys.stderr, flush=True)
            time.sleep(60)
        time.sleep(5)


def start(polaczenia):
    """polaczenia() zwraca qBittorrenty zalogowanych osob; bez nich nie da sie sledzic pobieranych torrentow."""
    historia.start()
    roje.start()
    petle = {'kino': kino.petla, 'lista zyczen': kino.kino_ex.loop, 'premiery': premiery.petla, 'jellyfin': jf.petla, 'roje': lambda: roje.petla(polaczenia),
             'kolejka': kolejka, 'siec': siec.pilnuj, 'kopia': kopia.potwierdz, 'logi': logi.pilnuj, 'monitor': monitor.petla, 'wtyczki': wtyczki.petla, 'plany': plany.petla, 'ekran': ekran.przy_starcie}
    alerty.start()
    narzedzia.odbiorcy += [pomiary.dodaj, alerty.sprawdz]
    for nazwa, f in petle.items():
        threading.Thread(target=f, name=nazwa, daemon=True).start()
