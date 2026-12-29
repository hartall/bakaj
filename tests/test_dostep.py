"""Kto widzi folder z filmami: uklad kont i bibliotek z prawdziwego Raspberry Pi."""
import os, sys, unittest
from unittest import mock

KORZEN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(KORZEN, 'panel'), os.path.join(KORZEN, 'tools')]
import atrapy
atrapy.wstaw()
from bakaj.core.bledy import Blad
from bakaj.services import dostep

BIBLIOTEKI = [{'Name': 'Filmy', 'ItemId': 'a-1', 'Locations': ['/media/Jellyfin/Filmy']}, {'Name': 'Filmy Tata', 'ItemId': 'b2', 'Locations': ['/media/Jellyfin/Filmy_Dorosli', '/inne']}]
KONTA = [{'Name': 'Dziecko', 'Policy': {'EnabledFolders': ['a1', 'b2'], 'BlockedMediaFolders': ['b2']}}, {'Name': 'Rodzic', 'Policy': {'IsAdministrator': True, 'EnableAllFolders': True}},
         {'Name': 'Stare', 'Policy': {'IsDisabled': True, 'EnableAllFolders': True}}]


class Dostep(unittest.TestCase):
    def czytaj(self, api):
        with mock.patch.object(dostep.jellyfin, 'api', api):
            return dostep.stan()

    def test_kto_widzi(self):
        w = self.czytaj(lambda m, s, **k: BIBLIOTEKI if 'Folders' in s else KONTA)
        self.assertEqual([k['login'] for k in w['konta']], ['Rodzic', 'Dziecko'])
        self.assertEqual({b['folder']: sorted(k['login'] for k in b['konta']) for b in w['biblioteki']}, {'Jellyfin/Filmy': ['Dziecko', 'Rodzic'], 'Jellyfin/Filmy_Dorosli': ['Rodzic']})

    def test_bez_jellyfina_strona_dziala(self):
        w = self.czytaj(mock.Mock(side_effect=Blad('Jellyfin nie odpowiada.')))
        self.assertEqual(w, {'konta': [], 'biblioteki': [], 'blad': 'Jellyfin nie odpowiada.'})
