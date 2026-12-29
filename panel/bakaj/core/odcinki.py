"""Ktory sezon i ktore odcinki zawiera torrent, na podstawie samej nazwy. Wzory pochodza z prawdziwych nazw z Ex-Torrenty."""
import re, unicodedata

RZYMSKIE = {'ii': 2, 'iii': 3, 'iv': 4, 'v': 5, 'vi': 6, 'vii': 7, 'viii': 8, 'ix': 9}
KONIEC = r'(?![\da-z])'
# dalsze numery po pierwszym: E01E02, E01-E03, E01-03, S01E01-S01E03; sama liczba tylko tuz po myslniku, bo po spacji bywa tytul odcinka
DALEJ = r'((?:(?: ?[-,+&] ?|)(?:s\d{1,3} ?)?ep? ?\d{1,4}(?=e\d|(?![\da-z]))|[-,]\d{1,4}' + KONIEC + ')*)'
LISTA = r'0*(\d{1,4})((?: ?[-,] ?\d{1,4}' + KONIEC + ')*)' + KONIEC
SE = re.compile(r'(?<![a-z0-9])s0*(\d{1,2})[ -]{0,3}ep? ?0*(\d{1,4})' + DALEJ + KONIEC)
S_ANIME = re.compile(r'(?<![a-z0-9])s0*(\d{1,2}) - 0*(\d{2,3})(?! ?bit)' + KONIEC)
NXM = re.compile(r'(?<![\dx])0*(\d{1,2})x(?!26[45])(\d{2,3})((?:-(?:\d{1,2}x)?\d{2,3})?)' + KONIEC)
SEZON = re.compile(r'(?<![a-z0-9])(?:s0*(\d{1,2})(?:-s?0*(\d{1,2})(?! ?bit))?|(?:sezony?|seasons?|seria|serie|snn) ?s?0*(\d{1,2})(?: ?- ?(?:s|sezon ?)?0*(\d{1,2})(?! ?bit))?)' + KONIEC)
S_SPACJA = re.compile(r'(?<![a-z0-9\'’])s 0*(\d{1,2}) ?- ?0*(\d{1,2})' + KONIEC)  # "S 05- 13"; sam "s 05" moze byc koncem tytulu
SEZON_RZ = re.compile(r'(?<![a-z0-9])(?:sezon|season) (viii|vii|vi|iv|ix|iii|ii|v)' + KONIEC)
SEZON_PO = re.compile(r'(?<![a-z0-9])(\d{1,2}) ?(?:sezon|season)(?![a-z])(?! ?\d)')       # "2 sezon"
ILE_SEZ = re.compile(r'(?<![a-z0-9])(\d{1,2}) ?(?:sezony|sezonow|seasons)(?![a-z])(?! ?\d)')  # "3 sezony", czyli od pierwszego do trzeciego
ODC = re.compile(r'(?<![a-z0-9])(?:odc(?:inek|inki|inkow)?|episodes?|ep) ?' + LISTA)
E = re.compile(r'(?<![a-z0-9])e0*(\d{2,4})' + DALEJ + KONIEC)
ODC_PO = re.compile(r'(?<![a-z0-9])0*(\d{1,4})((?:[-,]\d{1,4})*) ?odc(?:inek)?(?![a-z])(?! ?\d)')  # "10 odcinek"; "23 odcinki" to liczba, nie numer
WSZYSTKO = re.compile(r'(?<![a-z])(?:wszystkie sezony|komplet\w*|complete?\w*|cal[ay] seria?l?)(?![a-z])')


def uprosc(nazwa):
    """Male litery bez ogonkow, jeden znak za jeden znak, wiec miejsca w tekscie zgadzaja sie z nazwa."""
    w = []
    for c in nazwa:
        c = {'ł': 'l', 'Ł': 'l', '.': ' ', '_': ' ', '–': '-', '—': '-', '−': '-'}.get(c, c)
        w.append((unicodedata.normalize('NFKD', c)[:1] or ' ').lower()[:1])
    return ''.join(w)


def numery(pierwszy, reszta):
    """[1, 2, 3] z '1' i '-e03' albo z '1' i 'e02e03'. Myslnik miedzy dwiema liczbami to zakres, wiecej liczb to lista."""
    l = [int(pierwszy)] + [int(x) for x in re.findall(r'(?<!s)(?<!s\d)(?<!s\d\d)(?<!\d)\d{1,4}(?!x)', reszta)]
    if len(l) == 2 and '-' in reszta and l[1] > l[0]:
        if l[1] - l[0] > 60 and l[0] > 100:  # literowka z prawdziwej nazwy: E1847-1948 zamiast E1847-1848
            return [l[0], l[0] + 1]
        return list(range(l[0], min(l[1], l[0] + 999) + 1))
    return sorted(set(l))


def rozpoznaj(nazwa):
    """{'sezony': [1, 2], 'wszystko': bool, 'odcinki': [3, 4], 'miejsce': gdzie konczy sie tytul}.

    Puste odcinki to cale sezony. Puste sezony przy podanych odcinkach to numeracja bez sezonow. Miejsce None: brak jakiegokolwiek oznaczenia."""
    s = uprosc(nazwa)
    sezony, odcinki, miejsca = set(), set(), []
    for wzor in (SE, NXM, S_ANIME):
        for m in wzor.finditer(s):
            miejsca.append(m.start())
            sezony.add(int(m[1]))
            dalsze = m[3] if wzor.groups > 2 else ''
            inne = {int(x) for x in re.findall(r's(\d{1,3})', dalsze)} - {int(m[1])}
            if inne:  # S01E01-S03E10
                sezony |= set(range(min(inne | sezony), max(inne | sezony) + 1))
            else:
                odcinki |= set(numery(m[2], dalsze))
    for m in SEZON.finditer(s):
        a, b = int(m[1] or m[3]), int(m[2] or m[4] or 0)
        miejsca.append(m.start())
        sezony |= set(range(a, b + 1)) if b > a else {a}
    for m in S_SPACJA.finditer(s):
        if not sezony and int(m[2]) > int(m[1]):
            miejsca.append(m.start())
            sezony |= set(range(int(m[1]), int(m[2]) + 1))
    for wzor, ile in ((SEZON_RZ, lambda x: {RZYMSKIE[x]}), (SEZON_PO, lambda x: {int(x)}), (ILE_SEZ, lambda x: set(range(1, int(x) + 1)))):
        for m in wzor.finditer(s):
            miejsca.append(m.start())
            if not sezony:
                sezony |= ile(m[1])
    for wzor in (ODC, E, ODC_PO):
        for m in wzor.finditer(s):
            miejsca.append(m.start())
            if not odcinki:
                odcinki |= set(numery(m[1], m[2]))
    wsz = WSZYSTKO.search(s)
    if wsz and wsz.start():
        miejsca.append(wsz.start())
    if len(sezony) > 1:
        odcinki = set()  # "Sezony 1-35, odcinki 1-558"
    miejsca = [x for x in miejsca if x]
    return {'sezony': sorted(sezony - {0}) or sorted(sezony), 'wszystko': bool(wsz) and not sezony and not odcinki, 'odcinki': sorted(odcinki), 'miejsce': min(miejsca) if miejsca else None}
