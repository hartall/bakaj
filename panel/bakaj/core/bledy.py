"""Bledy z komunikatem dla uzytkownika."""


class Blad(Exception):
    """Tresc trafia na ekran, wiec ma byc zrozumiala i bez kluczy ani hasel."""


class Niepewne(Exception):
    """Filmu nie da sie pewnie rozpoznac albo TMDB nie odpowiada."""
