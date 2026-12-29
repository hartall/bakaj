"""Pobieranie i przywracanie ustawien. Sam format kopii i podmiana plikow przy starcie sa w kopia.py."""
import base64, binascii, hashlib, os, subprocess, sys, threading, time
import aktualizacja, instalacja, kopia
from bakaj.core.bledy import Blad
from bakaj.services import harmonogram, kopiowanie, praca

USLUGA = 'media-panel'
podglad = {}  # ostatnio sprawdzona kopia z komputera: id -> (czas, opis, pliki)


def zachowaj():
    return kopia.zachowaj(harmonogram.odczytaj())


def zapisz(d):
    return 'Zapisano kopię.' if zachowaj() else ''


def usun(d):
    kopia.usun(d.get('id'))
    return 'Usunięto kopię.'


def pobierz(d, haslo):
    """Bez hasel plik jest zwykly. Z haslami zawsze zaszyfrowany i po podaniu hasla do panelu, ktore sprawdza haslo()."""
    tajne = d.get('tajne') is True
    if tajne:
        if len(str(d.get('haslo_pliku') or '')) < kopia.MIN_HASLO:
            raise Blad('Hasło do pliku musi mieć co najmniej %d znaków.' % kopia.MIN_HASLO)
        haslo()
    b = kopia.zrob(tajne, harmonogram.odczytaj())
    if tajne:
        b = kopia.szyfruj(b, str(d['haslo_pliku']))
    if len(b) > kopia.MAKS:
        raise Blad('Kopia ma ponad 40 MB. Najpierw wyczyść część logów w zakładce Logi.')
    return b


def sprawdz(d):
    try:
        b = base64.b64decode(str(d.get('tresc') or ''), validate=True)
    except (binascii.Error, ValueError):
        raise Blad('Plik dotarł uszkodzony. Spróbuj jeszcze raz.')
    if not b or len(b) > kopia.MAKS:
        raise Blad('Wybierz plik kopii, najwyżej 40 MB.')
    if b.startswith(kopia.MAGIA) and not d.get('haslo_pliku'):
        return {'zaszyfrowana': True}
    opis, z = kopia.otworz(b, str(d.get('haslo_pliku') or ''))
    i = hashlib.sha256(b).hexdigest()
    podglad.clear()
    podglad[i] = (time.time(), opis, z)
    return {'id': i, 'kiedy': opis['kiedy'], 'panel': str(opis.get('panel') or '')[:20], 'tajne': bool(opis.get('tajne')), 'plikow': len(z), 'rozmiar': sum(map(len, z.values()))}


def _restart_panelu():
    time.sleep(1)
    if subprocess.run(['systemctl', '--user', '--no-block', 'restart', USLUGA], capture_output=True).returncode:
        os._exit(1)  # systemd uruchomi panel ponownie


def przywroc(d, haslo):
    haslo()
    if d.get('kopia'):
        opis, z = kopia.otworz(kopia.czytaj_kopie(d['kopia']))
    else:
        x = podglad.get(d.get('id'))
        if not x or time.time() - x[0] > 900:
            raise Blad('Wybierz plik jeszcze raz.')
        opis, z = x[1:]
    if praca.stan['trwa'] or kopiowanie.do_zrobienia():
        raise Blad('Panel właśnie kopiuje film albo sprawdza nazwy. Spróbuj, gdy skończy.')
    if aktualizacja.wynik().get('stan') == 'trwa' or instalacja.trwa():
        raise Blad('Trwa aktualizacja. Spróbuj, gdy się skończy.')
    kopia.przygotuj(z, harmonogram.odczytaj())
    podglad.clear()
    try:
        if isinstance(opis.get('harmonogram'), dict):
            harmonogram.zapisz(opis['harmonogram'])
    except Blad as e:
        print('kopia, harmonogram: %s' % e, file=sys.stderr, flush=True)
    threading.Thread(target=_restart_panelu, daemon=True).start()
    return 'Przywracam ustawienia. Panel uruchomi się ponownie.'
