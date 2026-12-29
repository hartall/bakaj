"""Lokalizacja i pogoda do naglowka. Miejsce wynika z publicznego adresu IP (przyblizone), pogoda z Open-Meteo. Bez kont i kluczy."""
import json, os, threading, time, urllib.parse, urllib.request
from bakaj.core.bledy import Blad
from bakaj.core.sciezki import DANE

PLIK = os.path.join(DANE, 'pogoda.stan')
CO_MIEJSCE, CO_POGODA, NAJSTARSZA = 6 * 3600, 900, 3 * 3600
BLEDY = (OSError, ValueError, KeyError, TypeError, IndexError)
blokada = threading.Lock()
miejsce, dane = {}, {}
proba = {'miejsce': 0, 'pogoda': 0}


def _json(adres, **q):
    r = urllib.request.Request(adres + ('?' + urllib.parse.urlencode(q) if q else ''), headers={'User-Agent': 'panel-domowy/1', 'Accept': 'application/json'})
    with urllib.request.urlopen(r, timeout=8) as o:
        return json.loads(o.read(200_000))


def _miejsce():
    """Miasto wedlug adresu IP; polska pisownia z wyszukiwarki miejscowosci (serwis IP gubi ogonki)."""
    x = _json('https://ipwho.is/')
    if not x.get('success') or not x.get('city'):
        raise ValueError('brak miejsca')
    m = {'nazwa': str(x['city'])[:60], 'lat': round(float(x['latitude']), 2), 'lon': round(float(x['longitude']), 2), 'czas': time.time()}
    try:
        l = _json('https://geocoding-api.open-meteo.com/v1/search', name=m['nazwa'], count=10, language='pl').get('results') or []
        b = [w for w in l if abs(w['latitude'] - m['lat']) < .3 and abs(w['longitude'] - m['lon']) < .4]
        if b:
            m['nazwa'] = str(b[0]['name'])[:60]
    except BLEDY:
        pass
    return m


def _pogoda(m):
    x = _json('https://api.open-meteo.com/v1/forecast', latitude=m['lat'], longitude=m['lon'], current='temperature_2m,weather_code,is_day',
              daily='weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,sunrise,sunset', timezone='auto', forecast_days=2)
    t, d = x['current'], x['daily']
    return {'temp': round(t['temperature_2m']), 'kod': int(t['weather_code']), 'dzien': bool(t['is_day']), 'jutro': {
        'kod': int(d['weather_code'][1]), 'max': round(d['temperature_2m_max'][1]), 'min': round(d['temperature_2m_min'][1]), 'opady': d['precipitation_probability_max'][1]},
        'slonce': {'wschod': d['sunrise'][0][11:16].lstrip('0'), 'zachod': d['sunset'][0][11:16].lstrip('0')}, 'czas': time.time()}


def pogoda(d):
    with blokada:
        t = time.time()
        if not miejsce:
            try:
                with open(PLIK, encoding='utf-8') as f:
                    z = json.load(f)
                miejsce.update(nazwa=str(z['nazwa']), lat=float(z['lat']), lon=float(z['lon']), czas=float(z['czas']))
            except BLEDY:
                pass
        if t - miejsce.get('czas', 0) > CO_MIEJSCE and t - proba['miejsce'] > 300:
            proba['miejsce'] = t
            try:
                n = _miejsce()
                if (n['lat'], n['lon']) != (miejsce.get('lat'), miejsce.get('lon')):
                    dane.clear()
                    proba['pogoda'] = 0
                miejsce.update(n)
                with open(PLIK, 'w', encoding='utf-8') as f:
                    json.dump(miejsce, f, ensure_ascii=False)
            except BLEDY:
                pass  # zostaje poprzednie miejsce
        if miejsce and t - dane.get('czas', 0) > CO_POGODA and t - proba['pogoda'] > 50:
            proba['pogoda'] = t
            try:
                dane.update(_pogoda(miejsce))
            except BLEDY:
                pass
        if not miejsce or t - dane.get('czas', 0) > NAJSTARSZA:
            raise Blad('Pogoda jest chwilowo niedostępna.')
        return {'miejsce': miejsce['nazwa'], **{k: dane[k] for k in ('temp', 'kod', 'dzien', 'jutro', 'slonce')}}


GET = {}
POST = {'/api/pogoda': pogoda}
