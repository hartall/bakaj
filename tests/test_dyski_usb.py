"""Ktory dysk jest na USB: partycja dziedziczy to po dysku."""
import json, os, sys, unittest
from unittest import mock

KORZEN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(KORZEN, 'panel'), os.path.join(KORZEN, 'tools')]
import atrapy
atrapy.wstaw()
with mock.patch('threading.Thread.start'):
    import narzedzia


class DyskiUsb(unittest.TestCase):
    def test_usb(self):
        def dysk(n, tran, **k):
            return {'name': n, 'size': 10, 'fstype': None, 'model': 'M', 'tran': tran, 'mountpoints': [None], **k}
        l = {'blockdevices': [dysk('sda', 'usb', children=[{'name': 'sda1', 'size': 9, 'fstype': 'ext4', 'model': None, 'tran': None, 'mountpoints': [None]}]),
                              dysk('nvme0n1', 'nvme', children=[{'name': 'nvme0n1p1', 'size': 9, 'fstype': 'ext4', 'model': None, 'tran': 'nvme', 'mountpoints': [None]}]),
                              dysk('mmcblk0', None, children=[{'name': 'mmcblk0p2', 'size': 9, 'fstype': 'ext4', 'model': None, 'tran': None, 'mountpoints': [None]}])]}
        with mock.patch.object(narzedzia, 'polecenie', lambda a: json.dumps(l)):
            self.assertEqual({d['nazwa']: d['usb'] for d in narzedzia.dyski()}, {'sda1': True, 'nvme0n1p1': False, 'mmcblk0p2': False})


if __name__ == '__main__':
    unittest.main()
