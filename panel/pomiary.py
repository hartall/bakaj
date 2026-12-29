"""Historia procesora, pamieci i temperatury: jeden wiersz na minute, najwyzej 30 dni."""
import os, sqlite3, statistics, threading, time

TU = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(TU, 'pomiary.db')
DNI = 30
ZAKRESY = (0.5, 2, 8, 24,72, 168, 336, 720)  # godziny
POLA = ('cpu', 'ram', 'temp')
blok = threading.Lock()
bufor = {'minuta': None, 'probki': [], 'procesy': []}
STRONA = os.sysconf('SC_PAGE_SIZE')
poprz = {'razem': None, 'czasy': {}}


def baza():
    b = sqlite3.connect(DB, timeout=10)
    b.execute('CREATE TABLE IF NOT EXISTS pomiary (t INTEGER PRIMARY KEY, cpu REAL, cpu_max REAL, ram REAL, ram_max REAL, '
              'temp REAL, temp_max REAL)')
    b.execute('CREATE TABLE IF NOT EXISTS procesy (t INTEGER, nazwa TEXT, cpu REAL, cpu_max REAL, ram INTEGER, PRIMARY KEY (t, nazwa)) WITHOUT ROWID')
    return b


def nazwa_procesu(pid, comm):
    """Sama nazwa programu. Reszty polecenia nie zapisujemy, bo bywaja w niej hasla."""
    if comm.startswith(('python', 'node', 'perl', 'ruby')) or comm in ('sh', 'bash', 'dash'):
        try:
            with open('/proc/%s/cmdline' % pid, 'rb') as f:
                a = f.read(4096).decode('utf-8', 'replace').split('\0')
            if len(a) > 1 and a[1] and not a[1].startswith('-'):
                return os.path.basename(a[1])[:40] or comm
        except OSError:
            pass
    return comm


def procesy():
    """Co zuzywaly programy od poprzedniego pomiaru: nazwa -> [procent calego procesora, bajty pamieci]."""
    with open('/proc/stat') as f:
        razem = sum(int(x) for x in f.readline().split()[1:9])
    czasy, wynik, d = {}, {}, razem - (poprz['razem'] or razem)
    for pid in os.listdir('/proc'):
        if not pid.isdigit():
            continue
        try:
            with open('/proc/%s/stat' % pid, encoding='utf-8', errors='replace') as f:
                s = f.read()
        except OSError:
            continue
        comm, r = s[s.index('(') + 1:s.rindex(')')], s[s.rindex(')') + 2:].split()
        k, c = (pid, r[19]), int(r[11]) + int(r[12])
        stare = poprz['czasy'].get(k)
        ile = c - (stare[0] if stare else 0)
        # nazwa z pamieci, ale nowy proces moze jeszcze podmienic program (fork, potem exec)
        n = stare[2] if stare and stare[1] == comm else ('jądro systemu' if r[1] == '2' or pid == '2' else nazwa_procesu(pid, comm))
        czasy[k] = (c, comm, n)
        w = wynik.setdefault(n, [0.0, 0])
        w[0] += 100 * ile / d if d > 0 else 0
        w[1] += int(r[21]) * STRONA
    poprz.update(razem=razem, czasy=czasy)
    return wynik if d > 0 else None


def zestaw(probki):
    """Z minuty zostaje 5 programow, ktore najbardziej obciazaly procesor, i 5 z najwieksza pamiecia."""
    s = {}
    for p in probki:
        for n, (c, r) in p.items():
            x = s.setdefault(n, [0.0, 0.0, 0])
            x[0] += c / len(probki)
            x[1], x[2] = max(x[1], c), max(x[2], r)
    wybrane = [n for n in sorted(s, key=lambda n: -s[n][1])[:5] if s[n][1] >= 1] + sorted(s, key=lambda n: -s[n][2])[:5]
    return [(n, round(s[n][0], 1), round(s[n][1], 1), s[n][2]) for n in dict.fromkeys(wybrane)]


def dodaj(*probka, teraz=None):
    """Co 5 sekund dostaje (cpu, ram, temp); raz na minute zapisuje srednia i najwyzsza wartosc."""
    t = int(teraz or time.time()) // 60 * 60
    try:
        pr = procesy()
    except (OSError, ValueError, IndexError):
        pr = None
    with blok:
        gotowe, stara = None, bufor['minuta']
        if stara is not None and t != stara:
            gotowe, bufor['probki'] = bufor['probki'], []
            lista, bufor['procesy'] = bufor['procesy'], []
        bufor['minuta'] = t
        bufor['probki'].append(probka)
        if pr:
            bufor['procesy'].append(pr)
        if not gotowe:
            return
        wiersz = [stara]
        for i in range(3):
            w = [p[i] for p in gotowe if p[i] is not None]
            wiersz += [round(sum(w) / len(w), 1), max(w)] if w else [None, None]
        b = baza()
        try:
            with b:
                b.execute('INSERT OR REPLACE INTO pomiary VALUES (?,?,?,?,?,?,?)', wiersz)
                b.executemany('INSERT OR REPLACE INTO procesy VALUES (?,?,?,?,?)', [(stara,) + x for x in zestaw(lista)] if lista else [])
                if stara % 3600 == 0:
                    for tab in ('pomiary', 'procesy'):
                        b.execute('DELETE FROM %s WHERE t < ?' % tab, (stara - DNI * 86400,))
        finally:
            b.close()


def przytnij():
    with blok:
        b = baza()
        try:
            with b:
                for tab in ('pomiary', 'procesy'):
                    b.execute('DELETE FROM %s WHERE t < ?' % tab, (int(time.time()) - DNI * 86400,))
        finally:
            b.close()


def wyczysc():
    with blok:
        bufor.update(minuta=None, probki=[], procesy=[])
        b = baza()
        try:
            with b:
                b.execute('DELETE FROM pomiary')
                b.execute('DELETE FROM procesy')
            b.execute('VACUUM')
        finally:
            b.close()


def najstarszy():
    b = baza()
    try:
        return b.execute('SELECT min(t) FROM pomiary').fetchone()[0]
    finally:
        b.close()


SKOK = {'cpu': (15, 70), 'ram': (5, 85), 'temp': (6, 75)}  # o ile ponad typowa wartosc, od ilu zawsze


def programy(b, od, do, ram=False):
    """Kto obciazal procesor (sredni i najwyzszy procent) albo komu przybylo pamieci (bajty) od od do do wlacznie."""
    if not ram:
        ile = b.execute('SELECT count(DISTINCT t) FROM procesy WHERE t BETWEEN ? AND ?', (od, do)).fetchone()[0]
        return ile and [{'nazwa': n, 'cpu': round(c / ile, 1), 'max': m} for n, c, m in b.execute(
            'SELECT nazwa, sum(cpu), max(cpu_max) FROM procesy WHERE t BETWEEN ? AND ? GROUP BY 1 HAVING max(cpu_max) >= 1 '
            'ORDER BY max(cpu_max) DESC LIMIT 3', (od, do))]
    przed = dict(b.execute('SELECT nazwa, min(ram) FROM procesy WHERE t BETWEEN ? AND ? GROUP BY 1', (od - 600, od - 60)))
    if not przed:
        return 0
    w = [(n, r - przed.get(n, 0), n not in przed) for n, r in b.execute(
        'SELECT nazwa, max(ram) FROM procesy WHERE t BETWEEN ? AND ? GROUP BY 1', (od, do))]
    return [{'nazwa': n, 'ram': r, 'nowy': nowy} for n, r, nowy in sorted(w, key=lambda x: -x[1])[:3] if r >= 50_000_000]


def skoki(b, od):
    """Zdarzenia do opisu slowami. Skok = wyraznie ponad typowa wartosc z tego okresu, przerwy do 2 minut lacza sie w jeden."""
    w = b.execute('SELECT * FROM pomiary WHERE t >= ? ORDER BY t', (od,)).fetchall()
    if len(w) < 2:
        return None
    typowe, wynik = {}, []
    for i, p in enumerate(POLA):
        x = [r[1 + 2 * i] for r in w if r[1 + 2 * i] is not None]
        typowe[p] = round(statistics.median(x), 1) if x else None
    zdarzenia = []
    for i, p in enumerate(POLA):
        if typowe[p] is None:
            continue
        prog, z = min(typowe[p] + SKOK[p][0], SKOK[p][1]), None
        for r in w:
            v = r[2 + 2 * i]
            if v is None or v < prog:
                continue
            if z and r[0] - z['do'] <= 180:
                z['do'] = r[0]
                if v > z['max']:
                    z.update(max=v, szczyt=r[0])
            else:
                z = {'co': p, 'od': r[0], 'do': r[0], 'max': v, 'szczyt': r[0]}
                zdarzenia.append(z)
    glowne = [z for z in zdarzenia if z['co'] == 'cpu']
    for z in zdarzenia:  # skok pamieci lub temperatury w trakcie skoku procesora jest czescia tamtego opisu
        if z['co'] != 'cpu' and not any(g['od'] - 60 <= z['do'] and z['od'] <= g['do'] + 300 for g in glowne):
            glowne.append(z)
    ile = len(glowne)
    glowne.sort(key=lambda z: -(z['max'] - typowe[z['co']]) / SKOK[z['co']][0])
    for z in sorted(glowne[:5], key=lambda z: -z['od']):
        for i, p in ((1, 'ram'), (2, 'temp')):
            przed = [r[1 + 2 * i] for r in w if z['od'] - 600 <= r[0] < z['od'] and r[1 + 2 * i] is not None]
            wtedy = [r[2 + 2 * i] for r in w if z['od'] <= r[0] <= z['do'] + 60 and r[2 + 2 * i] is not None]
            z[p] = {'przed': round(statistics.median(przed) if przed else typowe[p], 1), 'max': max(wtedy)} if wtedy else None
        z['programy'] = programy(b, z['od'], z['do'], z['co'] == 'ram')
        wynik.append(z)
    # bez skokow: najwiekszy ruch, zeby bylo wiadomo, co wtedy pracowalo
    n = max((r for r in w if r[2] is not None), key=lambda r: r[2], default=None)
    return {'typowe': typowe, 'ile': ile, 'skoki': wynik, 'procesy_od': b.execute('SELECT min(t) FROM procesy').fetchone()[0],
            'najwiecej': n and {'t': n[0], 'cpu': n[2], 'programy': programy(b, n[0], n[0])}}


def wykres(godziny):
    """Do ok. 360 punktow: [czas, srednia i najwyzsza dla cpu, ram, temp]."""
    krok, od = 60 * max(1, -int(-godziny // 6)), int(time.time() - godziny * 3600)  # pelne minuty
    b = baza()
    try:
        punkty = [[r[0] * krok] + [None if x is None else round(x, 1) for x in r[1:]] for r in b.execute(
            'SELECT t / ?, avg(cpu), max(cpu_max), avg(ram), max(ram_max), avg(temp), max(temp_max) '
            'FROM pomiary WHERE t >= ? GROUP BY 1 ORDER BY 1', (krok, od))]
        szczyty = {}
        for p in POLA:
            r = b.execute('SELECT t, %s_max FROM pomiary WHERE t >= ? AND %s_max IS NOT NULL ORDER BY 2 DESC, 1 DESC LIMIT 1'
                          % (p, p), (od,)).fetchone()
            s = b.execute('SELECT avg(%s) FROM pomiary WHERE t >= ?' % p, (od,)).fetchone()[0]
            szczyty[p] = {'t': r[0], 'max': r[1], 'srednia': round(s, 1)} if r else None
        opis = skoki(b, od)
    finally:
        b.close()
    return {'opis': opis, 'godziny': godziny, 'krok': krok, 'od': od, 'do': int(time.time()), 'punkty': punkty, 'szczyty': szczyty}
