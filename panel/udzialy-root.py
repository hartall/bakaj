#!/usr/bin/python3 -I
"""Pomocnik panelu mediow: SMB Manager (udzialy i konta SMB). Dziala jako root, polecenie JSON na wejsciu.

Rusza tylko konta, ktore sam utworzyl (znacznik w opisie konta), oraz haslo SMB wlasciciela.
Udzialy zapisuje w /etc/samba/panel.conf. Przy pierwszej zmianie przenosi tam udzialy z smb.conf (ze wszystkimi opcjami),
a w smb.conf zostaja ustawienia ogolne. Gdy Samba nie przyjmie zmiany, oba pliki wracaja do poprzedniej tresci.
Folder nowego udzialu musi lezec na podlaczonym dysku albo w BAZA_SD. Usuniecie udzialu nigdy nie kasuje plikow.
"""
import datetime, fcntl, json, os, pwd, re, shutil, subprocess, sys

WLASCICIEL = 'hartall'
ZNACZNIK = 'Panel mediow SMB'
KONF = '/etc/samba/panel.conf'
SMB = '/etc/samba/smb.conf'
KOPIA = '/etc/samba/smb.conf.przed-menedzerem'
MONTOWANIA = '/proc/self/mounts'
BAZA_SD = '/home/hartall/udostepnione'  # na karcie systemowej wolno udostepniac tylko ten folder
INNE = ('global', 'homes', 'printers', 'print$')
GOSC = 'nobody'
ROLE = ('uzytkownik', 'admin', 'rodzina', 'gosc')
GLOBALNE = '[global]\n   log level = 0 auth_json_audit:3@/var/log/samba/log.logowania\n'
LOGI = ['/var/log/samba/' + x for x in ('log.logowania', 'log.logowania.old', 'log.smbd', 'log.smbd.old')]
SRODOWISKO = {'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'LC_ALL': 'C.UTF-8'}


class Blad(Exception):
    pass


def uruchom(*a, wejscie=None, wolno=False):
    r = subprocess.run(a, input=wejscie, capture_output=True, text=True, timeout=30, env=SRODOWISKO)
    if r.returncode and not wolno:
        raise Blad('%s: %s' % (a[0], (r.stderr or r.stdout).strip()[-200:]))
    return r.stdout


def nasz(n):
    try:
        p = pwd.getpwnam(n)
    except KeyError:
        return False
    return p.pw_uid >= 1000 and p.pw_gecos == ZNACZNIK and p.pw_shell == '/usr/sbin/nologin'


def konta():
    """{nazwa: {'rola', 'aktywny'}}"""
    w, n = {}, None
    for l in uruchom('pdbedit', '-L', '-v').splitlines():
        k, _, v = (x.strip() for x in l.partition(':'))
        if k == 'Unix username':
            n = w[v] = {'rola': '', 'aktywny': True}
        elif n and k == 'Account desc':
            n['rola'] = v if v in ROLE else ''
        elif n and k == 'Account Flags':
            n['aktywny'] = 'D' not in v
    return w


# ---------- udzialy ----------
def udzialy():
    """{udzial: {opcja: wartosc}} tak, jak widzi je Samba."""
    w = sekcje(uruchom('testparm', '-s'))
    # Udzial opisany w dwoch plikach traci w Sambie opcje modulow (np. recycle:repository) z pierwszego z nich, wiec biore je z smb.conf.
    for s, x in sekcje(czytaj(SMB)).items():
        for k, v in x.items():
            if ':' in k and s in w:
                w[s].setdefault(k, v)
    return w


def sekcje(tekst):
    w, u = {}, None
    for l in tekst.splitlines():
        m = re.fullmatch(r'\[(.+)\]', l.strip())
        if m:
            u = None if m[1].lower() in INNE else w.setdefault(m[1], {})
        elif u is not None and '=' in l and l.strip()[0] not in '#;':
            k, v = (x.strip() for x in l.split('=', 1))
            if v:
                u[k] = v
    return w


def lista(x, k):
    return x.get(k, '').replace(',', ' ').split()


def tak(x, k, domyslnie):
    return x.get(k, domyslnie).lower() in ('yes', 'true', '1')


def skrot(u):
    """To, od czego zalezy dostep: po zapisie Samba musi podac dokladnie to samo."""
    return {s: (x.get('path'), lista(x, 'valid users'), lista(x, 'read list'), lista(x, 'write list'), x.get('force user', ''),
                tak(x, 'read only', 'yes'), tak(x, 'guest ok', 'no'), tak(x, 'browseable', 'yes')) for s, x in u.items()}


def tylko_ogolne(t):
    """smb.conf bez udzialow."""
    w, zostaje = [], True
    for l in t.splitlines(True):
        m = re.match(r'\s*\[(.+?)\]', l)
        if m:
            zostaje = m[1].strip().lower() in INNE
        if zostaje:
            w.append(l)
    return ''.join(w)


def czytaj(p):
    with open(p, encoding='utf-8') as f:
        return f.read()


def zapisz_udzialy(u, rozlacz=()):
    ogolne = czytaj(SMB)
    if not re.search(r'^include = %s$' % re.escape(KONF), ogolne, re.M):
        raise Blad('Ustawienia Samby nie są połączone z panelem. Uruchom jeszcze raz polecenie włączające SMB Managera.')
    stare = czytaj(KONF) if os.path.exists(KONF) else GLOBALNE
    tekst = GLOBALNE
    if any(tak(x, 'guest ok', 'no') for x in u.values()):
        tekst += '   map to guest = Bad User\n'
    for s, x in u.items():
        tekst += '\n[%s]\n' % s + ''.join('   %s = %s\n' % (k, v) for k, v in x.items() if v != '')
    if not os.path.exists(KOPIA):
        shutil.copy2(SMB, KOPIA)
    try:
        zapisz(KONF, tekst)
        if tylko_ogolne(ogolne) != ogolne:
            zapisz(SMB, tylko_ogolne(ogolne))
        if skrot(udzialy()) != skrot(u):
            raise Blad('Samba nie przyjęła nowych ustawień. Przywrócono poprzednie.')
    except Exception:
        zapisz(SMB, ogolne)
        zapisz(KONF, stare)
        raise
    uruchom('smbcontrol', 'all', 'reload-config', wolno=True)
    for s in rozlacz:  # nowy dostep obowiazuje od nastepnego polaczenia, a Windows laczy sie sam
        uruchom('smbcontrol', 'smbd', 'close-share', s, wolno=True)


def dyski():
    w = {BAZA_SD}
    for l in czytaj(MONTOWANIA).splitlines():
        p = l.split()
        m = re.sub(r'\\([0-7]{3})', lambda x: chr(int(x[1], 8)), p[1])
        if p[0].startswith('/dev/') and re.match(r'/(mnt|media|srv)/', m):
            w.add(m)
    return w


def folder(dysk, f):
    """Sciezka folderu na dysku; tworzy go, jesli nie istnieje. Nie przechodzi przez dowiazania."""
    if dysk not in dyski():
        raise Blad('Tego dysku już nie ma. Odśwież stronę.')
    czesci = [] if f == '/' else f.split('/') if isinstance(f, str) else ['']
    if len(czesci) > 8 or any(not re.fullmatch(r"[\w#@][\w .&()+,'#@-]{0,79}", c) or c[-1] in ' .' for c in czesci):
        raise Blad('Nazwa folderu może mieć litery, cyfry, spacje i znaki - _ . ( ) & +, a na początku literę lub cyfrę.')
    p = pwd.getpwnam(WLASCICIEL)
    gdzie = [dysk]
    if dysk == BAZA_SD:
        gdzie, czesci = [os.path.dirname(BAZA_SD)], [os.path.basename(BAZA_SD)] + czesci
    fd = os.open(gdzie[0], os.O_RDONLY | os.O_DIRECTORY)
    try:
        for c in czesci:
            try:
                os.mkdir(c, 0o755, dir_fd=fd)
                nowy = True
            except FileExistsError:
                nowy = False
            dalej = os.open(c, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = dalej
            if nowy:
                try:
                    os.fchown(fd, p.pw_uid, p.pw_gid)
                except OSError:
                    pass  # exFAT, NTFS i FAT nie maja wlascicieli plikow
            gdzie.append(c)
    except OSError:
        raise Blad('Nie można użyć folderu „%s”. Może to plik albo skrót, albo dysk jest tylko do odczytu.' % '/'.join(czesci))
    finally:
        os.close(fd)
    return os.path.join(*gdzie)


def nazwa_udzialu(n, ukryty):
    if not isinstance(n, str) or not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_-]{0,39}', n) or n.lower() in ('global', 'homes', 'printers', 'ipc', 'admin', 'print'):
        raise Blad('Nazwa udziału może mieć litery bez polskich znaków, cyfry, - i _, najwyżej 40 znaków.')
    return n + '$' if ukryty else n


def udzial(d):
    u, stary = udzialy(), d.get('stary') or ''
    if stary and stary not in u:
        raise Blad('Nie ma udziału „%s”.' % str(stary)[:40])
    przed = u.get(stary, {})
    x = dict(przed)
    ukryty, gosc, kosz, odczyt = (d.get(k) is True for k in ('ukryty', 'gosc', 'kosz', 'tylko_odczyt'))
    bez = stary[:-1] if stary.endswith('$') else stary
    if stary and d.get('nazwa') == bez and ukryty == (not tak(x, 'browseable', 'yes')):
        n = stary  # nazwa bez zmian, takze gdy powstala poza panelem
    else:
        n = nazwa_udzialu(d.get('nazwa'), ukryty)
    if any(s.lower() == n.lower() for s in u if s != stary):
        raise Blad('Udział „%s” już istnieje.' % n)
    opis = d.get('komentarz') or ''
    if not isinstance(opis, str) or len(opis) > 80 or not opis.isprintable() or re.search(r'[%\\"]', opis):
        raise Blad('Opis może mieć do 80 znaków, bez cudzysłowu, procentu i ukośnika.')
    maski = [d.get('maska_plikow'), d.get('maska_folderow')]
    if not all(isinstance(m, str) and re.fullmatch(r'0[67][0-7]{2}', m) for m in maski) or maski[1][1] != '7':
        raise Blad('Maska to cztery cyfry, np. 0664 dla plików i 0775 dla folderów.')
    znane, dostep = konta(), d.get('dostep')
    if not isinstance(dostep, dict) or any(k not in znane or v not in ('zapis', 'odczyt', '') for k, v in dostep.items()):
        raise Blad('Nieprawidłowe uprawnienia.')
    # wpisy spoza listy kont SMB (np. grupy dodane recznie) zostaja
    obce = [k for k in lista(x, 'valid users') if k not in znane and k != GOSC]
    kto = obce + [k for k, v in dostep.items() if v]
    tylko = [k for k in lista(x, 'read list') if k in obce] + [k for k, v in dostep.items() if v == 'odczyt']
    if gosc:
        kto, tylko = kto + [GOSC], tylko + [GOSC]
    if not kto:  # pusta lista znaczylaby dla Samby: wszyscy
        raise Blad('Daj dostęp przynajmniej jednemu użytkownikowi.')
    x.update({'comment': opis.strip(), 'browseable': 'no' if ukryty else 'yes', 'guest ok': 'yes' if gosc else 'no', 'read only': 'yes' if odczyt else 'no',
              'valid users': ' '.join(kto), 'read list': ' '.join(tylko), 'create mask': maski[0], 'directory mask': maski[1]})
    x.pop('write list', None)
    if kto != [WLASCICIEL]:
        x.setdefault('force user', WLASCICIEL)  # pliki naleza do wlasciciela, inni nie mieliby do nich dostepu
    moduly = [m for m in lista(x, 'vfs objects') if m != 'recycle']
    x['vfs objects'] = ' '.join(moduly + ['recycle'] * kosz)
    if kosz:
        for k, v in (('repository', '.kosz'), ('keeptree', 'yes'), ('versions', 'yes'), ('touch', 'yes'), ('directory_mode', '0755')):
            x.setdefault('recycle:' + k, v)
    if not stary or d.get('dysk') is not None:
        x['path'] = folder(d.get('dysk'), d.get('folder'))
    x = {k: v for k, v in x.items() if v != ''}
    nowe = {(n if s == stary else s): (x if s == stary else y) for s, y in u.items()}
    nowe[n] = x
    inny = stary and (n != stary or skrot({'': x}) != skrot({'': przed}))
    zapisz_udzialy(nowe, [stary] if inny else [])
    return {'ok': ('Zapisano udział „%s”.' if stary else 'Utworzono udział „%s”.') % n}


def udzial_usun(n):
    u = udzialy()
    if n not in u:
        raise Blad('Nie ma udziału „%s”.' % str(n)[:40])
    del u[n]
    zapisz_udzialy(u, [n])
    return {'ok': 'Usunięto udział „%s”. Pliki na dysku zostały.' % n}


def odbierz(n):
    """Usuwa konto ze wszystkich udzialow."""
    u, zmienione = udzialy(), []
    for s, x in u.items():
        if any(n in lista(x, k) for k in ('valid users', 'read list', 'write list')):
            zmienione.append(s)
            for k in ('valid users', 'read list', 'write list'):
                if k in x:
                    x[k] = ' '.join(i for i in lista(x, k) if i != n)
            if not x.get('valid users'):
                raise Blad('Udział „%s” zostałby bez użytkowników. Daj dostęp komuś innemu albo usuń ten udział.' % s)
    if zmienione:
        zapisz_udzialy(u, zmienione)


def zapisz(p, t):
    with open(p + '.tmp', 'w', encoding='utf-8') as f:
        f.write(t)
        f.flush()
        os.fsync(f.fileno())
    os.chmod(p + '.tmp', 0o644)
    os.replace(p + '.tmp', p)


def haslo_ok(h):
    if not isinstance(h, str) or not 8 <= len(h) <= 120 or not h.isprintable():
        raise Blad('Hasło musi mieć od 8 do 120 znaków.')
    return h


def sesje():
    try:
        j = json.loads(uruchom('smbstatus', '-j', wolno=True))
    except ValueError:
        return []
    otwarte = {}
    for t in (j.get('tcons') or {}).values():
        if t.get('service') != 'IPC$':
            otwarte.setdefault(str(t.get('session_id')), set()).add(str(t.get('service')))
    w = []
    for i, s in (j.get('sessions') or {}).items():
        w.append({'kto': str(s.get('username') or '?'), 'ip': str(s.get('remote_machine') or s.get('hostname') or ''),
                  'udzialy': sorted(otwarte.get(str(s.get('session_id', i)), []))})
    return w


def stan():
    return {'uzytkownicy': [{'nazwa': n, 'nasz': nasz(n), **k} for n, k in konta().items()], 'sesje': sesje()}


def restart():
    uruchom('systemctl', 'restart', 'smbd', 'nmbd')
    if uruchom('systemctl', 'is-active', 'smbd', wolno=True).strip() != 'active':
        raise Blad('Samba nie uruchomiła się ponownie. Sprawdź dziennik serwera.')
    return {'ok': 'Samba uruchomiona ponownie.'}


def logi(dni):
    """Bez dni: tylko potwierdza, ze umie. 0: czysci. 30: usuwa wpisy starsze niz 30 dni."""
    if dni is None:
        return {'logi': True}
    if dni not in (0, 30) or isinstance(dni, bool):
        raise Blad('Nieprawidłowe dane.')
    granica = (datetime.date.today() - datetime.timedelta(days=30)).isoformat()
    for p in LOGI if dni == 0 else LOGI[:2]:
        if os.path.islink(p) or not os.path.isfile(p):
            continue
        # ten sam plik, bo Samba ma go otwartego
        with open(p, 'r+', encoding='utf-8', errors='surrogateescape') as f:
            zostaje = []
            if dni:
                wszystkie = f.readlines()
                for l in wszystkie:
                    m = re.search(r'\{"timestamp": "(\d{4}-\d\d-\d\d)', l)
                    if m and m[1] >= granica:
                        zostaje.append(l)
                if not any('timestamp' in l and l not in zostaje for l in wszystkie):
                    continue  # nic starego
                f.seek(0)
            f.truncate(0)
            f.writelines(zostaje)
    return {'logi': True, 'ok': 'Wyczyszczono.'}


def main(d):
    akcja, n = d.get('akcja'), d.get('nazwa')
    if akcja == 'logi':
        return logi(d.get('dni'))
    if akcja == 'stan':
        return stan()
    if akcja == 'restart':
        return restart()
    if akcja == 'przejmij':
        zapisz_udzialy(udzialy())
        return {'ok': 'Udziały są gotowe do zmian w panelu.'}
    if akcja == 'udzial':
        return udzial(d)
    if akcja == 'udzial-usun':
        return udzial_usun(n)
    if not isinstance(n, str) or not re.fullmatch(r'[a-z][a-z0-9_-]{1,30}', n):
        raise Blad('Nazwa: od 2 do 31 małych liter, cyfr, „-” lub „_”, na początku litera.')
    if akcja == 'haslo':
        if n not in konta() or not (nasz(n) or n == WLASCICIEL):
            raise Blad('Nie ma takiego użytkownika SMB.')
        h = haslo_ok(d.get('haslo'))
        uruchom('smbpasswd', '-s', n, wejscie=h + '\n' + h + '\n')
        return {'ok': 'Zmieniono hasło SMB użytkownika „%s”.' % n}
    if akcja == 'dodaj':
        h, rola = haslo_ok(d.get('haslo')), d.get('rola') or ROLE[0]
        if rola not in ROLE:
            raise Blad('Nieznana rola.')
        try:
            pwd.getpwnam(n)
        except KeyError:
            pass
        else:
            raise Blad('Nazwa „%s” jest już zajęta.' % n)
        uruchom('useradd', '-M', '-N', '-d', '/nonexistent', '-g', 'nogroup', '-s', '/usr/sbin/nologin', '-c', ZNACZNIK, n)
        try:
            uruchom('smbpasswd', '-s', '-a', n, wejscie=h + '\n' + h + '\n')
            uruchom('pdbedit', '-r', '-u', n, '-N', rola)
        except Exception:
            uruchom('smbpasswd', '-x', n, wolno=True)
            uruchom('userdel', n, wolno=True)
            raise
        return {'ok': 'Dodano użytkownika „%s”.' % n}
    if not nasz(n):
        raise Blad('Tego konta nie można zmieniać z panelu.')
    if akcja == 'usun':
        odbierz(n)
        uruchom('smbpasswd', '-x', n, wolno=True)
        uruchom('userdel', n)
        return {'ok': 'Usunięto użytkownika „%s”. Pliki na dysku zostały.' % n}
    raise Blad('Nieznana czynność.')


if __name__ == '__main__':
    os.umask(0o022)
    try:
        with open('/run/panel-smb.lock', 'w') as blokada:
            fcntl.flock(blokada, fcntl.LOCK_EX)
            polecenie = json.loads(sys.stdin.read(20000))
            wynik = main(polecenie if isinstance(polecenie, dict) else {})
    except Blad as e:
        wynik = {'blad': str(e)}
    except Exception as e:
        wynik = {'blad': 'Nieoczekiwany błąd pomocnika: %s' % type(e).__name__}
    print(json.dumps(wynik, ensure_ascii=True))
