"""Kto widzi dany folder z filmami: biblioteki Jellyfina i konta, ktore maja do nich dostep. Tylko odczyt."""
from bakaj.core.bledy import Blad
from bakaj.integrations import jellyfin

MEDIA = '/media/'  # tak kontener Jellyfina widzi dysk z filmami


def stan():
    """{'konta': [{login, pelny}], 'biblioteki': [{folder, tytul, konta: [{login, pelny}]}]}; folder liczony od poczatku dysku."""
    jellyfin.jako(None)
    try:
        biblioteki, konta = jellyfin.api('GET', '/Library/VirtualFolders', timeout=8), jellyfin.api('GET', '/Users', timeout=8)
    except Blad as e:
        return {'konta': [], 'biblioteki': [], 'blad': 'Konto Jellyfina połączone z BAKAJ musi być administratorem, żeby pokazać, kto co widzi.' if '(403)' in str(e) else str(e)}
    konta = [(u, u.get('Policy') or {}) for u in konta if not (u.get('Policy') or {}).get('IsDisabled')]

    def opis(u, p):
        return {'login': u.get('Name', ''), 'pelny': p.get('IsAdministrator') is True}

    def widzi(p, i):
        i = i.replace('-', '')
        if i in [x.replace('-', '') for x in p.get('BlockedMediaFolders') or []]:
            return False
        return p.get('EnableAllFolders') is True or i in [x.replace('-', '') for x in p.get('EnabledFolders') or []]
    wynik = []
    for b in biblioteki:
        for m in b.get('Locations') or []:
            if m.startswith(MEDIA):
                wynik.append({'folder': m[len(MEDIA):].strip('/'), 'tytul': b.get('Name', ''), 'konta': [opis(u, p) for u, p in konta if widzi(p, b.get('ItemId') or '')]})
    return {'konta': sorted((opis(u, p) for u, p in konta), key=lambda k: (not k['pelny'], k['login'].lower())), 'biblioteki': wynik, 'blad': ''}
