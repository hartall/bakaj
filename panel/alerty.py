"""Alerty: procesor, pamiec, temperatura i dyski. Opcjonalnie mail przez Gmail (haslo do aplikacji)."""
import email.message, os, queue, re, smtplib, socket, ssl, sys, threading, time
import narzedzia
from bakaj.core.bledy import Blad
from bakaj.core.sciezki import TAJNE
from bakaj.storage import jsony

TU = os.path.dirname(os.path.abspath(__file__))
KONFIG = os.path.join(TU, 'alerty.json')
LISTA = os.path.join(TU, 'alerty-historia.json')
MAIL = os.path.join(TAJNE, 'mail.json')  # poza folderem widocznym w kontenerze qBittorrenta
SMTP = ('smtp.gmail.com', 465)
DNI = 30
KONIEC_PO = 60       # tyle sekund ponizej progu konczy alert
PRZERWA_MAILI = 1800  # najwyzej jeden mail na 30 minut dla tej samej rzeczy
PROBY = (0, 60, 300, 900, 3600)
DOMYSLNE = {'cpu': {'wl': True, 'prog': 90, 'sek': 300}, 'ram': {'wl': True, 'prog': 90, 'sek': 300},
            'temp': {'wl': True, 'prog': 80, 'sek': 60}, 'dysk': {'wl': True, 'prog': 90}}
NAZWY = {'cpu': ('Procesor', '%'), 'ram': ('Pamięć RAM', '%'), 'temp': ('Temperatura', '°C')}
blok = threading.RLock()
liczniki, aktywne, ostatni_mail = {}, {}, {}
historia = []
poczta = queue.Queue()
dyski_kiedy = [0.0]


def konfig():
    k = jsony.wczytaj(KONFIG, {})
    return {n: dict(d, **k.get(n, {})) for n, d in DOMYSLNE.items()}


ustawienia = {}


# ---------- wykrywanie ----------
def zapisz_liste():
    granica = time.time() - DNI * 86400
    historia[:] = [a for a in historia if a['koniec'] is None or a['koniec'] >= granica][-2000:]
    jsony.zapisz(LISTA, historia)


def otworz(klucz, typ, tekst, wartosc, jedn, bez_maila=''):
    """bez_maila: powod, dla ktorego mail nie wyjdzie"""
    a = {'id': int(time.time() * 1000), 'klucz': klucz, 'typ': typ, 'tekst': tekst, 'start': int(time.time()), 'koniec': None,
         'max': wartosc, 'jedn': jedn, 'mail': bez_maila}
    if mail_konfig().get('wl') and not bez_maila:
        if time.time() - ostatni_mail.get(klucz, 0) < PRZERWA_MAILI:
            a['mail'] = 'Pominięty, poprzedni był przed chwilą'
        else:
            ostatni_mail[klucz] = time.time()
            a['mail'] = 'Czeka'
    historia.append(a)
    aktywne[klucz] = a
    zapisz_liste()
    if a['mail'] == 'Czeka':
        poczta.put(a)


def zamknij(klucz):
    aktywne.pop(klucz)['koniec'] = int(time.time())
    zapisz_liste()


def czas(s):
    return '%d s' % s if s < 60 else '%d min%s' % (s // 60, ' %d s' % (s % 60) if s % 60 else '')


def sprawdz(cpu, ram, temp, teraz=None):
    """Wywolywane co 5 sekund z nowym pomiarem."""
    teraz = time.monotonic() if teraz is None else teraz
    with blok:
        for n, v in (('cpu', cpu), ('ram', ram), ('temp', temp)):
            u, l = ustawienia[n], liczniki.setdefault(n, {'od': None, 'ok': None, 'max': 0})
            if v is None:
                continue
            if u['wl'] and round(v) >= u['prog']:
                l['ok'] = None
                if l['od'] is None:
                    l.update(od=teraz, max=v)
                l['max'] = max(l['max'], v)
                if n in aktywne:
                    aktywne[n]['max'] = max(aktywne[n]['max'], v)
                elif teraz - l['od'] >= u['sek']:
                    nazwa, j = NAZWY[n]
                    otworz(n, n, '%s: co najmniej %d%s przez %s' % (nazwa, u['prog'], j, czas(u['sek'])), l['max'], j)
            else:
                l['od'] = None
                if n in aktywne:
                    l['ok'] = teraz if l['ok'] is None else l['ok']
                    if not u['wl'] or teraz - l['ok'] >= KONIEC_PO:
                        l['ok'] = None
                        zamknij(n)
    if teraz - dyski_kiedy[0] >= 60 or not dyski_kiedy[0]:
        dyski_kiedy[0] = teraz
        sprawdz_dyski(narzedzia.dyski())


def sprawdz_dyski(lista):
    with blok:
        u, sa = ustawienia['dysk'], set()
        for d in lista:
            if d['wolne'] is None or not d['razem'] or d['nazwa'].startswith('bakaj-'):  # odblokowany BitLocker jest tylko do odczytu
                continue
            k, p = 'dysk:' + d['nazwa'], round(100 * (1 - d['wolne'] / d['razem']), 1)
            sa.add(k)
            if k in aktywne:
                aktywne[k]['max'] = max(aktywne[k]['max'], p)
                if not u['wl'] or p < u['prog'] - 1:
                    zamknij(k)
            elif u['wl'] and p >= u['prog']:
                gdzie = 'System' if d['gdzie'] == '/' else d['gdzie']
                otworz(k, 'dysk', 'Dysk %s (%s): zajęte co najmniej %d%%, wolne %s GB' % (gdzie, d['nazwa'], u['prog'], ('%.1f' % (d['wolne'] / 1e9)).replace('.', ',')), p, '%')
        for k in [k for k in aktywne if k.startswith('dysk:') and k not in sa]:
            zamknij(k)


# ---------- mail ----------
def mail_konfig():
    try:
        return jsony.wczytaj(MAIL, {})
    except ValueError:
        return {}


def mail_zapisz(m):
    jsony.zapisz_tajne(MAIL, m)


def wyslij(temat, tresc, zalacznik=None):
    m = mail_konfig()
    if not m.get('haslo'):
        raise Blad('Najpierw wpisz adres Gmail i hasło do aplikacji.')
    w = email.message.EmailMessage()
    w['Subject'], w['From'], w['To'] = temat, m['adres'], m['do']
    w.set_content(tresc)
    if zalacznik:
        w.add_attachment(('\ufeff' + zalacznik[1]).encode(), maintype='text', subtype='csv', filename=zalacznik[0])
    try:
        with smtplib.SMTP_SSL(*SMTP, timeout=20, context=ssl.create_default_context()) as s:
            s.login(m['adres'], m['haslo'])
            s.send_message(w)
    except smtplib.SMTPAuthenticationError:
        raise Blad('Gmail odrzucił logowanie. Sprawdź adres i hasło do aplikacji.')
    except smtplib.SMTPRecipientsRefused:
        raise Blad('Gmail nie przyjął adresu odbiorcy.')


def wyslij_potem(temat, tresc, zalacznik=None, po=None):
    """Mail spoza listy alertow. po(stan) dostaje wynik."""
    if mail_konfig().get('wl'):
        poczta.put({'tekst': temat, 'tresc': tresc, 'zalacznik': zalacznik, 'po': po, 'mail': ''})
        return True


def listonosz():
    while True:
        a = poczta.get()
        stan = ''
        for czekaj in PROBY:
            time.sleep(czekaj)
            try:
                wyslij('[%s] %s' % (socket.gethostname(), a['tekst']),
                       a['tresc'] + '\n\nWiadomość z panelu mediów.' if 'tresc' in a else
                       '%s\n\nPoczątek: %s%s\n\nWiadomość z panelu mediów.' % (
                           a['tekst'], time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(a['start'])),
                           '' if a['max'] is None else '\nNajwyższa wartość: ' + str(a['max']).replace('.', ',') + a['jedn']), a.get('zalacznik'))
                stan = 'Wysłany'
                break
            except Blad as e:
                stan = 'Niewysłany: %s' % e
                break
            except Exception as e:
                print('mail: %r' % e, file=sys.stderr, flush=True)
                stan = 'Niewysłany: brak połączenia z Gmailem'
                with blok:
                    a['mail'] = 'Czeka, brak połączenia z Gmailem'
        with blok:
            a['mail'] = stan
            zapisz_liste()
        if a.get('po'):
            a['po'](stan)


# ---------- panel ----------
def stan():
    with blok:
        m = mail_konfig()
        return {'alerty': historia[::-1], 'konfig': ustawienia,
                'mail': {'wl': bool(m.get('wl')), 'adres': m.get('adres', ''), 'do': m.get('do', ''), 'ma_haslo': bool(m.get('haslo'))}}


def trwajace():
    with blok:
        return [a['tekst'] for a in aktywne.values() if not a.get('potw')]


def potwierdz(d):
    """Potwierdzony alert znika z listy i licznika. Trwajacy zostaje w aktywne, wiec nie zglosi sie od nowa.
    Jeden: id i klucz. Wszystkie: te z okresu od 'od', ktore strona juz pokazala (id najwyzej 'do')."""
    cofnij, liczba_ = d.get('cofnij') is True, lambda x: isinstance(x, (int, float)) and not isinstance(x, bool)
    with blok:
        if d.get('wszystkie') is True:
            if not liczba_(d.get('od')) or not liczba_(d.get('do')):
                raise Blad('Nieprawidłowe dane.')
            l = [a for a in historia if not a.get('potw') and a['id'] <= d['do'] and (a['koniec'] is None or a['koniec'] >= d['od'])]
            cofnij = False
        else:
            if not liczba_(d.get('id')):
                raise Blad('Nieprawidłowe dane.')
            l = [a for a in historia if a['id'] == d['id'] and a['klucz'] == d.get('klucz')]
            if not l:
                raise Blad('Nie ma już tego alertu. Odśwież stronę.')
        for a in l:
            a['potw'] = None if cofnij else int(time.time())
        if l:
            zapisz_liste()
    return 'Przywrócono alert.' if cofnij else 'Potwierdzono alert.' if len(l) == 1 else 'Potwierdzono alerty: %d.' % len(l)


def liczba(x, od, do, opis):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or x != int(x) or not od <= x <= do:
        raise Blad('%s: wpisz liczbę całkowitą od %d do %d.' % (opis, od, do))
    return int(x)


def ustaw(d):
    k, nowe = d.get('konfig'), {}
    m = d.get('mail')
    if not isinstance(k, dict) or not isinstance(m, dict):
        raise Blad('Nieprawidłowe dane.')
    for n, opis in (('cpu', 'Procesor'), ('ram', 'Pamięć RAM'), ('temp', 'Temperatura'), ('dysk', 'Dyski')):
        x = k.get(n) if isinstance(k.get(n), dict) else {}
        nowe[n] = {'wl': x.get('wl') is True, 'prog': liczba(x.get('prog'), 1, 100, opis + ', próg')}
        if n != 'dysk':
            nowe[n]['sek'] = liczba(x.get('sek'), 5, 86400, opis + ', czas w sekundach')
    with blok:
        stary = mail_konfig()
        adres, do = str(m.get('adres') or '').strip(), str(m.get('do') or '').strip()
        haslo = re.sub(r'\s', '', str(m.get('haslo') or ''))
        for x, opis in ((adres, 'adres Gmail'), (do, 'adres odbiorcy')):
            if x and not re.fullmatch(r'[^\s@<>,;"]{1,64}@[A-Za-z0-9.-]{1,180}\.[A-Za-z]{2,}', x):
                raise Blad('Wpisz prawidłowy %s.' % opis)
        if haslo and not re.fullmatch(r'[A-Za-z]{16}', haslo):
            raise Blad('To nie jest hasło do aplikacji Google (16 liter). Nie wpisuj tu zwykłego hasła do Gmaila.')
        if not haslo and adres == stary.get('adres'):
            haslo = stary.get('haslo', '')
        wl = m.get('wl') is True
        if wl and not (adres and haslo):
            raise Blad('Do wysyłania maili potrzebny jest adres Gmail i hasło do aplikacji.')
        mail_zapisz({'wl': wl, 'adres': adres, 'haslo': haslo, 'do': do or adres})
        jsony.zapisz(KONFIG, nowe)
        ustawienia.update(nowe)
        liczniki.clear()
        dyski_kiedy[0] = 0.0
    return 'Zapisano ustawienia alertów.'


def testuj(d):
    try:
        wyslij('[%s] Test alertów' % socket.gethostname(), 'To jest wiadomość testowa z panelu mediów. Wysyłanie alertów działa.')
    except (OSError, smtplib.SMTPException) as e:
        print('mail: %r' % e, file=sys.stderr, flush=True)
        raise Blad('Nie udało się połączyć z Gmailem. Spróbuj za chwilę.')
    return 'Wysłano testowego maila na %s.' % mail_konfig()['do']


def wyczysc():
    """Trwajace alerty zostaja, bo inaczej zglosilyby sie od nowa."""
    with blok:
        historia[:] = list(aktywne.values())
        zapisz_liste()


def start():
    with blok:
        ustawienia.update(konfig())
        historia[:] = jsony.wczytaj(LISTA, [])
        for a in historia:
            if a['koniec'] is None:
                aktywne[a['klucz']] = a
            if a['mail'].startswith('Czeka'):
                if time.time() - a['start'] < 86400:
                    poczta.put(a)
                else:
                    a['mail'] = 'Niewysłany'
    threading.Thread(target=listonosz, daemon=True).start()
