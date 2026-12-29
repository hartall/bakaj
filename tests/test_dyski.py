"""Disk Manager na udawanych dyskach: zaden prawdziwy dysk nie jest dotykany, a polecenia sa tylko zapisywane."""
import copy, importlib.machinery, importlib.util, json, os, sys, tempfile, time, unittest
from unittest import mock

KORZEN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(KORZEN, 'panel'), os.path.join(KORZEN, 'tools')]
import atrapy
atrapy.wstaw()
with mock.patch('threading.Thread.start'):  # narzedzia.py przy wczytaniu zaczyna mierzyc procesor
    import dyski
from bakaj.core.bledy import Blad

_l = importlib.machinery.SourceFileLoader('dyski_root', os.path.join(KORZEN, 'panel', 'woluminy-root.py'))
sys.dont_write_bytecode = True
root = importlib.util.module_from_spec(importlib.util.spec_from_loader('dyski_root', _l))
_l.exec_module(root)
PRAWDZIWY_KOD = root.kod

MB, GB = 1 << 20, 10 ** 9
FSTAB = '''proc /proc proc defaults 0 0
PARTUUID=352ab26c-01 /boot/firmware vfat defaults 0 2
PARTUUID=352ab26c-02 / ext4 defaults,noatime 0 1
UUID=a0d15ac9 /mnt/media ext4 defaults,nofail 0 2
'''


def cz(n, start, rozmiar, nr, **x):
    return dict({'name': n, 'path': '/dev/' + n, 'type': 'part', 'size': rozmiar, 'start': start // 512, 'partn': nr, 'mountpoints': [None], 'fstype': None, 'label': None,
                 'uuid': None, 'partuuid': None, 'partlabel': None, 'parttype': '0x83', 'parttypename': 'Linux'}, **x)


def ds(n, rozmiar, czesci, **x):
    return dict({'name': n, 'path': '/dev/' + n, 'type': 'disk', 'size': rozmiar, 'serial': 'S-' + n, 'tran': 'usb', 'ro': False, 'rota': True, 'pttype': 'dos', 'model': 'Dysk ' + n,
                 'mountpoints': [None], 'fstype': None, 'label': None, 'uuid': None, 'partuuid': None, 'partlabel': None, 'log-sec': 512, 'children': czesci}, **x)


def pi():
    """Uklad z prawdziwego Raspberry Pi i dodatkowy pusty dysk sdb."""
    return [ds('sda', 1000 * GB, [cz('sda1', MB, 1000 * GB - MB, 1, fstype='ext4', label='1.44.1', uuid='a0d15ac9')]),  # chwilowo niezamontowany: ma byc chroniony mimo to
            ds('mmcblk0', 97 * GB, [cz('mmcblk0p1', 8 * MB, 512 * MB, 1, fstype='vfat', partuuid='352ab26c-01', mountpoints=['/boot/firmware']),
                                    cz('mmcblk0p2', 520 * MB, 96 * GB, 2, fstype='ext4', partuuid='352ab26c-02', mountpoints=['/'])], tran='mmc', rota=False),
            ds('sdb', 64000 * MB, [cz('sdb1', MB, 20000 * MB, 1, fstype='exfat', label='PENDRIVE', mountpoints=['/media/hartall/PENDRIVE']),
                                   cz('sdb2', 40001 * MB, 10000 * MB, 2, fstype='ext4', label='B')], pttype='gpt'),
            ds('zram0', 2 * GB, [], mountpoints=['[SWAP]'])]


class Podstawa(unittest.TestCase):
    def setUp(self):
        self.l, self.polecenia = pi(), []
        t = self.t = tempfile.mkdtemp()
        fstab = os.path.join(t, 'fstab')
        with open(fstab, 'w') as f:
            f.write(FSTAB)
        for m in (mock.patch.object(root, 'FSTAB', fstab), mock.patch.object(dyski, 'FSTAB', fstab), mock.patch.object(dyski, 'DZIENNIK', os.path.join(t, 'dziennik.json')), mock.patch.object(root, 'uruchom', self.uruchom),
                  mock.patch.object(dyski, 'polecenie', lambda a: json.dumps({'blockdevices': self.l})), mock.patch.object(root.os.path, 'exists', lambda p: True)):
            m.start()
            self.addCleanup(m.stop)

    def uruchom(self, *a, wejscie=None, **k):
        if a[0] == 'lsblk':
            return json.dumps({'blockdevices': self.l})
        self.polecenia.append((*a, wejscie) if wejscie else a)
        if a[0] == 'sfdisk' and '--append' in a:  # nowa partycja pojawia sie w systemie
            s = dict(x.strip().split('=') for x in wejscie.split(','))
            d = next(d for d in self.l if d['path'] == a[-1])
            d['children'].append(cz(d['name'] + '9', int(s['start']) * 512, int(s['size']) * 512, 9))
        elif a[0] == 'sfdisk' and wejscie:
            d = next(d for d in self.l if d['path'] == a[-1])
            d['children'] = [cz(d['name'] + '1', MB, d['size'] - 2 * MB, 1)]
        return ''

    def ten(self, n):
        d = next(d for d in self.l if d['name'] == n)
        return {'sciezka': d['path'], 'serial': d['serial'], 'rozmiar': d['size']}, d

    def zmien(self, n, nr=0, **op):
        o, d = self.ten(n)
        if nr:
            c = d['children'][nr - 1]
            op = {'start': c['start'] * 512, 'rozmiar': c['size'], **op}
        return root.OPERACJE[op['typ']](o, op)

    def programy(self):
        return [p[0] for p in self.polecenia if p[0] != 'udevadm']


class Ochrona(Podstawa):
    def test_systemu_i_biblioteki_nie_da_sie_ruszyc(self):
        for n in ('sda', 'mmcblk0'):
            for op in ({'typ': 'dysk', 'tabela': 'gpt', 'fs': 'ext4', 'etykieta': ''}, {'nr': 1, 'typ': 'formatuj', 'fs': 'ext4', 'etykieta': ''}, {'nr': 1, 'typ': 'usun'},
                       {'typ': 'utworz', 'fs': 'ext4', 'etykieta': '', 'start': 500 * MB, 'rozmiar': 100 * MB}):
                with self.subTest(dysk=n, op=op['typ']), self.assertRaisesRegex(root.Blad, 'chroniony'):
                    self.zmien(n, **op)
        self.assertEqual(self.polecenia, [])

    def test_bez_fstab_nic_nie_robi(self):
        with mock.patch.object(root, 'FSTAB', os.path.join(self.t, 'brak')), self.assertRaises(OSError):
            self.zmien('sdb', typ='dysk', tabela='gpt', fs='ext4', etykieta='')
        self.assertEqual(self.polecenia, [])

    def test_podmieniony_dysk(self):
        o, d = self.ten('sdb')
        d['serial'] = 'INNY'
        with self.assertRaisesRegex(root.Blad, 'zamieniony'):
            root.op_dysk(o, {'tabela': 'gpt', 'fs': 'ext4', 'etykieta': ''})
        self.assertEqual(self.polecenia, [])

    def test_lvm_i_szyfrowanie_sa_chronione(self):
        self.l[2]['children'][1]['children'] = [cz('dm-0', 0, GB, None, type='crypt')]
        with self.assertRaisesRegex(root.Blad, 'chroniony'):
            self.zmien('sdb', 1, typ='usun')

    def test_panel_odmawia_przed_haslem(self):
        for n in ('sda', 'mmcblk0'):
            with self.assertRaisesRegex(Blad, 'chroniony'):
                dyski.zastosuj({'kolejka': [{'typ': 'dysk', 'dysk': self.ten(n)[0]}]}, lambda: self.fail('haslo'))

    def test_ekran_i_pomocnik_oceniaja_tak_samo(self):
        self.assertEqual({d['sciezka']: d['ochrona'] for d in dyski.lista()}, {'/dev/sda': 'biblioteka', '/dev/mmcblk0': 'system', '/dev/sdb': ''})
        for d in self.l[:3]:
            self.assertEqual(root.ochrona(d), dyski.ochrona(d, dyski.z_fstab()))

    def test_nazwa_na_chronionych(self):
        self.zmien('sda', 1, typ='etykieta', etykieta='FILMY')
        self.assertEqual(self.polecenia[0], ('e2label', '/dev/sda1', 'FILMY'))
        with self.assertRaises(root.Blad):
            self.zmien('mmcblk0', 2, typ='etykieta', etykieta='X')


class Montowanie(Podstawa):
    """Prawdziwy zapis fstab i folderow, ale w folderze tymczasowym; mount i umount sa udawane."""
    def setUp(self):
        super().setUp()
        self.fstab, self.zamontowane, self.psuj = root.FSTAB, set(), ''
        self.l[2]['children'][1]['uuid'] = 'b1b2-c3'
        self.l[2]['children'][0]['uuid'] = 'AAAA-BBBB'
        udawane = root.uruchom

        def uruchom(*a, **k):
            if a[0] == self.psuj:
                raise root.Blad('Próba.')
            if a[0] == 'mount':
                self.zamontowane.add(a[1])
            if a[0] == 'umount':
                self.zamontowane.discard(a[-1])
            return udawane(*a, **k)

        def kod(*a, **k):  # napisy z misc-utils/findmnt-verify.c
            if self.psuj == 'findmnt':
                return 1, 'findmnt: cos innego'
            if self.psuj == 'wpis' and 'x-bakaj' in self.tresc():
                return 1, '/mnt/kopie\n   [E] unreachable\n\n0 parse errors, 1 error, 2 warnings\n'
            return 0, self.podsumowanie
        self.podsumowanie = 'Success, no errors or warnings detected\n'
        self.wlasciciel = mock.Mock()
        for m in (mock.patch.object(root, 'uruchom', uruchom), mock.patch.object(root, 'kod', kod), mock.patch.object(root, 'GDZIE', self.t), mock.patch.object(root.os.path, 'join', lambda *a: '/'.join(a)),
                  mock.patch.object(root.os.path, 'ismount', lambda p: p in self.zamontowane), mock.patch.object(root.os, 'chown', self.wlasciciel, create=True)):
            m.start()
            self.addCleanup(m.stop)

    def tresc(self):
        with open(self.fstab, encoding='utf-8') as f:
            return f.read()

    def test_podlaczenie_i_odlaczenie(self):
        self.zmien('sdb', 2, typ='podlacz', nazwa='kopie')
        folder = self.t + '/kopie'
        self.assertIn('UUID=b1b2-c3 %s ext4 defaults,noatime,nosuid,nodev,nofail,x-systemd.device-timeout=10s,x-bakaj 0 2\n' % folder, self.tresc())
        self.assertTrue(self.tresc().startswith(FSTAB))
        self.assertEqual(self.zamontowane, {folder})
        d = self.l[2]
        self.assertEqual((root.ochrona(d), dyski.ochrona(d, dyski.z_fstab())), ('stale', 'stale'))
        self.assertEqual([(c['staly'], c['nasz']) for c in dyski.lista()[1]['czesci'] if not c['wolne']], [(False, False), (True, True)])
        for op in ({'typ': 'dysk', 'tabela': 'gpt', 'fs': 'ext4', 'etykieta': ''}, {'nr': 1, 'typ': 'formatuj', 'fs': 'ext4', 'etykieta': ''}):
            with self.assertRaisesRegex(root.Blad, 'najpierw|Najpierw'):
                self.zmien('sdb', **op)
        with self.assertRaisesRegex(Blad, 'na stałe'):
            dyski.zastosuj({'kolejka': [{'typ': 'usun', 'dysk': self.ten('sdb')[0]}]}, lambda: self.fail('haslo'))
        with self.assertRaisesRegex(root.Blad, 'już podłączona'):
            self.zmien('sdb', 2, typ='podlacz', nazwa='inna')
        with self.assertRaisesRegex(root.Blad, 'zajęty'):
            self.zmien('sdb', 1, typ='podlacz', nazwa='kopie')
        self.l[2]['children'][1]['mountpoints'] = [folder]
        self.zmien('sdb', 2, typ='odlacz')
        self.assertEqual((self.tresc(), self.zamontowane, os.path.isdir(folder)), (FSTAB, set(), False))
        self.assertEqual(root.ochrona(d), '')

    def test_podsumowanie_findmnt(self):
        for t, ile in (('Success, no errors or warnings detected\n', 0), ('\n0 parse errors, 0 errors, 1 warning\n', 0), ('\n1 parse error, 2 errors, 0 warnings\n', 3)):
            self.podsumowanie = t
            with self.subTest(t=t):
                self.assertEqual(root.bledy_fstab(), ile)

    def test_stderr_jest_czytany(self):
        with mock.patch.object(root, 'SRODOWISKO', dict(os.environ)):
            _, t = PRAWDZIWY_KOD(sys.executable, '-c', 'import sys; print("wyjscie"); sys.stderr.write("podsumowanie")')
        self.assertIn('wyjscie', t)
        self.assertIn('podsumowanie', t)

    def test_windowsowy_dysk_nalezy_do_wlasciciela(self):
        self.zmien('sdb', 1, typ='podlacz', nazwa='pendrive')
        self.assertIn(' exfat defaults,uid=1000,gid=1000,umask=022,', self.tresc())
        self.assertIn(('umount', '--', '/media/hartall/PENDRIVE'), self.polecenia)
        self.wlasciciel.assert_not_called()

    def test_blad_przywraca_fstab(self):
        for self.psuj in ('mount', 'wpis', 'findmnt'):
            with self.subTest(psuj=self.psuj), self.assertRaisesRegex(root.Blad, 'przywrócono'):
                self.zmien('sdb', 2, typ='podlacz', nazwa='kopie')
            self.assertEqual((self.tresc(), self.zamontowane, os.path.isdir(self.t + '/kopie')), (FSTAB, set(), False))

    def test_uzywanej_partycji_nie_odlacza(self):
        self.zmien('sdb', 2, typ='podlacz', nazwa='kopie')
        self.l[2]['children'][1]['mountpoints'], po, self.psuj = [self.t + '/kopie'], self.tresc(), 'umount'
        with self.assertRaisesRegex(root.Blad, 'używana'):
            self.zmien('sdb', 2, typ='odlacz')
        self.assertEqual(self.tresc(), po)

    def test_odmowy(self):
        os.mkdir(self.t + '/zajety')
        open(self.t + '/zajety/plik', 'w').close()
        for nazwa in ('', '../etc', 'a b', 'a/b', '.x', '-x', 'ż', 'x\n', 'a' * 32, None, 'zajety'):
            with self.subTest(nazwa=nazwa), self.assertRaises(root.Blad):
                self.zmien('sdb', 2, typ='podlacz', nazwa=nazwa)
        for n, nr in (('mmcblk0', 1), ('sda', 1)):
            with self.assertRaises(root.Blad):
                self.zmien(n, nr, typ='podlacz', nazwa='x')
            with self.assertRaisesRegex(root.Blad, 'z panelu'):
                self.zmien(n, nr, typ='odlacz')
        self.l[2]['children'][0]['uuid'] = 'b1b2-c3'
        with self.assertRaisesRegex(root.Blad, 'identyfikator'):
            self.zmien('sdb', 2, typ='podlacz', nazwa='kopie')
        self.assertEqual((self.tresc(), self.zamontowane), (FSTAB, set()))


class Zmiany(Podstawa):
    def test_formatowanie_partycji(self):
        self.zmien('sdb', 1, typ='formatuj', fs='ext4', etykieta='FILMY 2')
        self.assertEqual(self.programy(), ['umount', 'sfdisk', 'wipefs', 'mkfs.ext4'])
        self.assertEqual({p[-1] for p in self.polecenia if p[0] in ('wipefs', 'mkfs.ext4')}, {'/dev/sdb1'})
        self.assertIn(('sfdisk', '-q', '--part-type', '/dev/sdb', '1', root.LINUKS), self.polecenia)

    def test_tworzenie_w_wolnym_miejscu(self):
        self.zmien('sdb', typ='utworz', fs='vfat', etykieta='maly', start=20001 * MB, rozmiar=20000 * MB)
        s = next(p for p in self.polecenia if p[0] == 'sfdisk')
        self.assertEqual(s[-1], 'start=%d, size=%d, type=%s\n' % (20001 * 2048, 20000 * 2048, root.WINDOWS))
        self.assertEqual([p for p in self.polecenia if p[0] == 'mkfs.vfat'], [('mkfs.vfat', '-F', '32', '-n', 'MALY', '/dev/sdb9')])

    def test_zle_miejsce(self):
        for start, ile in ((20000 * MB, 1000 * MB), (0, 100 * MB), (50001 * MB, 14000 * MB), (30000 * MB, 20000 * MB), (20001 * MB + 1, 100 * MB), (20001 * MB, -5), (20001 * MB, 'x')):
            with self.subTest(start=start, ile=ile), self.assertRaises(root.Blad):
                self.zmien('sdb', typ='utworz', fs='ext4', etykieta='', start=start, rozmiar=ile)
        self.assertEqual(self.polecenia, [])

    def test_caly_dysk(self):
        self.zmien('sdb', typ='dysk', tabela='gpt', fs='ntfs', etykieta='Dane')
        self.assertEqual(self.programy(), ['umount', 'wipefs', 'wipefs', 'wipefs', 'sfdisk', 'wipefs', 'mkfs.ntfs'])
        self.assertTrue(all('/dev/sda' not in x and 'mmcblk' not in x for p in self.polecenia for x in p))

    def test_usuwanie(self):
        self.zmien('sdb', 2, typ='usun')
        self.assertEqual(self.polecenia[-1], ('sfdisk', '-q', '--delete', '/dev/sdb', '2'))

    def test_zle_nazwy(self):
        for e in ('-F', 'zażółć', 'a/b', 'a' * 17, '$(x)', None, ' x'):
            with self.subTest(e=e), self.assertRaises(root.Blad):
                self.zmien('sdb', 2, typ='formatuj', fs='ext4', etykieta=e)
        self.assertEqual(self.polecenia, [])


class Rozmiar(Podstawa):
    """Zmiana rozmiaru i sprawdzanie: programy sa udawane, a sfdisk zmienia tylko atrape."""
    def setUp(self):
        super().setUp()
        self.kody, udawane = {}, root.uruchom

        def kod(*a, **k):
            self.polecenia.append(a)
            return self.kody.get(a[0], (0, {'resize2fs': 'Estimated minimum size of the filesystem: 256000\n', 'ntfsresize': 'You might resize at 1048576000 bytes or 1049 MB'}.get(a[0], '')))

        def uruchom(*a, wejscie=None, **k):
            if a[0] == 'tune2fs':
                return 'Block size:               4096\n'
            if '-N' in a:
                self.polecenia.append((*a, wejscie))
                c = next(c for d in self.l if d['path'] == a[-1] for c in d['children'] if str(c['partn']) == a[a.index('-N') + 1])
                c['size'] = int(wejscie.strip().split('=')[1]) * 512
                return ''
            return udawane(*a, wejscie=wejscie, **k)
        for m in (mock.patch.object(root, 'kod', kod), mock.patch.object(root, 'uruchom', uruchom)):
            m.start()
            self.addCleanup(m.stop)

    def kolejnosc(self):
        return [p[0] + ('!' if '--no-action' in p else '') for p in self.polecenia if p[0] in ('e2fsck', 'resize2fs', 'sfdisk', 'ntfsresize') and '-P' not in p and '--info' not in p]

    def test_zakres(self):
        o, d = self.ten('sdb')
        w = root.policz_zakres(o, {'start': 40001 * MB, 'rozmiar': 10000 * MB})
        self.assertEqual((w['min'], w['max']), (1064 * MB, 63999 * MB - 40001 * MB))
        with self.assertRaisesRegex(root.Blad, 'ext4 i NTFS'):
            root.policz_zakres(o, {'start': MB, 'rozmiar': 20000 * MB})
        with self.assertRaisesRegex(root.Blad, 'chroniony'):
            root.policz_zakres(self.ten('sda')[0], {'start': MB, 'rozmiar': 1000 * GB - MB})

    def test_ext4_najpierw_system_plikow(self):
        self.zmien('sdb', 2, typ='rozmiar', nowy=5000 * MB)
        self.assertEqual(self.kolejnosc(), ['e2fsck', 'resize2fs', 'sfdisk', 'resize2fs'])
        self.assertIn(('resize2fs', '/dev/sdb2', '%dK' % (4999 * 1024)), self.polecenia)
        self.assertIn(('sfdisk', '-q', '-N', '2', '/dev/sdb', 'size=%d\n' % (5000 * 2048)), self.polecenia)

    def test_rozszerzanie_najpierw_partycja(self):
        self.zmien('sdb', 2, typ='rozmiar', nowy=12000 * MB)
        self.assertEqual(self.kolejnosc(), ['e2fsck', 'sfdisk', 'resize2fs'])

    def test_ntfs(self):
        self.l[2]['children'][1]['fstype'] = 'ntfs'
        self.zmien('sdb', 2, typ='rozmiar', nowy=5000 * MB)
        self.assertEqual(self.kolejnosc(), ['ntfsresize!', 'ntfsresize', 'sfdisk'])
        self.polecenia.clear()
        self.zmien('sdb', 2, typ='rozmiar', nowy=6000 * MB)
        self.assertEqual(self.kolejnosc(), ['sfdisk', 'ntfsresize'])

    def test_bledy_zatrzymuja_przed_zmiana(self):
        self.kody['e2fsck'] = (4, '')
        with self.assertRaisesRegex(root.Blad, 'ma błędy'):
            self.zmien('sdb', 2, typ='rozmiar', nowy=5000 * MB)
        self.kody = {'ntfsresize': (1, 'dirty')}
        self.l[2]['children'][1]['fstype'] = 'ntfs'
        with self.assertRaisesRegex(root.Blad, 'Windows'):
            self.zmien('sdb', 2, typ='rozmiar', nowy=5000 * MB)
        self.assertNotIn('sfdisk', self.programy())

    def test_zly_rozmiar(self):
        for nowy in (MB, 10000 * MB, 63999 * MB, 5000 * MB + 1, -1, 'x', None):
            with self.subTest(nowy=nowy), self.assertRaises(root.Blad):
                self.zmien('sdb', 2, typ='rozmiar', nowy=nowy)
        self.assertNotIn('sfdisk', self.programy())

    def test_sprawdzanie(self):
        o, d = self.ten('sdb')
        op = {'start': 40001 * MB, 'rozmiar': 10000 * MB}
        self.assertEqual(root.sprawdz(o, op)['wynik'], 'czysty')
        self.assertIn(('e2fsck', '-f', '-n', '/dev/sdb2'), self.polecenia)
        self.kody['e2fsck'] = (4, 'Inode 5\n')
        w = root.sprawdz(o, op)
        self.assertEqual((w['wynik'], w['szczegoly']), ('bledy', ['Inode 5']))
        self.kody['e2fsck'] = (1, '')
        self.assertEqual(root.sprawdz(o, dict(op, napraw=True))['wynik'], 'naprawione')
        for n, nr in (('sda', 1), ('mmcblk0', 2)):
            x, y = self.ten(n)
            c = y['children'][nr - 1]
            with self.subTest(dysk=n), self.assertRaises(root.Blad):
                root.sprawdz(x, {'start': c['start'] * 512, 'rozmiar': c['size'], 'napraw': True})

    def test_wylaczanie(self):
        for n in ('sda', 'mmcblk0'):
            with self.assertRaisesRegex(root.Blad, 'chroniony'):
                root.wyjmij(self.ten(n)[0])
        zapis = mock.mock_open()
        with mock.patch.object(root, 'open', zapis, create=True), mock.patch.object(root, 'do_zmiany', lambda o: self.ten('sdb')[1]), mock.patch.object(root.os, 'sync', create=True):
            root.wyjmij(self.ten('sdb')[0])
        zapis.assert_called_once_with('/sys/block/sdb/device/delete', 'w')


class Tabela(Podstawa):
    def test_tylko_pusty_dysk(self):
        with self.assertRaisesRegex(root.Blad, 'są partycje'):
            self.zmien('sdb', typ='tabela', tabela='dos')
        self.assertEqual(self.polecenia, [])
        self.l[2]['children'] = []
        self.zmien('sdb', typ='tabela', tabela='dos')
        self.assertEqual(self.polecenia[-2], ('sfdisk', '-q', '--wipe', 'always', '/dev/sdb', 'label: dos\n'))
        self.l[2].update(size=3000 * GB, children=[])
        with self.assertRaisesRegex(root.Blad, '2 TB'):
            self.zmien('sdb', typ='tabela', tabela='dos')

    def test_jednostka_i_pelne(self):
        self.zmien('sdb', 1, typ='formatuj', fs='ntfs', etykieta='X', jednostka=65536, pelne=True)
        self.assertEqual([p for p in self.polecenia if p[0] == 'mkfs.ntfs'][0], ('mkfs.ntfs', '-F', '-L', 'X', '-c', '65536', '/dev/sdb1'))
        self.polecenia.clear()
        for j in (3, '4096; rm', 65536):
            with self.assertRaises(root.Blad):
                self.zmien('sdb', 1, typ='formatuj', fs='ext4', etykieta='X', jednostka=j)
        self.assertEqual(self.polecenia, [])


class Panel(Podstawa):
    def test_chronione_partycje_i_dziennik(self):
        c = self.l[2]['children'][0]
        c['parttype'] = 'c12a7328-f81f-11d2-ba4b-00a0c93ec93b'
        o = self.ten('sdb')[0]
        op = {'typ': 'usun', 'dysk': o, 'start': MB, 'rozmiar': 20000 * MB}
        with self.assertRaisesRegex(Blad, 'chroniona'):
            dyski.zastosuj({'kolejka': [op]}, lambda: self.fail('haslo'))

        def czekaj():
            for _ in range(200):
                if not dyski.trwa():
                    break
                time.sleep(.02)

        def pomocnik(d):
            self.l[2]['children'] = [x for x in self.l[2]['children'] if x is not c]
        with mock.patch.object(dyski, 'root', pomocnik):
            dyski.zastosuj({'kolejka': [dict(op, zgoda=True)]}, lambda: None)
            czekaj()
        w = dyski.dziennik()[0]
        self.assertEqual((w['typ'], w['blad'], w['nazwa'], w['numer']), ('usun', '', 'PENDRIVE', 1))
        self.assertNotIn('S-sdb', json.dumps(dyski.dziennik()))  # bez numerow seryjnych
        # pomocnik mowi "gotowe", ale dysk sie nie zmienil: to ma byc blad, a nie sukces
        with mock.patch.object(dyski, 'root', lambda d: {'ok': 'x'}), mock.patch.object(dyski, 'potwierdz', lambda x, op, f=dyski.potwierdz: f(x, op, 1)):
            dyski.zastosuj({'kolejka': [{'typ': 'usun', 'dysk': o, 'start': 40001 * MB, 'rozmiar': 10000 * MB}]}, lambda: None)
            czekaj()
        self.assertTrue(dyski.praca['zle'])
        self.assertIn('nie potwierdził', dyski.dziennik()[0]['blad'])

    def test_lista_dla_file_explorera(self):
        import pliki
        l = pi() + [ds('sdc', 64 * GB, [cz('sdc1', MB, 200 * MB, 1, fstype='vfat', parttypename='EFI System'), cz('sdc2', 300 * MB, 60 * GB, 2, fstype='exfat', label='WAKACJE')]),
                    ds('sdd', 8 * GB, [], pttype=None, fstype='vfat', mountpoints=['/media/x'])]
        with mock.patch.object(dyski, 'polecenie', return_value=json.dumps({'blockdevices': l})), mock.patch.object(pliki.narzedzia, 'polecenie', return_value=json.dumps({'blockdevices': l})):
            w = {d['dysk']['sciezka']: [(c['opis'] or c['nazwa'], c['sciezka']) for c in d['czesci']] for d in pliki.podlaczone()}
        self.assertEqual(w['/dev/sdc'], [('WAKACJE', '')])  # niepodlaczony tez jest na liscie, partycja EFI nie
        self.assertEqual(w['/dev/sdd'], [('sdd', '/media/x')])
        self.assertEqual(w['/dev/mmcblk0'], [('Rozruch', '/boot/firmware'), ('System', '/')])
        self.assertEqual(w['/dev/sda'], [('1.44.1', '')])

    def test_mapa(self):
        d = next(d for d in dyski.lista() if d['sciezka'] == '/dev/sdb')
        self.assertEqual([(c['wolne'], c['start'] // MB, c['rozmiar'] // MB) for c in d['czesci']], [(False, 1, 20000), (True, 20001, 20000), (False, 40001, 10000), (True, 50001, 13998)])
        c = d['czesci'][3]  # wolne miejsce z ekranu musi pasowac pomocnikowi
        self.zmien('sdb', typ='utworz', fs='ext4', etykieta='', start=c['start'], rozmiar=c['rozmiar'])

    def test_kolejka_i_blad_w_srodku(self):
        wyslane = []

        def pomocnik(d, postep=None):
            wyslane.append(d['op']['typ'])
            if len(wyslane) == 2:
                raise Blad('Próba.')
            return {'ok': 'Gotowe.'}
        o = self.ten('sdb')[0]
        with mock.patch.object(dyski, 'root', pomocnik):
            dyski.zastosuj({'kolejka': [{'typ': 'usun', 'dysk': o, 'start': 1, 'rozmiar': 2}] * 3}, lambda: None)
            for _ in range(100):
                if not dyski.trwa():
                    break
                time.sleep(.02)
        self.assertEqual(len(wyslane), 2)
        self.assertTrue(dyski.praca['zle'])
        self.assertIn('Zmiana 2 z 3', dyski.praca['tekst'])

    def test_same_zera_to_brak_danych(self):
        zera = {'smart_status': {'passed': True}, 'nvme_smart_health_information_log': dict.fromkeys(('critical_warning', 'temperature', 'available_spare', 'percentage_used', 'power_cycles', 'power_on_hours', 'data_units_read'), 0)}
        prawdziwe = copy.deepcopy(zera)
        prawdziwe['nvme_smart_health_information_log'].update(power_cycles=12, available_spare=100)
        for s, stan in ((zera, ''), (prawdziwe, 'dobry')):
            dyski.pamiec.clear()
            with mock.patch.object(dyski, 'root', lambda d, s=s: {'smart': s}):
                self.assertEqual(dyski.smart({'dysk': self.ten('sda')[0]})['stan'], stan)

    def test_ocena_smart(self):
        a = lambda i, v, **x: dict({'id': i, 'name': 'X_Y', 'value': 100, 'thresh': 10, 'when_failed': '', 'raw': {'value': v, 'string': str(v)}}, **x)
        s = {'smart_status': {'passed': True}, 'temperature': {'current': 41}, 'power_on_time': {'hours': 100}, 'ata_smart_attributes': {'table': [a(1, 123456), a(5, 0), a(197, 0)]}}
        self.assertEqual(dyski.ocen(copy.deepcopy(s))['stan'], 'dobry')  # duzy licznik nr 1 u Seagate jest normalny
        s['ata_smart_attributes']['table'][2] = a(197, 8)
        self.assertEqual(dyski.ocen(s)['stan'], 'uwaga')
        self.assertEqual(dyski.ocen(dict(s, smart_status={'passed': False}))['stan'], 'zly')
        n = dyski.ocen({'nvme_smart_health_information_log': {'percentage_used': 3, 'data_units_written': 2, 'media_errors': 0}})
        self.assertEqual((n['stan'], n['zycie'], n['zapisane']), ('dobry', 97, 1024000))


if __name__ == '__main__':
    unittest.main()
