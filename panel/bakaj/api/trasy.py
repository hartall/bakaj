"""Jedyna lista adresow /api. Modul podaje wlasne adresy w slownikach GET i POST, ktore sa tu laczone.

GET:    adres -> f()            odpowiedz to wynik funkcji
POST:   adres -> f(d)           odpowiedz to {"ok": wynik}
GET_Z i POST_Z dostaja jeszcze zadanie: f(z) i f(z, d); z.qb to polaczenie zalogowanej osoby, z.ciasteczka to naglowek Cookie.
Funkcja, ktora chce sama ustalic cala odpowiedz, zwraca Gotowa.
"""
import functools
import setup_tv, premiery, jf, profile_tv, telewizor, ekran, pogoda, waluty
import aktualizacja, aktywnosc, alerty, biblioteka, codziennie, dyski, historia, instalacja, kino, kontenery, kopia, logi, monitor, narzedzia, plany, pliki, pomiary, reczne
import roje, siec, skany, skladniki, smb, torrenty, urzadzenia, wtyczki
from bakaj.api import przekierowanie, sesje
from bakaj.services import dostep, harmonogram, integracje, kopie_ustawien, praca, przeglad, przygotowanie, seriale, tagi, uprawnienia


class Gotowa:
    def __init__(self, dane, typ='application/json', **naglowki):
        self.dane, self.typ, self.naglowki = dane, typ, naglowki


def pulpit():
    return dict(narzedzia.pulpit(), alerty=alerty.trwajace(), prad=wtyczki.pulpit())


def nazwy(z, d):
    spokoj = 60 if d.get('swieze') is True else None
    return praca.uruchom(lambda pisz: (codziennie.przebieg(pisz, spokoj, 'ręczny'), biblioteka.niewazne())[0])


def haslo(z, d):
    return lambda: sesje.sprawdz_haslo(z.qb, d)


GET = {'/api/siec': siec.stan, '/api/pulpit': pulpit, '/api/isp': narzedzia.isp, '/api/zadania': narzedzia.stan_zadan, '/api/smb': smb.stan,
       '/api/dziennik': przeglad.dziennik, '/api/alerty': alerty.stan, '/api/logi': logi.stan, '/api/kopie': kopia.info,
       '/api/postep': praca.postep, '/api/pliki-dyski': pliki.podlaczone, '/api/dostep': dostep.stan, '/api/przygotowanie': przygotowanie.stan, '/api/przygotowanie-postep': przygotowanie.postep, '/api/zajety': przeglad.zajety, '/api/admin-postep': uprawnienia.postep,
       **{'/api/wykres/%g' % h: functools.partial(pomiary.wykres, h) for h in pomiary.ZAKRESY}}

GET_Z = {'/api/stan': lambda z: Gotowa(przeglad.stan(), **urzadzenia.odswiez(z.ciasteczka)),
         '/api/urzadzenia': lambda z: urzadzenia.lista(z.ciasteczka),
         '/api/skladniki': lambda z: skladniki.stan(z.qb),
         '/api/integracje': lambda z: integracje.stan(z.qb),
         '/api/torrenty': lambda z: torrenty.lista(z.qb)}

POST = {'/api/https-redirect': przekierowanie.ustaw, '/api/siec': siec.zmien, '/api/siec-potwierdz': lambda d: siec.potwierdz(), '/api/siec-cofnij': lambda d: siec.cofnij(),
        '/api/speed': narzedzia.start_speed, '/api/skan': narzedzia.start_skan, '/api/porty': narzedzia.start_porty, '/api/smbsiec': narzedzia.start_smbsiec, '/api/smb': smb.zmien,
        '/api/alerty': alerty.ustaw, '/api/alerty-test': alerty.testuj, '/api/alerty-potwierdz': alerty.potwierdz, '/api/logi': logi.wyczysc, '/api/skladniki-sprawdz': skladniki.sprawdz,
        '/api/kopia-sprawdz': kopie_ustawien.sprawdz, '/api/kopia-usun': kopie_ustawien.usun, '/api/kopia-zapisz': kopie_ustawien.zapisz,
        '/api/biblioteka': biblioteka.skanuj, '/api/duplikat': biblioteka.ukryj, '/api/duplikat-usun': biblioteka.usun, '/api/biblioteka-film-usun': biblioteka.usun_film,
        '/api/pliki': pliki.lista, '/api/pliki-rozmiar': pliki.rozmiar, '/api/folder': pliki.utworz,
        '/api/harmonogram': harmonogram.zapisz, '/api/nazwa-podpowiedzi': lambda d: Gotowa(reczne.podpowiedzi(d)), '/api/nazwa-zmien': reczne.zmien,
        **seriale.POST, **integracje.POST, '/api/puste': lambda d: praca.uruchom(praca.bez_filmow), '/api/dyski-smart': lambda d: Gotowa(dyski.smart(d)), '/api/panel-paczka': lambda d: Gotowa(aktualizacja.paczka(), 'application/octet-stream')}

POST_Z = {'/api/tagi': lambda z, d: tagi.zapisz_tagi(z.qb, d.get('tagi')),
          '/api/admin-uruchom': lambda z, d: uprawnienia.uruchom(d, lambda: przeglad.zajety()['powod']),
          '/api/przygotuj-dysk': lambda z, d: przygotowanie.przygotuj(z.qb, d),
          '/api/nazwy': nazwy,
          '/api/integracje-sprawdz': lambda z, d: integracje.sprawdz(z.qb, d),
          '/api/kino-ex-session': lambda z, d: kino.kino_ex.session_settings(z, d),
          '/api/kino-ex-dodaj': lambda z, d: kino.kino_ex.submit(z.qb, d),
          '/api/serial-dodaj': lambda z, d: seriale.dodaj(z.qb, d),
          '/api/torrent-dodaj': lambda z, d: torrenty.dodaj(z.qb, d),
          '/api/torrent-pliki': lambda z, d: torrenty.pliki(z.qb, d),
          '/api/torrent-usun': lambda z, d: torrenty.usun(z.qb, d),
          '/api/kopia-pobierz': lambda z, d: Gotowa(kopie_ustawien.pobierz(d, haslo(z, d)), 'application/octet-stream'),
          '/api/kopia-przywroc': lambda z, d: kopie_ustawien.przywroc(d, haslo(z, d)),
          '/api/aktualizacja-wgraj': lambda z, d: aktualizacja.wgraj(d, haslo(z, d), przeglad.zajety_przed_aktualizacja, kopie_ustawien.zachowaj),
          '/api/aktualizacja-start': lambda z, d: aktualizacja.z_githuba(d, haslo(z, d), przeglad.zajety_przed_aktualizacja, kopie_ustawien.zachowaj),
          '/api/dyski-sprawdz': lambda z, d: dyski.sprawdz_pliki(d, haslo(z, d)),
          '/api/dyski-zastosuj': lambda z, d: dyski.zastosuj(d, haslo(z, d)),
          '/api/instalacja': lambda z, d: instalacja.zlec(d, haslo(z, d), przeglad.zajety_przed_instalacja, kopie_ustawien.zachowaj),
          '/api/tv-selftest-start': lambda z, d: setup_tv.start(d, z.qb),
          '/api/urzadzenia-usun': lambda z, d: sesje.usun_urzadzenie(z.qb, d, z.ciasteczka),
          '/api/wyloguj': lambda z, d: Gotowa({'ok': 'Wylogowano.'}, Set_Cookie=sesje.wyloguj(z.qb, z.ciasteczka))}

for _m in (setup_tv, premiery, jf, profile_tv, telewizor, ekran, pogoda, waluty, aktualizacja, aktywnosc, dyski, historia, instalacja, kino, kontenery, monitor, plany, roje, skany, wtyczki):
    GET.update(_m.GET)
    POST.update(_m.POST)

# Odtwarzanie filmow: te adresy dzialaja tylko dla przegladarki telewizora, ktora dziala na samym Raspberry Pi (adres 127.0.0.1).
# Telefon i komputer nie odtwarzaja filmow. Grafiki z /api/jf-v dostaja wszystkie ekrany (jf.strumien).
TYLKO_TELEWIZOR = {'/api/jf-odtworz', '/api/jf-postep', '/api/jf-sasiednie', '/api/tv-profil', '/api/tv-profile', '/api/tv-profil-wybierz', *telewizor.POST, *ekran.POST}

# Jedyne adresy, z ktorych korzysta profil ograniczony na telewizorze (profile_tv.py). Nowy adres jest dla niego zamkniety, dopoki nie trafi tutaj.
DZIECKO_GET = {'/api/stan', '/api/biblioteka', '/api/tv-background'}  # oprocz tego grafiki: /api/plakat/ i /api/jf-v/
DZIECKO = (TYLKO_TELEWIZOR - set(ekran.POST) | {'/api/jf-stan', '/api/jf-film', '/api/jf-podobne', '/api/jf-moje', '/api/jf-ulubiony', '/api/jf-obejrzany',
                              '/api/pogoda', '/api/waluty'})

# Najwiekszy rozmiar zadania zalogowanej osoby; pozostale adresy i osoby niezalogowane: 64 KB
ROZMIAR = {'/api/torrent-dodaj': 15_000_000, '/api/aktualizacja-sprawdz': 15_000_000, '/api/tv-background': 2_800_000,
           '/api/kopia-sprawdz': 60_000_000}  # base64 z pliku do 40 MB
