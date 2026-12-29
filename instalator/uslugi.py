"""qBittorrent, Jellyfin oraz foldery i tagi: wszystko przez ich API i moduly panelu, bez otwierania przegladarki.

Kazda funkcja moze zostac uruchomiona drugi raz: sprawdza, co juz jest, i dorabia tylko reszte.
"""
import http.client, json, os, re, sys, time, unicodedata
from okna import Blad, pisz

DOROSLI, DZIECI = 'Dorosli', 'Dzieci'
RODZIC, DZIECKO = 'Rodzic', 'Dziecko'


# ---------- plan folderow ----------
def plan(z_dziecmi, dorosli=DOROSLI, dzieci=DZIECI):
    """[{tag, cel, tytul, rodzaj, dziecko}]. Nazwa tagu jest tez nazwa hotfolderu."""
    w = []
    for grupa, dziecko in ((dorosli, False), (dzieci, True)) if z_dziecmi else (('', False),):
        for rodzaj, nazwa in (('movies', 'Filmy'), ('tvshows', 'Seriale')):
            w.append({'tag': grupa + '-' + nazwa if grupa else nazwa, 'cel': grupa + '/' + nazwa if grupa else nazwa,
                      'tytul': '%s (%s)' % (nazwa, grupa) if grupa else nazwa, 'rodzaj': rodzaj, 'dziecko': dziecko})
    return w


def nazwa_grupy(t):
    """Nazwa folderu bez polskich liter, bo te same litery Windows i Mac zapisuja roznie. Zla nazwa: None."""
    t = unicodedata.normalize('NFKD', t.strip().replace('ł', 'l').replace('Ł', 'L')).encode('ascii', 'ignore').decode()
    return t if re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9 _-]{0,18}[A-Za-z0-9])?', t) and t.lower() not in ('pobrane', 'lost+found') else None


# ---------- moduly panelu ----------
def moduly(panel):
    if panel not in sys.path:
        sys.path.insert(0, panel)
    from bakaj.integrations import jellyfin, qbittorrent
    from bakaj.services import tagi
    return jellyfin, qbittorrent, tagi


# ---------- qBittorrent ----------
def tymczasowe(dziennik):
    m = re.findall(r'temporary password is provided for this session:\s*(\S+)', dziennik, re.I)
    return m[-1] if m else None


def qbittorrent(panel, compose, login, haslo):
    """Ustawia login, haslo i kopiowanie po pobraniu. Zwraca zalogowane polaczenie."""
    _, qbit, _ = moduly(panel)
    koniec, blad, odmowy = time.monotonic() + 180, '', 0
    while time.monotonic() < koniec:
        haslo_tmp = tymczasowe(compose('logs', '--no-color', '--no-log-prefix', 'qbittorrent', tajne=True, wolno=True))
        # najpierw wlasne: po ponowieniu kroku tymczasowe juz nie dziala. Malo prob, bo qBittorrent blokuje po kilku zlych.
        for l, h in ((login, haslo), ('admin', haslo_tmp)):
            if not h:
                continue
            try:
                qb = qbit.QBit(l, h)
            except Exception as e:
                blad = str(e)
                continue
            qb('app/setPreferences', {'json': json.dumps({
                'web_ui_username': login, 'web_ui_password': haslo, 'save_path': '/downloads', 'listen_port': 6881,
                'autorun_enabled': True, 'autorun_program': '/config/kopiuj.sh "%G" "%F"'})})
            return qbit.QBit(login, haslo)
        odmowy += 'Zły login' in blad
        if odmowy >= 2 or 'zablokował' in blad:
            raise Blad('qBittorrent nie przyjmuje hasła. Jeśli był już ustawiony, uruchom instalator jeszcze raz i podaj jego obecny login i hasło.')
        time.sleep(3)
    raise Blad('qBittorrent nie uruchomił się. %s' % blad)


def tagi(panel, qb, lista):
    """Foldery na dysku, tagi i hotfoldery. Istniejacych ustawien nie rusza."""
    _, _, t = moduly(panel)
    if t.tagi():
        pisz('   Tagi są już ustawione, zostają bez zmian.')
        return
    try:
        pisz('   ' + t.zapisz_tagi(qb, [{'tag': x['tag'], 'cel': x['cel'], 'nazwy': x['rodzaj'] == 'movies', 'hotfolder': True} for x in lista]))
    except t.Blad as e:
        raise Blad(str(e))


# ---------- Jellyfin ----------
def zapytaj(metoda, sciezka, dane=None):
    """(kod, tresc) z Jellyfina, bez logowania. Kod 0: nie odpowiada."""
    c = http.client.HTTPConnection('127.0.0.1', 8096, timeout=30)
    try:
        c.request(metoda, sciezka, None if dane is None else json.dumps(dane), {'Content-Type': 'application/json', 'Accept': 'application/json'})
        r = c.getresponse()
        b = r.read()
        try:
            return r.status, json.loads(b) if b else {}
        except ValueError:
            return r.status, {}
    except (OSError, http.client.HTTPException):
        return 0, {}
    finally:
        c.close()


def czekaj_na_jellyfina(ile=600):
    """/System/Info/Public odpowiada juz w trakcie startu, a te dwa adresy dopiero po nim."""
    koniec = time.monotonic() + ile
    while time.monotonic() < koniec:
        if zapytaj('GET', '/Branding/Configuration')[0] == 200:
            kod, x = zapytaj('GET', '/System/Info/Public')
            if kod == 200 and 'StartupWizardCompleted' in x:
                return x['StartupWizardCompleted'] is True
        time.sleep(3)
    raise Blad('Jellyfin nie uruchomił się w ciągu %d minut.' % (ile // 60))


def kreator(login, haslo):
    """To samo, co kreator pierwszego uruchomienia w przegladarce."""
    def krok(metoda, sciezka, dane=None, tez=()):
        kod, _ = zapytaj(metoda, sciezka, dane)
        if not 200 <= kod < 300 and kod not in tez:
            raise Blad('Jellyfin nie przyjął ustawień początkowych (%s, kod %d).' % (sciezka, kod))
    krok('POST', '/Startup/Configuration', {'ServerName': 'BAKAJ', 'UICulture': 'pl', 'MetadataCountryCode': 'PL', 'PreferredMetadataLanguage': 'pl'})
    krok('GET', '/Startup/User')  # dopiero to zapytanie tworzy pierwsze konto
    krok('POST', '/Startup/User', {'Name': login, 'Password': haslo}, tez=(403,))  # 403: haslo ustawiono przy poprzedniej probie
    krok('POST', '/Startup/RemoteAccess', {'EnableRemoteAccess': True})
    krok('POST', '/Startup/Complete')


def jellyfin(panel, login, haslo, lista, haslo_dziecka=''):
    """Konto administratora, polaczenie z BAKAJ, biblioteki i konto dziecka, ktore widzi tylko swoje biblioteki."""
    jf, _, _ = moduly(panel)
    if not czekaj_na_jellyfina():
        kreator(login, haslo)
        czekaj_na_jellyfina()
    try:
        jf.jako(None)
        d = jf.zapisane()
        if d.get('token'):  # stary token (np. sprzed ponownej instalacji) zablokowalby logowanie
            jf.jako({'urzadzenie': d['urzadzenie']})
        try:
            r = jf.api('POST', '/Users/AuthenticateByName', {'Username': login, 'Pw': haslo})
        except jf.Blad as e:
            raise Blad('Jellyfin nie przyjmuje loginu „%s” i podanego hasła. Jeśli był już ustawiony, podaj w instalatorze jego obecne hasło.' % login
                       if 'Połącz' in str(e) else str(e))
        jf.jako(None)
        jf.zapamietaj(r['AccessToken'], r['User']['Id'])
        pisz('   Jellyfin: konto %s połączone z BAKAJ.' % login)
        gdzie = biblioteki(jf, lista)
        if any(x['dziecko'] for x in lista):
            konto_dziecka(jf, [gdzie[x['cel']] for x in lista if x['dziecko']], haslo_dziecka)
        jf.api('POST', '/Library/Refresh')
    except jf.Blad as e:
        raise Blad(str(e))
    finally:
        jf.jako(None)


def biblioteki(jf, lista):
    """Zaklada brakujace biblioteki. Zwraca {folder: identyfikator}."""
    def obecne():
        return {m[len('/media/'):].strip('/'): b.get('ItemId') for b in jf.api('GET', '/Library/VirtualFolders') for m in b.get('Locations') or [] if m.startswith('/media/')}
    jest = obecne()
    for x in lista:
        if x['cel'] not in jest:
            jf.api('POST', '/Library/VirtualFolders', {'LibraryOptions': {'PreferredMetadataLanguage': 'pl', 'MetadataCountryCode': 'PL', 'EnableRealtimeMonitor': True}},
                   timeout=60, name=x['tytul'], collectionType=x['rodzaj'], paths='/media/' + x['cel'], refreshLibrary='false')
            pisz('   Jellyfin: biblioteka „%s”.' % x['tytul'])
    for _ in range(20):  # identyfikator pojawia sie chwile po utworzeniu
        jest = obecne()
        if all(jest.get(x['cel']) for x in lista):
            return jest
        time.sleep(2)
    raise Blad('Jellyfin nie utworzył bibliotek.')


def konto_dziecka(jf, biblioteki_dzieci, haslo):
    u = next((u for u in jf.api('GET', '/Users') if u.get('Name') == DZIECKO), None)
    if u and (u.get('Policy') or {}).get('EnableAllFolders') is not True:
        pisz('   Jellyfin: konto %s już jest, jego uprawnienia zostają.' % DZIECKO)
        return
    if not u:
        u = jf.api('POST', '/Users/New', {'Name': DZIECKO, **({'Password': haslo} if haslo else {})})
    # nowe konto widzi wszystko, dopoki nie dostanie ograniczen; odsylam caly zestaw, bo Jellyfin zastepuje go w calosci
    p = {**u['Policy'], 'IsAdministrator': False, 'EnableAllFolders': False, 'EnabledFolders': biblioteki_dzieci, 'EnableContentDeletion': False}
    jf.api('POST', '/Users/%s/Policy' % u['Id'], p)
    p = next(x for x in jf.api('GET', '/Users') if x['Id'] == u['Id'])['Policy']
    if p.get('EnableAllFolders') is not False or {i.replace('-', '') for i in p.get('EnabledFolders') or []} != {i.replace('-', '') for i in biblioteki_dzieci}:
        raise Blad('Jellyfin nie zapisał ograniczeń konta %s.' % DZIECKO)
    pisz('   Jellyfin: konto %s widzi tylko swoje biblioteki.' % DZIECKO)
