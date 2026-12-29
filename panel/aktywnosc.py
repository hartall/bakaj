"""Activity Log: logowania, proby polaczen i polecenia z calego systemu, czytane z dziennika systemd."""
import ipaddress, json, os, re, subprocess, threading, time
import monitor
from bakaj.core.bledy import Blad
from bakaj.storage import jsony

TU = os.path.dirname(os.path.abspath(__file__))
PANEL = os.path.join(monitor.DANE, 'logowania.json')
ZNACZNIK = '/usr/local/lib/panel-siec/komendy.sh'
ZRODLA = ['sshd', 'sshd-session', 'sshd-auth', 'sudo', 'su', 'login', 'systemd-logind', 'passwd', 'useradd', 'usermod', 'userdel', 'groupadd', 'chpasswd',
          'panel-komenda', 'polkitd']
MAX = 3000
SEKRET = re.compile(r'''(?ix)( (?<![a-z]) (?:pass(?:word|wd)?|haslo|hasło|token|secret|api[-_]?key|key|authorization|bearer) ["']? (?:\s*[=:]\s*|\s+) ["']? ) [^\s"']+''')
blok = threading.Lock()


def zapisz_panel(ip, ok):
    with blok:
        l = jsony.wczytaj(PANEL, [])
        granica = time.time() - 30 * 86400
        jsony.zapisz(PANEL, [x for x in l if x['t'] > granica][-1999:] + [{'t': int(time.time()), 'ip': ip, 'ok': ok}])


def skad(ip):
    try:
        a = ipaddress.ip_address(ip.split('%')[0])
        return ip if a.is_private or a.is_loopback else ip + ' (z internetu)'
    except ValueError:
        return ip


def ukryj(t):
    """Hasla wpisane w poleceniach nie trafiaja na strone."""
    t = re.sub(r'(://[^/\s:@]+:)[^@\s]+@', r'\1***@', t)
    t = re.sub(r'(?i)(\b(?:mysql|mysqldump|sshpass)\b.*?\s-p)\S+', r'\1***', t)
    return SEKRET.sub(r'\1***', t)


def wpis(e):
    """(rodzaj, kto, skad, tekst, zle) albo None, gdy wpis nic nie wnosi."""
    z, m = e.get('SYSLOG_IDENTIFIER') or '', e.get('MESSAGE') or ''
    if isinstance(m, list):
        m = bytes(m).decode('utf-8', 'replace')
    if z.startswith('sshd'):
        r = re.match(r'Accepted (\S+) for (\S+) from (\S+)', m)
        if r:
            return 'ssh', r[2], skad(r[3]), 'Zalogowano przez SSH (%s)' % ('klucz' if r[1] == 'publickey' else 'hasło' if r[1] == 'password' else r[1]), False
        r = re.match(r'Failed (\S+) for (invalid user )?(.*?) from (\S+) port', m)
        if r:
            return None if r[1] == 'none' else ('ssh', r[3], skad(r[4]), 'Nieudane logowanie SSH' + (', nie ma takiego konta' if r[2] else ', złe hasło lub klucz'), True)
        r = re.match(r'Invalid user (.*?) from (\S+)', m)
        if r:
            return 'ssh', r[1], skad(r[2]), 'Próba SSH na konto, którego nie ma', True
        r = re.match(r'(?:Connection (?:closed|reset) by|Disconnected from) (?:(?:authenticating|invalid) user (\S*) )?(\S+) port \d+ \[preauth\]', m)
        if r:
            return 'ssh', r[1] or '', skad(r[2]), 'Połączenie SSH przerwane przed zalogowaniem', True
        r = re.match(r'(?:banner exchange|error: kex_exchange_identification|Unable to negotiate with).*?(\d+\.\d+\.\d+\.\d+)?', m)
        if r and re.match(r'banner|Unable', m):
            x = re.search(r'\d+\.\d+\.\d+\.\d+', m)
            return 'ssh', '', skad(x[0]) if x else '', 'Nieprawidłowe połączenie z SSH (np. skaner portów)', True
        r = re.match(r'Disconnected from user (\S+) (\S+) port', m)
        if r:
            return 'ssh', r[1], skad(r[2]), 'Rozłączono SSH', False
        if 'maximum authentication attempts' in m or 'Too many authentication' in m:
            x = re.search(r'\d+\.\d+\.\d+\.\d+', m)
            return 'ssh', '', skad(x[0]) if x else '', 'Za dużo prób logowania SSH', True
        return None
    if z == 'sudo':
        r = re.match(r'\s*(\S+) : (?:(.*?) ; )?TTY=(\S+) ; PWD=(.*?) ; USER=(\S+)(?: ;.*?)? ; COMMAND=(.*)', m, re.S)
        if not r:
            return None
        if r[2] and 'password' in r[2]:
            return 'sudo', r[1], '', 'Nieudane sudo (%s): %s' % ('złe hasło' if 'incorrect' in r[2] else 'nie podano hasła', ukryj(r[6])), True
        return 'sudo', r[1], '', ('Odmowa sudo: ' if r[2] else 'Jako %s: ' % r[5]) + ukryj(r[6]), bool(r[2])
    if z == 'su':
        r = re.match(r'(FAILED SU )?\(to (\S+)\) (\S+) on', m)
        return r and ('konta', r[3], '', ('Nieudane przełączenie na konto ' if r[1] else 'Przełączono na konto ') + r[2], bool(r[1]))
    if z == 'login':
        r = re.match(r'(FAILED LOGIN).*?(?:FOR .?(\w+))?', m)
        if r:
            return 'konta', r[2] or '', '', 'Nieudane logowanie przy klawiaturze', True
        r = re.match(r'pam_unix\(login:session\): session opened for user (\w+)', m)
        return r and ('konta', r[1], '', 'Zalogowano przy klawiaturze', False)
    if z == 'systemd-logind':
        if re.match(r'(System is (rebooting|powering)|The system will)', m):
            return 'system', '', '', 'Ponowne uruchamianie' if 'reboot' in m else 'Wyłączanie systemu', False
        return None
    if z in ('passwd', 'chpasswd', 'useradd', 'usermod', 'userdel', 'groupadd'):
        return None if 'gkr-pam' in m else ('konta', '', '', '%s: %s' % (z, m[:300]), False)
    if z == 'panel-komenda':
        p = m.split('\t', 3)
        if len(p) < 4:
            return None
        return 'polecenia', p[0], skad(p[1]) if p[1] else '', ukryj(p[3]), p[2] not in ('0', '130')
    if z == 'polkitd':
        r = re.search(r'FAILED to authenticate.*?for action (\S+)', m)
        return r and ('konta', '', '', 'Odmowa uprawnień: ' + r[1], True)


def dziennik(od):
    a = ['journalctl', '--no-pager', '-q', '-o', 'json', '--output-fields=MESSAGE,SYSLOG_IDENTIFIER', '--since', '@%d' % od, '-n', '60000', '-r']
    a += [x for z in ZRODLA for x in ('-t', z)]
    try:
        r = subprocess.run(a, capture_output=True, timeout=40, env=dict(os.environ, LC_ALL='C.UTF-8'))
    except (OSError, subprocess.TimeoutExpired):
        raise Blad('Nie udało się odczytać dziennika systemu.')
    w, pop = [], None
    for l in r.stdout.splitlines():
        try:
            e = json.loads(l)
            x = wpis(e)
            t = int(e['__REALTIME_TIMESTAMP']) // 1000000
        except (ValueError, KeyError, TypeError):
            continue
        if not x:
            continue
        n = dict(zip(('rodzaj', 'kto', 'skad', 'tekst', 'zle'), x), t=t, ile=1)
        klucz = x[:4]
        if pop and pop[0] == klucz and x[0] != 'polecenia' and pop[1]['pierwszy'] - t < 300:  # seria takich samych prob
            pop[1].update(ile=pop[1]['ile'] + 1, pierwszy=t)
            continue
        n['pierwszy'] = t
        pop = (klucz, n)
        w.append(n)
    return w


def starty(od):
    w = []
    try:
        for b in json.loads(monitor.polecenie(['journalctl', '--list-boots', '-o', 'json', '--no-pager']) or '[]'):
            t = b['first_entry'] // 1000000
            if t >= od:
                w.append({'t': t, 'pierwszy': t, 'ile': 1, 'rodzaj': 'system', 'kto': '', 'skad': '', 'tekst': 'Uruchomiono Raspberry Pi', 'zle': False})
    except (ValueError, KeyError, TypeError):
        pass
    return w


def lista(d):
    g = d.get('godziny')
    if g not in (24, 72, 168, 336, 720):
        raise Blad('Nieprawidłowy zakres.')
    od = int(time.time()) - g * 3600
    w = dziennik(od) + starty(od)
    w += [{'t': x['t'], 'pierwszy': x['t'], 'ile': 1, 'rodzaj': 'panel', 'kto': '', 'skad': skad(x['ip']), 'zle': not x['ok'],
           'tekst': 'Zalogowano do panelu' if x['ok'] else 'Nieudane logowanie do panelu'} for x in jsony.wczytaj(PANEL, []) if x['t'] >= od]
    w.sort(key=lambda x: -x['t'])
    return {'wpisy': w[:MAX], 'ile': len(w), 'zle': sum(x['ile'] for x in w if x['zle'] and x['rodzaj'] in ('ssh', 'panel', 'konta')),
            'polecenia': os.path.exists(ZNACZNIK), 'instalator': 'sudo sh ' + os.path.join(TU, 'siec-instaluj.sh')}


GET = {}
POST = {'/api/aktywnosc': lista}
