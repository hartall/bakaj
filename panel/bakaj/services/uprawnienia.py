"""Jednorazowe zgody administratora uruchamiane przyciskiem zamiast poleceniem w Terminalu.

Uruchamia tylko skrypty z listy SKRYPTY, bez zadnych argumentow od przegladarki. Haslo systemowe trafia wylacznie na wejscie sudo:
nie jest zapisywane, nie ma go w argumentach, w dzienniku ani w odpowiedzi serwera. Skrypt go nie widzi, bo dostaje puste wejscie.
"""
import os, pwd, re, subprocess, threading, time
from bakaj.core.bledy import Blad

TU = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SKRYPTY = {'jellyfin': 'jellyfin-dyski.sh', 'aktualizacje': 'akt-instaluj.sh', 'dyski': 'woluminy-instaluj.sh', 'szyfr': 'szyfr-instaluj.sh',
           'smb': 'udzialy-instaluj.sh', 'siec': 'siec-instaluj.sh'}
START = '@bakaj-start@'  # sudo przyjelo haslo i skrypt ruszyl
PROBY, KARA = 5, 600  # po tylu zlych haslach przerwa na tyle sekund
LINIE = 200
blok = threading.Lock()
stan_pracy = {'trwa': False, 'co': '', 'nr': 0, 'linie': [], 'ok': None}
zle = []


def konto():
    try:
        return pwd.getpwuid(os.getuid()).pw_name
    except (KeyError, AttributeError):
        return ''


def postep():
    return dict(stan_pracy, linie=list(stan_pracy['linie']), konto=konto())


def powod_odmowy(t):
    if re.search(r'not in the sudoers|not allowed to', t):
        return 'To konto nie ma praw administratora na Raspberry Pi.'
    if 'password' in t.lower():
        return 'Złe hasło do Raspberry Pi. To hasło, którego używasz w Terminalu, a nie hasło do panelu.'
    return 'Raspberry Pi nie pozwoliło uruchomić tej zmiany. Spróbuj ponownie za chwilę.'


def uruchom(d, zajety):
    """zajety() zwraca powod, dla ktorego nie wolno teraz niczego uruchamiac ponownie, albo ''."""
    co, haslo = d.get('co'), d.get('haslo')
    if not isinstance(co, str) or co not in SKRYPTY:
        raise Blad('Nieznana zmiana.')
    if not isinstance(haslo, str) or not haslo or len(haslo) > 512 or re.search(r'[\r\n\0]', haslo):
        raise Blad('Wpisz hasło do Raspberry Pi.')
    skrypt = os.path.join(TU, SKRYPTY[co])
    if os.path.islink(skrypt) or not os.path.isfile(skrypt):
        raise Blad('Brakuje pliku %s. Zaktualizuj panel.' % SKRYPTY[co])
    with blok:
        if stan_pracy['trwa']:
            raise Blad('Poprzednia zmiana jeszcze trwa.')
        zle[:] = [t for t in zle if t > time.time() - KARA]
        if len(zle) >= PROBY:
            raise Blad('Za dużo złych haseł. Spróbuj ponownie za 10 minut.')
        p = zajety()
        if p:
            raise Blad(p)
        stan_pracy.update(trwa=True, co=co, nr=stan_pracy['nr'] + 1, linie=[], ok=None)
    odpowiedz, odmowa = threading.Event(), []
    try:
        # -k: haslo sprawdzane za kazdym razem. </dev/null: reszta wejscia, z haslem wlacznie, nie dochodzi do skryptu.
        r = subprocess.Popen(['sudo', '-k', '-S', '-p', '', '--', 'sh', '-c', 'echo %s; exec sh "$0" </dev/null' % START, skrypt], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', env=dict(os.environ, LC_ALL='C'))
    except OSError:
        stan_pracy.update(trwa=False, ok=False)
        raise Blad('Nie udało się uruchomić programu sudo.')
    threading.Thread(target=pilnuj, args=(r, odpowiedz, odmowa), daemon=True).start()
    try:
        r.stdin.write(haslo + '\n')
        r.stdin.close()
    except OSError:
        pass  # sudo juz sie zakonczylo, powod odczyta pilnuj()
    odpowiedz.wait(40)
    if odmowa:
        if odmowa[0].startswith('Złe hasło'):
            zle.append(time.time())
        raise Blad(odmowa[0])
    return postep()


def pilnuj(r, odpowiedz, odmowa):
    ruszyl, przed = False, []
    try:
        for l in r.stdout:
            l = l.strip()
            if l == START:
                ruszyl = True
                odpowiedz.set()
            elif l and ruszyl:
                stan_pracy['linie'] = (stan_pracy['linie'] + [l[:500]])[-LINIE:]
            elif l:
                przed.append(l)
        kod = r.wait()
        r.stdout.close()
    except Exception:
        kod = 1
    finally:
        if not ruszyl:
            odmowa.append(powod_odmowy('\n'.join(przed)))
        stan_pracy.update(ok=ruszyl and kod == 0, trwa=False)
        odpowiedz.set()
