"""Filmy bez nazwy "Tytul (rok)": lista, podpowiedzi z TMDB i reczna zmiana nazwy."""
import os, re, time
import biblioteka, codziennie, nazwij
from bakaj.core.bledy import Blad
from bakaj.storage import jsony

DOBRA = re.compile(r'.+ \((19|20)\d\d\)')


def lista():
    if not codziennie.dysk_jest():
        return []
    stan, wynik = jsony.wczytaj(codziennie.STAN, {}), []
    for f in codziennie.foldery():
        try:
            for n, p in codziennie.pozycje(os.path.join(codziennie.DYSK, f)):
                plik = not os.path.isdir(p)
                wpis = stan.get(str(os.lstat(p).st_ino))
                if wpis == codziennie.RECZNE or (DOBRA.fullmatch(n) and not plik):
                    continue
                if codziennie.kilka_filmow(p):
                    powod = 'W folderze jest kilka filmów, więc skan nie zmienia jego nazwy. Możesz ją zostawić albo wpisać własną.'
                elif not wpis:
                    powod = 'Nowy, jeszcze niesprawdzony. Panel zrobi to przy najbliższym skanie.'
                elif wpis == 'gotowe':
                    powod = 'Następny skan spróbuje znaleźć polski tytuł. Możesz też wpisać nazwę ręcznie.'
                elif 'istnieje juz: ' in wpis:
                    powod = 'Masz już ten film w folderze „%s”. Porównaj kopie w zakładce „Duplikaty”.' % wpis.split('istnieje juz: ', 1)[1]
                else:
                    powod = wpis[len(n) + 2:] if wpis.startswith(n + ': ') else wpis
                    powod = 'Skan nie zmienił nazwy: %s.' % powod
                wynik.append({'folder': f, 'nazwa': n, 'plik': plik, 'powod': powod})
        except OSError:
            continue
    return wynik


def znajdz(d):
    """Tylko pozycja, ktora naprawde lezy w sprawdzanym folderze."""
    f, n = d.get('folder'), d.get('nazwa')
    if not codziennie.dysk_jest():
        raise Blad('Dysk nie jest podłączony.')
    if f in codziennie.foldery():
        katalog = os.path.join(codziennie.DYSK, f)
        try:
            for x, p in codziennie.pozycje(katalog):
                if x == n:
                    return f, katalog, n, p
        except OSError:
            pass
    raise Blad('Tego filmu nie ma już w folderze. Odśwież stronę.')


def podpowiedzi(d):
    tekst = str(d.get('szukaj') or '').strip()[:200]
    if tekst:
        m = re.fullmatch(r'(.*\S)[\s(]+((?:19|20)\d\d)\)?', tekst)
        kand, rok = ([m[1]], int(m[2])) if m else ([tekst], None)
    else:
        _, _, n, _ = znajdz(d)
        try:
            kand, rok = nazwij.rozbierz(n)
        except nazwij.Niepewne:
            t = re.sub(nazwij.WIDEO, '', n, flags=re.I)
            t = re.sub(r'\[[^\]]*\]|(19|20)\d\d', ' ', nazwij.JAKOSC.split(t)[0])
            kand, rok = [re.sub(r'[\s._-]+', ' ', t).strip() or n], None
    wynik = []
    try:
        for k in kand[:3]:
            wynik = nazwij.propozycje(k, rok)
            if wynik:
                break
    except nazwij.Niepewne as e:
        raise Blad('Nie udało się pobrać podpowiedzi (%s). Nazwę możesz wpisać ręcznie.' % e)
    return {'tytul': kand[0] + (' (%d)' % rok if rok else ''), 'filmy': wynik}


def zmien(d):
    try:
        with codziennie.blokada(czekaj=False):
            f, katalog, n, p = znajdz(d)
            stan = jsony.wczytaj(codziennie.STAN, {})
            if d.get('zostaw') is True:
                ok = 'Nazwa „%s” zostaje. Panel nie będzie o nią więcej pytał.' % n
                codziennie.log('ZOSTAWIONO w %s: "%s"' % (f, n))
            else:
                nowa = nazwij.czysta(str(d.get('nowa') or ''))
                if not nowa or nowa[0] in '.@#' or len(nowa.encode()) > 200:
                    raise Blad('Wpisz prawidłową nazwę, np. Diuna (2021).')
                if nowa == n:
                    raise Blad('Film ma już taką nazwę. Wpisz inną albo kliknij „Zostaw tę nazwę”.')
                if time.time() - codziennie.ostatnia_zmiana(p) < 60:
                    raise Blad('Ten film zmienił się przed chwilą, może się jeszcze kopiować. Spróbuj za minutę.')
                stan.pop(str(os.lstat(p).st_ino), None)
                p = codziennie.zmien(katalog, n, p, nowa)
                codziennie.log('ZMIENIONO RĘCZNIE w %s: "%s" -> "%s"' % (f, n, nowa))
                ok = 'Zmieniono nazwę na „%s”.' % nowa
            stan[str(os.lstat(p).st_ino)] = codziennie.RECZNE
            jsony.zapisz(codziennie.STAN, stan)
            biblioteka.niewazne()
            return ok
    except BlockingIOError:
        raise Blad('Trwa sprawdzanie nazw. Spróbuj, gdy się skończy.')
    except nazwij.Niepewne:
        raise Blad('W folderze „%s” jest już „%s”. To pewnie druga kopia tego samego filmu, porównaj je w zakładce „Duplikaty”.' % (f, nowa))
    except OSError as e:
        raise Blad('Nie udało się zmienić nazwy: %s.' % e.strerror)
