"""Zaszyfrowane dyski na udawanych urzadzeniach: rozpoznawanie, klucz BitLocker, otwieranie tylko do odczytu."""
import importlib.machinery, importlib.util, json, os, random, struct, sys, time, types, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_dyski
from test_dyski import KORZEN, GB, MB, cz, ds, dyski, pi
from bakaj.core.bledy import Blad
import pliki, smb, szyfry

_l = importlib.machinery.SourceFileLoader('szyfr_root', os.path.join(KORZEN, 'panel', 'szyfr-root.py'))
root = importlib.util.module_from_spec(importlib.util.spec_from_loader('szyfr_root', _l))
_l.exec_module(root)

KLUCZ = '-'.join('%06d' % (11 * n) for n in (1, 22222, 333, 65535, 5, 60606, 7, 12345))


def windows():
    """Dysk uzytkownika: EFI, MSR, zaszyfrowana C i partycja naprawy."""
    return ds('sdb', 1000 * GB, [cz('sdb1', MB, 200 * MB, 1, fstype='vfat', parttypename='EFI System'), cz('sdb2', 201 * MB, 16 * MB, 2),
                                 cz('sdb3', 217 * MB, 998 * GB, 3, fstype='BitLocker', label='ANNA C: 28.08.2025'), cz('sdb4', 999 * GB, 700 * MB, 4, fstype='ntfs')], pttype='gpt')


def otworz(d, punkt='/mnt/bitlocker-ANNA'):
    d['children'][2]['children'] = [cz('bakaj-sdb3', 0, 998 * GB, None, type='crypt', fstype='ntfs', path='/dev/mapper/bakaj-sdb3', mountpoints=[punkt])]


class Klucz(unittest.TestCase):
    def test_klucz_odzyskiwania(self):
        self.assertEqual(len(KLUCZ), 55)
        for k in (KLUCZ, KLUCZ.replace('-', ''), ' ' + KLUCZ.replace('-', ' ') + '\n'):
            self.assertEqual(szyfry.czysty_klucz(k), KLUCZ)

    def test_literowka_i_dlugosc(self):
        with self.assertRaisesRegex(Blad, 'numer: 2'):
            szyfry.czysty_klucz(KLUCZ[:12] + str((int(KLUCZ[12]) + 1) % 10) + KLUCZ[13:])
        with self.assertRaisesRegex(Blad, 'wpisano 47'):
            szyfry.czysty_klucz(KLUCZ[:-1])
        for k in ('', '  ', None, 5):
            with self.assertRaises(Blad):
                szyfry.czysty_klucz(k)

    def test_haslo_bez_zmian(self):
        self.assertEqual(szyfry.czysty_klucz('Moje hasło - 12'), 'Moje hasło - 12')


class Rozpoznawanie(unittest.TestCase):
    def rodzaj(self, dane, start=b'', **x):
        x = cz('sdb3', MB, 10 * GB, 3, **x)
        with mock.patch.object(root, 'czytaj', lambda p, g, ile: dane[g:g + ile]):
            return root.szyfr(x, start)

    def test_z_lsblk(self):
        self.assertEqual(self.rodzaj(b'', fstype='BitLocker'), ['bitlocker', True])
        self.assertEqual(self.rodzaj(b'', fstype='crypto_LUKS'), ['luks', True])
        self.assertEqual(self.rodzaj(b'', parttype=root.CORESTORAGE.upper()), ['filevault', False])
        self.assertIsNone(self.rodzaj(b'', fstype='ntfs'))

    def test_losowe_dane(self):
        r = random.Random(1)
        for _ in range(20):
            self.assertEqual(self.rodzaj(r.randbytes(MB + root.PROBKA)), ['veracrypt', False])
        los = r.randbytes(MB + root.PROBKA)
        self.assertEqual(self.rodzaj(los, b'\0' * 100 + b'VeraCrypt Boot Loader'), ['veracrypt', True])
        self.assertEqual(self.rodzaj(los, b'\xebH\x90PGPGUARD'), ['pgp', True])
        self.assertIsNone(self.rodzaj(los, mountpoints=['/mnt/x']))

    def test_zwykle_dane(self):
        for b in (bytes(2 * MB), b'', b'\xff' * 2 * MB, b'Zwykly tekst. ' * 200000, bytes(range(256)) * 8192, random.Random(2).randbytes(MB) + bytes(MB)):
            self.assertIsNone(self.rodzaj(b))

    def test_apfs(self):
        def naglowek(xid, klucze):
            b = bytearray(4096)
            struct.pack_into('<Q', b, 16, xid)
            b[32:36] = b'NXSB'
            struct.pack_into('<I', b, 36, 4096)
            struct.pack_into('<I', b, 104, 4)
            struct.pack_into('<Q', b, 112, 1)
            struct.pack_into('<QQ', b, 1296, klucze, 1 if klucze else 0)
            return bytes(b)
        pusty = bytes(4096)
        self.assertEqual(self.rodzaj(naglowek(5, 77), fstype='apfs'), ['filevault', True])
        self.assertIsNone(self.rodzaj(naglowek(5, 0), fstype='apfs'))
        self.assertEqual(self.rodzaj(naglowek(5, 0) + pusty + naglowek(9, 77), fstype='apfs'), ['filevault', True])  # wlaczone pozniej
        self.assertIsNone(self.rodzaj(naglowek(5, 77) + pusty + naglowek(9, 0), fstype='apfs'))  # wylaczone pozniej


class Ekran(test_dyski.Podstawa):
    def setUp(self):
        super().setUp()
        self.l[2] = windows()
        self.pytania, self.szyfry = [], {}
        szyfry.pamiec.update(klucz=None)
        m = mock.patch.object(szyfry, 'root', self.pomocnik)
        m.start()
        self.addCleanup(m.stop)

    def pomocnik(self, d):
        self.pytania.append(d)
        return {'ok': 'x', 'szyfry': self.szyfry, 'folder': '/mnt/bitlocker-x'}

    def dysk(self):
        return next(d for d in dyski.lista() if d['sciezka'] == '/dev/sdb')

    def test_etykieta(self):
        d = self.dysk()
        self.assertEqual([c['szyfr'] for c in d['czesci'] if not c['wolne']], [None, None, {'rodzaj': 'bitlocker', 'pewne': True, 'otwarty': False}, None])
        self.assertEqual(d['ochrona'], '')
        self.dysk()
        self.assertEqual(len(self.pytania), 1)  # wynik jest pamietany

    def test_bez_pomocnika_lista_dziala(self):
        with mock.patch.object(szyfry, 'root', side_effect=Blad('x')):
            self.assertEqual(self.dysk()['czesci'][2]['szyfr']['rodzaj'], 'bitlocker')

    def test_rozpoznane_przez_pomocnika(self):
        self.szyfry = {'/dev/sdb2': ['veracrypt', False], '/dev/inny': ['luks', True]}
        self.assertEqual(self.dysk()['czesci'][1]['szyfr'], {'rodzaj': 'veracrypt', 'pewne': False, 'otwarty': False})

    def test_odblokowany_zamyka_sie_przed_zmiana(self):
        otworz(self.l[2])
        d = self.dysk()
        c = d['czesci'][2]
        self.assertEqual((d['ochrona'], c['punkt'], c['szyfr']['otwarty']), ('otwarty', '/mnt/bitlocker-ANNA', True))
        kolejnosc = []

        def szyfr(p):
            kolejnosc.append((p['akcja'], p['op']['start']) if 'op' in p else p['akcja'])
            if p['akcja'] == 'zablokuj':
                if zajety:
                    raise Blad('Z tego dysku ktoś teraz korzysta.')
                self.l[2]['children'][2].pop('children', None)
            return {'ok': 'x'}

        def usun(p):
            kolejnosc.append(p['op']['typ'])
            self.l[2]['children'] = [c for c in self.l[2]['children'] if c['start'] * 512 != p['op']['start']]

        def zmien(kolejka):
            with mock.patch.object(szyfry, 'root', szyfr), mock.patch.object(dyski, 'root', usun):
                dyski.zastosuj({'kolejka': kolejka}, lambda: None)
                for _ in range(200):
                    if not dyski.trwa():
                        break
                    time.sleep(.01)
            return [k for k in kolejnosc if k != 'rozpoznaj']
        o = self.ten('sdb')[0]
        zajety = True
        self.assertEqual(zmien([{'typ': 'usun', 'dysk': o, 'start': MB, 'rozmiar': 200 * MB}]), [('zablokuj', c['start'])])  # nic nie usunieto
        self.assertIn('korzysta', dyski.praca['tekst'])
        zajety = False
        kolejnosc.clear()
        self.assertEqual(zmien([{'typ': 'usun', 'dysk': o, 'start': MB, 'rozmiar': 200 * MB}, {'typ': 'usun', 'dysk': o, 'start': c['start'], 'rozmiar': c['rozmiar']}]),
                         [('zablokuj', c['start']), 'usun', 'usun'])
        self.l[2] = windows()
        otworz(self.l[2])
        with self.assertRaisesRegex(test_dyski.root.Blad, 'chroniony'):  # drugi pomocnik tez pilnuje
            self.zmien('sdb', 4, typ='usun')

    def test_po_zablokowaniu_mozna_zaczac_od_zera(self):
        d = self.l[2]
        o, uruchom = self.ten('sdb')[0], test_dyski.root.uruchom

        def usuwa(*a, **k):
            if '--delete' in a:
                d['children'] = [c for c in d['children'] if str(c['partn']) != a[-1]]
            return uruchom(*a, **k)
        with mock.patch.object(test_dyski.root, 'uruchom', usuwa):
            for c in list(d['children']):
                test_dyski.root.op_usun(o, {'start': c['start'] * 512, 'rozmiar': c['size']})
            wolne, = self.dysk()['czesci']
            self.assertTrue(wolne['wolne'])
            test_dyski.root.op_utworz(o, {'start': wolne['start'], 'rozmiar': wolne['rozmiar'], 'fs': 'ext4', 'etykieta': 'NOWY'})
        self.assertEqual(self.polecenia[-2 if self.polecenia[-1][0] == 'udevadm' else -1][0], 'mkfs.ext4')

    def test_cudzy_crypt_nadal_chroniony(self):
        otworz(self.l[2])
        self.l[2]['children'][2]['children'][0]['name'] = 'luks-1'
        self.assertEqual(self.dysk()['ochrona'], 'biblioteka')

    def test_file_explorer_i_smb(self):
        with mock.patch.object(pliki.narzedzia, 'dyski', lambda: []):
            w = next(d for d in pliki.podlaczone() if d['model'] == 'Dysk sdb')
            self.assertEqual([(c['nazwa'], bool(c['szyfr']), c['sciezka']) for c in w['czesci']], [('ANNA C: 28.08.2025', True, ''), ('sdb4', False, '')])
        otworz(self.l[2])
        with mock.patch.object(smb.shutil, 'disk_usage', lambda p: types.SimpleNamespace(free=1, total=2, used=1)):
            self.assertNotIn('/mnt/bitlocker-ANNA', [m['cel'] for m in smb.miejsca()])

    def test_caly_dysk_bez_partycji(self):
        self.l[2] = ds('sdb', 64 * GB, [], fstype='BitLocker', pttype=None)
        d = self.dysk()
        self.assertEqual((d['szyfr']['rodzaj'], d['czesci']), ('bitlocker', []))
        with mock.patch.object(pliki.narzedzia, 'dyski', lambda: []):
            self.assertEqual(next(d for d in pliki.podlaczone() if d['model'] == 'Dysk sdb')['czesci'][0]['szyfr']['rodzaj'], 'bitlocker')

    def test_odblokuj_wysyla_poprawiony_klucz(self):
        c = self.l[2]['children'][2]
        w = dyski.odblokuj({'dysk': self.ten('sdb')[0], 'start': c['start'] * 512, 'rozmiar': c['size'], 'klucz': KLUCZ.replace('-', '')})
        self.assertEqual(w['sciezka'], '/mnt/bitlocker-x')
        self.assertEqual(self.pytania[-1]['op'], {'start': c['start'] * 512, 'rozmiar': c['size'], 'klucz': KLUCZ})


class Otwieranie(unittest.TestCase):
    """Kolejnosc polecen pomocnika; foldery i programy sa udawane."""
    def setUp(self):
        self.l, self.p, self.kod, self.fs, self.ro, self.zamontowane, self.foldery = pi(), [], 0, 'ntfs', '1', set(), set()
        self.l[2] = windows()
        self.psuj = ''
        for m in (mock.patch.object(root, 'program', self.program), mock.patch.object(root, 'sprzataj'), mock.patch.object(root.os.path, 'ismount', lambda p: p in self.zamontowane),
                  mock.patch.object(root.os.path, 'lexists', lambda p: p in self.foldery), mock.patch.object(root.os, 'mkdir', lambda p, t: self.foldery.add(p)),
                  mock.patch.object(root.os, 'rmdir', self.foldery.discard), mock.patch.object(root.os, 'listdir', lambda p: [])):
            m.start()
            self.addCleanup(m.stop)

    def program(self, *a, wejscie='', **k):
        if a[0] == 'lsblk':
            return types.SimpleNamespace(returncode=0, stdout=json.dumps({'blockdevices': self.l}), stderr='')
        self.p.append((a, wejscie))
        kod = self.kod if a[:2] == ('cryptsetup', 'open') else a[0] == self.psuj
        if a[0] == 'mount' and not kod:
            self.zamontowane.add(a[-1])
        if a[0] == 'umount' and not kod:
            self.zamontowane.discard(a[-1])
        return types.SimpleNamespace(returncode=int(kod), stdout={'blkid': self.fs + '\n', 'blockdev': self.ro + '\n'}.get(a[0], ''), stderr='opis')

    def adres(self, n=2, dysk=2):
        d = self.l[dysk]
        c = d['children'][n]
        return {'sciezka': d['path'], 'serial': d['serial'], 'rozmiar': d['size']}, {'start': c['start'] * 512, 'rozmiar': c['size'], 'klucz': KLUCZ}

    def test_dobry_klucz(self):
        w = root.odblokuj(*self.adres())
        self.assertEqual(w['folder'], '/mnt/bitlocker-ANNA-C-28-08-2025')
        (otwarcie, wejscie), mount = self.p[0], next(a for a, _ in self.p if a[0] == 'mount')
        self.assertIn('--readonly', otwarcie)
        self.assertEqual(wejscie, KLUCZ)
        self.assertTrue(mount[mount.index('-o') + 1].startswith('ro,'))
        self.assertNotIn(KLUCZ, ' '.join(x for a, _ in self.p for x in a))  # klucza nie widac na liscie procesow

    def test_zly_klucz(self):
        self.kod = 2
        with self.assertRaisesRegex(root.Blad, 'nie pasuje'):
            root.odblokuj(*self.adres())
        self.assertEqual((len(self.p), self.foldery), (1, set()))

    def test_po_bledzie_zamyka(self):
        for zmiana in ({'psuj': 'mount'}, {'fs': 'xfs'}, {'ro': '0'}):
            with self.subTest(**zmiana):
                self.p.clear()
                self.psuj, self.fs, self.ro = '', 'ntfs', '1'
                vars(self).update(zmiana)
                with self.assertRaises(root.Blad):
                    root.odblokuj(*self.adres())
                self.assertEqual(self.p[-1][0], ('cryptsetup', 'close', 'bakaj-sdb3'))
                self.assertEqual((self.foldery, self.zamontowane), (set(), set()))

    def test_odmowy(self):
        for adres, blad in ((self.adres(3), 'nie jest zaszyfrowana'), (self.adres(0, 1), 'systemowy')):
            with self.assertRaisesRegex(root.Blad, blad):
                root.odblokuj(*adres)
        o, op = self.adres()
        with self.assertRaisesRegex(root.Blad, 'nie ma'):
            root.odblokuj(dict(o, serial='INNY'), op)
        self.assertEqual(self.p, [])

    def test_zablokuj(self):
        with self.assertRaisesRegex(root.Blad, 'nie jest odblokowana'):
            root.zablokuj(*self.adres())
        otworz(self.l[2])
        self.zamontowane.add('/mnt/bitlocker-ANNA')
        self.foldery.add('/mnt/bitlocker-ANNA')
        root.zablokuj(*self.adres())
        self.assertEqual([a[0] for a, _ in self.p], ['umount', 'cryptsetup'])
        self.assertEqual(self.foldery, set())
        self.p.clear()
        self.psuj = 'umount'
        with self.assertRaisesRegex(root.Blad, 'korzysta'):
            root.zablokuj(*self.adres())
        self.assertEqual(len(self.p), 1)  # uzywanego dysku nie zamyka


if __name__ == '__main__':
    unittest.main()
