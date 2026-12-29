"""Dane zebrane z kilku miejsc: pierwszy odczyt strony, dziennik i to, czy panel jest czyms zajety."""
import os, shutil
import aktualizacja, biblioteka, codziennie, dyski, instalacja, kino, kopia, narzedzia, pliki, reczne, smb, telewizor
from bakaj.core.sciezki import DYSK
from bakaj.services import harmonogram, praca, przygotowanie, tagi, uprawnienia
from bakaj.services.kopiowanie import KLOG, do_zrobienia, zadania


def koncowka(p, ile=40):
    try:
        with open(p, 'rb') as f:
            f.seek(max(0, os.path.getsize(p) - 20000))
            return f.read().decode('utf-8', 'replace').splitlines()[-ile:]
    except OSError:
        return []


def stan():
    jest = codziennie.dysk_jest()
    return {'tagi': [dict(t, tag=n) for n, t in tagi.tagi().items()], 'foldery': tagi.foldery_dysku() if jest else [],
            'harmonogram': harmonogram.odczytaj(), 'dysk': jest,
            'wolne': round(shutil.disk_usage(DYSK).free / 1e9) if jest else None,
            'kolejka': len(zadania()), 'kopiowanie': koncowka(KLOG), 'nazwy': koncowka(codziennie.LOG, 200), 'do_zmiany': reczne.lista(), 'duplikaty': biblioteka.ile(),
            'kino': kino.nowe(), 'wolne_hotfoldery': pliki.wolne_hotfoldery()}


def dziennik():
    return narzedzia.dziennik(narzedzia.z_pliku(KLOG, 'torrenty'), narzedzia.z_pliku(codziennie.LOG, 'nazwy'), smb.logi())


def powod():
    """Praca, ktorej nie wolno przerwac restartem panelu, jednym zdaniem; '' gdy panel jest wolny."""
    return dyski.opis_pracy() or ('Trwa przygotowanie dysku do pracy z BAKAJ.' if przygotowanie.stan_pracy['trwa'] else '') or ('Trwa zmiana ustawień administratora.' if uprawnienia.stan_pracy['trwa'] else '') or ('Trwa kopiowanie filmu do biblioteki.' if do_zrobienia() else 'Trwa sprawdzanie nazw albo folderów z filmami.' if praca.stan['trwa'] else '')


def zajety_przed_aktualizacja():
    return powod() or ('Trwa instalowanie aktualizacji systemu albo programu.' if instalacja.trwa() else '')


def zajety():
    """Dla alertu przed aktualizacja: powod i to, czy mozna go przerwac z panelu (skan albo test predkosci dysku)."""
    p = zajety_przed_aktualizacja() or ('Na telewizorze trwa film.' if telewizor.stan({})['gra'] else '')
    return {'powod': p, 'przerwij': dyski.praca['typ'] if p and dyski.trwa() and dyski.praca.get('typ') in ('skan', 'predkosc') else ''}


def zajety_przed_instalacja():
    return powod() or ('Trwa aktualizacja panelu.' if aktualizacja.wynik().get('stan') == 'trwa' else 'Trwa przywracanie ustawień.' if kopia.stan_pliku().get('stan') in ('czeka', 'proba') else '')
