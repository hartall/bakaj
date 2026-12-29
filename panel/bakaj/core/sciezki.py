"""Miejsca na dysku. Testy i proba nowej wersji podmieniaja DANE i TAJNE zmiennymi srodowiska."""
import os

PANEL = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # folder z panel.py, widoczny tez w kontenerze qBittorrenta
DANE = os.environ.get('PANEL_DANE') or os.path.expanduser('~/.local/share/media-panel')
TAJNE = os.environ.get('PANEL_TAJNE') or os.path.expanduser('~/.config/media-panel')  # klucze i hasla, poza folderem kontenera
DYSK = '/mnt/media'
TAGI = os.path.join(PANEL, 'tagi.json')
BIBLIOTEKA = os.path.join(PANEL, 'biblioteka.json')
PLAKATY = os.path.expanduser('~/.cache/media-panel/plakaty')
LISTY = os.path.expanduser('~/.cache/media-panel/listy')  # listy filmow z TMDB, mozna je skasowac w kazdej chwili
JELLYFIN = os.path.join(os.path.dirname(PANEL), 'jellyfin', 'config')
JELLYFIN_BAZA = os.path.join(JELLYFIN, 'data', 'jellyfin.db')
