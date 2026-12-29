"""Kursy na pasek telewizora: waluty z NBP i kryptowaluty z CoinGecko, ze zmiana z 7 dni. Bez konta i klucza.

Strona podaje, ktore pary pokazuje (np. EUR-PLN, BTC-USD). Kryptowaluty sa pobierane tylko wtedy, gdy ktoras jest wybrana.
Pary walut do dolara licza sie z tych samych kursow NBP.
"""
import datetime, json, threading, time, urllib.request
from bakaj.core.bledy import Blad

NBP = 'https://api.nbp.pl/api/exchangerates/tables/A/last/12/?format=json'  # z zapasem na swieta: potrzebny jest kurs sprzed 7 dni
GIELDA = 'https://api.coingecko.com/api/v3/coins/markets?vs_currency=%s&ids=%s&price_change_percentage=7d'
KRYPTO = {'BTC': 'bitcoin', 'ETH': 'ethereum', 'BNB': 'binancecoin', 'SOL': 'solana', 'XRP': 'ripple', 'DOGE': 'dogecoin'}
# Te same listy sa w web/shared/features/waluty.js (pilnuje tego test).
PARY = {'PLN': ('EUR', 'USD', 'GBP', 'CHF', 'CZK', 'NOK', *KRYPTO), 'USD': ('EUR', 'GBP', 'CHF', 'JPY', 'CAD', 'AUD', *KRYPTO)}
DOMYSLNE = ('GBP-PLN', 'USD-PLN', 'EUR-PLN')
CO, NAJSTARSZE = {'NBP': 3600, 'PLN': 600, 'USD': 600}, {'NBP': 5 * 86400, 'PLN': 6 * 3600, 'USD': 6 * 3600}
blokady = {z: threading.Lock() for z in CO}
dane, proby = {}, {}


def _json(adres):
    r = urllib.request.Request(adres, headers={'User-Agent': 'panel-domowy/1', 'Accept': 'application/json'})
    with urllib.request.urlopen(r, timeout=8) as o:
        return json.loads(o.read(1_000_000))


def _zmiana(teraz, dawniej):
    return round((teraz / dawniej - 1) * 100, 1) + 0.0  # + 0.0 zamienia -0.0 na 0.0


def _nbp():
    t = sorted(_json(NBP), key=lambda x: x['effectiveDate'])
    granica = (datetime.date.fromisoformat(t[-1]['effectiveDate']) - datetime.timedelta(7)).isoformat()
    dawna = [x for x in t if x['effectiveDate'] <= granica][-1]
    a, b = ({w['code']: float(w['mid']) for w in x['rates']} for x in (dawna, t[-1]))
    w = {}
    for na, kody in PARY.items():
        for k in kody:
            if k not in KRYPTO:
                x, y = (r[k] / (r['USD'] if na == 'USD' else 1) for r in (a, b))
                w[k + '-' + na] = {'kurs': y, 'zmiana': _zmiana(y, x)}
    return w


def _krypto(na):
    t = {x['id']: x for x in _json(GIELDA % (na.lower(), ','.join(KRYPTO.values())))}
    return {k + '-' + na: {'kurs': float(t[i]['current_price']), 'zmiana': round(float(t[i]['price_change_percentage_7d_in_currency']), 1) + 0.0}
            for k, i in KRYPTO.items() if i in t and t[i].get('current_price') and t[i].get('price_change_percentage_7d_in_currency') is not None}


def _zrodlo(z):
    """Kursy ze zrodla: NBP albo kryptowaluty w PLN lub USD. Po bledzie zostaja poprzednie, dopoki nie sa za stare."""
    with blokady[z]:
        t = time.time()
        czas, kursy = dane.get(z, (0, {}))
        if t - czas > CO[z] and t - proby.get(z, 0) > 50:
            proby[z] = t
            try:
                nowe = _nbp() if z == 'NBP' else _krypto(z)
                if nowe:
                    czas, kursy = dane[z] = (t, nowe)
            except (OSError, ValueError, KeyError, TypeError, IndexError, ZeroDivisionError, AttributeError):
                pass
        return kursy if t - czas <= NAJSTARSZE[z] else {}


def waluty(d):
    pary = d.get('pary', DOMYSLNE)
    if not isinstance(pary, (list, tuple)) or not 1 <= len(pary) <= 3 or not all(isinstance(p, str) and p[:-4] in PARY.get(p[-3:], ()) and p[-4] == '-' for p in pary):
        raise Blad('Nie ma takiej pary walut.')
    w = {}
    for p in pary:
        k = _zrodlo(p[-3:] if p[:-4] in KRYPTO else 'NBP').get(p)
        if k:
            w[p] = k
    if not w:
        raise Blad('Kursy walut są chwilowo niedostępne.')
    return {'kursy': w}


GET = {}
POST = {'/api/waluty': waluty}
