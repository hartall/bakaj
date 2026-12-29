"""SMB Manager na udawanej Sambie: testparm laczy prawdziwe pliki z folderu tymczasowego, zadne konto ani usluga nie jest ruszana."""
import importlib.machinery, importlib.util, os, re, sys, tempfile, unittest
from unittest import mock

KORZEN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(KORZEN, 'panel'), os.path.join(KORZEN, 'tools')]
import atrapy
atrapy.wstaw()
with mock.patch('threading.Thread.start'):
    import smb

_l = importlib.machinery.SourceFileLoader('udzialy_root', os.path.join(KORZEN, 'panel', 'udzialy-root.py'))
sys.dont_write_bytecode = True
root = importlib.util.module_from_spec(importlib.util.spec_from_loader('udzialy_root', _l))
_l.exec_module(root)

SMB = '''[global]
   workgroup = WORKGROUP
   map to guest = never
[torrenty]
   path = /home/hartall/media-server/torrenty
   valid users = hartall
   read only = no
   create mask = 0644
[dysk]
   path = /mnt/media
   valid users = hartall
   read only = no
   create mask = 0644
   directory mask = 0755
   vfs objects = recycle
   recycle:repository = .kosz

# panel mediow
[global]
include = %s
'''
NOWY = {'akcja': 'udzial', 'nazwa': 'Filmy', 'komentarz': 'Filmy rodzinne, żółte', 'dysk': '/mnt/media', 'folder': 'Filmy', 'gosc': False, 'ukryty': False, 'kosz': True, 'tylko_odczyt': False,
        'maska_plikow': '0664', 'maska_folderow': '0775', 'dostep': {'hartall': 'zapis', 'rodzina': 'odczyt'}}


class Podstawa(unittest.TestCase):
    def setUp(self):
        t = self.t = tempfile.mkdtemp()
        self.smb, self.konf = os.path.join(t, 'smb.conf').replace('\\', '/'), os.path.join(t, 'panel.conf').replace('\\', '/')
        self.pisz(self.smb, SMB % self.konf)
        self.pisz(self.konf, root.GLOBALNE + '\n[torrenty]\n   valid users = hartall\n   read list = \n\n[dysk]\n   valid users = hartall\n   read list = \n')
        self.polecenia, self.psuj, self.konta = [], None, {k: {'rola': '', 'aktywny': True} for k in ('hartall', 'rodzina', 'salon')}
        self.foldery = []
        for m in (mock.patch.object(root, 'SMB', self.smb), mock.patch.object(root, 'KONF', self.konf), mock.patch.object(root, 'KOPIA', self.smb + '.kopia'), mock.patch.object(root, 'uruchom', self.uruchom),
                  mock.patch.object(root, 'konta', lambda: self.konta), mock.patch.object(root, 'folder', self.folder), mock.patch.object(root, 'nasz', lambda n: n != 'hartall')):
            m.start()
            self.addCleanup(m.stop)

    def pisz(self, p, t):
        with open(p, 'w', encoding='utf-8', newline='') as f:
            f.write(t)

    def folder(self, dysk, f):
        self.foldery.append((dysk, f))
        return dysk + ('' if f == '/' else '/' + f)

    def samba(self):
        """Laczy sekcje z obu plikow tak jak Samba: pozniejsza wartosc wygrywa, pusta znaczy domyslna, a ponowne otwarcie sekcji gubi opcje modulow."""
        w, u = {}, None
        for l in (root.czytaj(self.smb).replace('include = ' + self.konf, root.czytaj(self.konf))).splitlines():
            m = re.fullmatch(r'\s*\[(.+)\]\s*', l)
            if m:
                u = w.setdefault(m[1], {})
                for k in [k for k in u if ':' in k]:
                    del u[k]
            elif '=' in l and not l.lstrip().startswith('#'):
                k, v = (x.strip() for x in l.split('=', 1))
                u[k] = v
        if self.psuj:
            self.psuj(w)
        return '\n'.join('[%s]\n' % s + ''.join('\t%s = %s\n' % (k, {'yes': 'Yes', 'no': 'No'}.get(v, v)) for k, v in x.items() if v) for s, x in w.items())

    def uruchom(self, *a, wejscie=None, wolno=False):
        if a[0] == 'testparm':
            return self.samba()
        self.polecenia.append(a)
        return ''

    def rob(self, **x):
        return root.main({**NOWY, **x})

    def pliki(self):
        return root.czytaj(self.smb), root.czytaj(self.konf)


class Udzialy(Podstawa):
    def test_nowy_udzial_nie_zmienia_starych(self):
        przed = root.udzialy()
        self.assertEqual(self.rob()['ok'], 'Utworzono udział „Filmy”.')
        po = root.udzialy()
        nowy = po.pop('Filmy')
        bez_pustych = lambda u: {s: {k: v.lower() for k, v in x.items() if v} for s, x in u.items()}
        self.assertEqual(bez_pustych(po), bez_pustych(przed))
        self.assertEqual((nowy['path'], nowy['valid users'], nowy['read list'], nowy['force user'], nowy['read only']), ('/mnt/media/Filmy', 'hartall rodzina', 'rodzina', 'hartall', 'No'))
        ogolne, _ = self.pliki()
        self.assertIn('workgroup = WORKGROUP', ogolne)
        self.assertIn('include = ' + self.konf, ogolne)
        self.assertNotIn('[dysk]', ogolne)
        self.assertEqual(root.czytaj(self.smb + '.kopia'), SMB % self.konf)
        self.assertFalse([p for p in self.polecenia if 'close-share' in p])  # nikogo nie rozlacza

    def test_przejecie_przywraca_opcje_kosza(self):
        self.assertNotIn('recycle:repository', self.samba())
        self.assertIn('ok', root.main({'akcja': 'przejmij'}))
        self.assertIn('recycle:repository = .kosz', self.samba())
        raz = self.pliki()
        root.main({'akcja': 'przejmij'})
        self.assertEqual(self.pliki(), raz)

    def test_edycja_obcego_udzialu_zostawia_folder_i_opcje(self):
        self.rob(stary='dysk', nazwa='dysk', komentarz='', dysk=None, folder=None, dostep={'hartall': 'zapis', 'salon': 'odczyt'})
        x = root.udzialy()['dysk']
        self.assertEqual((x['path'], x['recycle:repository'], x['valid users'], x['read list']), ('/mnt/media', '.kosz', 'hartall salon', 'salon'))
        self.assertEqual(self.foldery, [])
        self.assertIn(('smbcontrol', 'smbd', 'close-share', 'dysk'), self.polecenia)

    def test_samba_nie_przyjela(self):
        przed = self.pliki()
        for psuj in (lambda w: w['dysk'].pop('valid users'), lambda w: w.pop('Filmy', 0), lambda w: w['dysk'].update({'guest ok': 'yes'})):
            self.psuj = lambda w: psuj(w) if 'Filmy' in root.czytaj(self.konf) else None
            with self.assertRaisesRegex(root.Blad, 'nie przyjęła'):
                self.rob()
            self.assertEqual(self.pliki(), przed)

    def test_nikt_nie_zostaje_z_pusta_lista(self):
        przed = self.pliki()
        for d in ({}, {'hartall': ''}):
            with self.assertRaisesRegex(root.Blad, 'przynajmniej jednemu'):
                self.rob(dostep=d)
        self.rob(dostep={'salon': 'zapis'})
        with self.assertRaisesRegex(root.Blad, 'bez użytkowników'):
            root.main({'akcja': 'usun', 'nazwa': 'salon'})
        self.assertIn('salon', root.udzialy()['Filmy']['valid users'])
        self.assertFalse([p for p in self.polecenia if p[0] == 'userdel'])
        self.assertNotEqual(self.pliki(), przed)

    def test_gosc_tylko_czyta(self):
        self.rob(gosc=True, dostep={'hartall': 'zapis'})
        x = root.udzialy()['Filmy']
        self.assertEqual((x['guest ok'], x['valid users'], x['read list']), ('Yes', 'hartall nobody', 'nobody'))
        self.assertIn('map to guest = Bad User', self.pliki()[1])
        self.assertNotIn('nobody', root.udzialy()['dysk']['valid users'])
        root.main({'akcja': 'udzial-usun', 'nazwa': 'Filmy'})
        self.assertNotIn('map to guest', self.pliki()[1])

    def test_zmiana_nazwy_i_ukrycie(self):
        self.rob()
        self.rob(stary='Filmy', ukryty=True, dysk=None)
        self.assertEqual(list(root.udzialy()), ['torrenty', 'dysk', 'Filmy$'])
        self.rob(stary='Filmy$', ukryty=True, dysk=None, komentarz='x')
        self.assertEqual(root.udzialy()['Filmy$']['browseable'], 'No')
        with self.assertRaisesRegex(root.Blad, 'już istnieje'):
            self.rob(nazwa='DYSK')

    def test_usuniecie_udzialu_i_konta(self):
        self.rob()
        root.main({'akcja': 'usun', 'nazwa': 'rodzina'})
        self.assertEqual((root.udzialy()['Filmy']['valid users'], 'read list' in root.udzialy()['Filmy']), ('hartall', False))
        root.main({'akcja': 'udzial-usun', 'nazwa': 'Filmy'})
        self.assertEqual(list(root.udzialy()), ['torrenty', 'dysk'])

    def test_zle_dane(self):
        przed = self.pliki()
        for x in ({'nazwa': 'global'}, {'nazwa': 'a]\n[b'}, {'nazwa': 'Zdjęcia'}, {'nazwa': None}, {'komentarz': 'a\n path = /'}, {'komentarz': 'koniec\\'}, {'komentarz': '%u'}, {'maska_plikow': '4777'},
                  {'maska_folderow': '0664'}, {'dostep': {'root': 'zapis'}}, {'dostep': {'hartall': 'x'}}, {'dostep': None}, {'stary': 'nie ma'}):
            with self.subTest(x=x), self.assertRaises(root.Blad):
                self.rob(**x)
        self.assertEqual(self.pliki(), przed)


class Folder(unittest.TestCase):
    def test_poza_dyskiem_nic_nie_wolno(self):
        with tempfile.TemporaryDirectory() as t:
            m = os.path.join(t, 'mounts')
            with open(m, 'w') as f:
                f.write('/dev/mmcblk0p2 / ext4 rw 0 0\n/dev/sda1 /mnt/media ext4 rw 0 0\n/dev/sdb1 /media/hartall/M\\040J ntfs rw 0 0\ntmpfs /mnt/x tmpfs rw 0 0\n')
            with mock.patch.object(root, 'MONTOWANIA', m):
                self.assertEqual(root.dyski(), {root.BAZA_SD, '/mnt/media', '/media/hartall/M J'})
                for d, f in (('/', 'etc'), ('/home/hartall', 'x'), ('/mnt/x', 'x'), (None, 'x'), ('/mnt/media', '../../etc'), ('/mnt/media', 'a/../b'), ('/mnt/media', ''), ('/mnt/media', '/etc'),
                             ('/mnt/media', '.ukryty'), ('/mnt/media', 'a%u'), ('/mnt/media', 'a\nb'), ('/mnt/media', 'a '), ('/mnt/media', None)):
                    with self.subTest(d=d, f=f), self.assertRaises(root.Blad):
                        root.folder(d, f)


class Panel(unittest.TestCase):
    def test_opis_udzialu(self):
        u = dict(smb.udzialy('[global]\n\tworkgroup = X\n[dysk]\n\tpath = /mnt/media\n\tread only = No\n\tvalid users = hartall a\n\tread list = a\n\tvfs objects = recycle\n[Kopie$]\n\tpath = /mnt/media/Kopie/Stare\n'
                             '\tbrowseable = No\n[wspolny]\n\tpath = /opt/x\n\tread only = No\n'))
        o = {n: smb.opis_udzialu(n, x, ['/mnt/media'], ['hartall', 'a', 'b']) for n, x in u.items()}
        self.assertEqual((o['dysk']['cel'], o['dysk']['folder'], o['dysk']['kosz'], o['dysk']['dostep']), ('/mnt/media', '/', True, {'hartall': 'zapis', 'a': 'odczyt', 'b': ''}))
        self.assertEqual((o['Kopie$']['folder'], o['Kopie$']['ukryty'], o['Kopie$']['tylko_odczyt'], o['Kopie$']['wszyscy']), ('Kopie/Stare', True, True, True))
        self.assertEqual((o['wspolny']['cel'], o['wspolny']['dostep']['b']), ('', 'zapis'))

    def test_do_pomocnika_ida_tylko_znane_pola(self):
        with mock.patch.object(smb, 'root', lambda d: {'ok': d}):
            self.assertEqual(smb.zmien({'akcja': 'usun', 'nazwa': 'a', 'x': 1}), {'akcja': 'usun', 'nazwa': 'a'})
            with self.assertRaises(smb.Blad):
                smb.zmien({'akcja': 'stan'})


if __name__ == '__main__':
    unittest.main()
