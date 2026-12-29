"""Jakosc interfejsu na telewizorze: wybor Full HD albo 4K, powrot po filmie 4K i telewizory bez jednego z trybow."""
import os, subprocess, sys, tempfile, unittest

KORZEN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROBA = '''
import sys
sys.path[:0] = [%r, %r]
import atrapy
atrapy.wstaw()
import os
import ekran as e
from bakaj.core.bledy import Blad
os.makedirs(e.DANE, exist_ok=True)
T = {'tryb': '3840x2160', 'sa': ['3840x2160', '1920x1080'], 'dziala': True}
zmiany = []
def randr(*a):
    if a:
        if T['dziala']:
            T['tryb'] = a[3].split('@')[0]
            zmiany.append(T['tryb'])
        return ''
    return 'HDMI-A-1 "LG"\\n  Modes:\\n' + ''.join('    %%s px, 60.000000 Hz%%s\\n' %% (r, ' (preferred, current)' if r == T['tryb'] else '') for r in T['sa'])
e._randr = randr

# bez wyboru nic sie nie zmienia, takze przy filmie 4K
assert e.ustaw({}) == {'dostepne': True, 'jakosc': '4k'} and not e.film_start(3840) and zmiany == []
# Full HD, film 4K na czas filmu w 4K, potem powrot
assert e.ustaw({'jakosc': 'fhd'})['jakosc'] == 'fhd' and zmiany == ['1920x1080']
assert not e.film_start(1920) and e.film_start(3840) and T['tryb'] == '3840x2160'
e.ustaw({})
assert T['tryb'] == '3840x2160', 'w trakcie filmu ekran zostaje w 4K'
e.film_koniec()
assert T['tryb'] == '1920x1080'
# telewizor sam wrocil do 4K
T['tryb'] = '3840x2160'
e.przy_starcie()
assert T['tryb'] == '1920x1080'
# nieudane przelaczenie i zle dane nie zmieniaja zapisu
T['dziala'] = False
for zle in ('4k', '8k'):
    try:
        e.ustaw({'jakosc': zle})
        raise SystemExit('brak bledu')
    except Blad:
        pass
assert e._wybor() == 'fhd' and e.film_start(3840) is False
T['dziala'] = True
# telewizor bez 4K: opcji nie ma i nic sie nie przelacza
T['sa'] = ['1920x1080']
n = len(zmiany)
assert e.ustaw({}) == {'dostepne': False, 'jakosc': 'fhd'} and not e.film_start(3840) and len(zmiany) == n
''' % (os.path.join(KORZEN, 'panel'), os.path.join(KORZEN, 'tools'))


class Ekran(unittest.TestCase):
    def test_jakosc(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            r = subprocess.run([sys.executable, '-B', '-c', PROBA], capture_output=True, text=True, encoding='utf-8',
                               env=dict(os.environ, HOME=d, USERPROFILE=d, XDG_RUNTIME_DIR=d, PANEL_DANE=d + '/dane', PANEL_TAJNE=d + '/tajne'))
        self.assertFalse(r.returncode, r.stderr[-3000:])


if __name__ == '__main__':
    unittest.main()
