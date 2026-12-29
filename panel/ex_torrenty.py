"""Klient Ex-Torrenty dla Pythona 3.9+. Uruchom python ex_torrenty.py -h.
W aplikacji ustaw EX_UID, EX_PASS, EX_HASHV i EX_USER_AGENT w środowisku
procesu lub przekaż wartości do ExTorrenty(uid, password_cookie, hashv, user_agent).
EX_PASS to wartość cookie pass, nigdy hasło do konta.
"""
import argparse
import getpass
import http.client
import json
import os
import re
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlencode

SORT = ("seeders_desc", "seeders_asc", "date_desc", "date_asc", "size_desc", "size_asc")
BASE = "/api/qt/torrents"


class APIError(Exception):
    def __init__(self, status, message, retry_after=None):
        self.status = status
        self.retry_after = retry_after
        hint = f" Ponów po {retry_after} s." if retry_after is not None else ""
        super().__init__(f"HTTP {status} — {message}{hint}")


def positive(value):
    if not re.fullmatch(r"[1-9][0-9]*", str(value)):
        raise ValueError("ID i numer strony muszą być dodatnimi liczbami całkowitymi.")
    return int(value)


class ExTorrenty:
    def __init__(self, uid, password_cookie, hashv, user_agent):
        for v in (uid, password_cookie, hashv):
            if not re.fullmatch(r"[!-~]+", v) or ";" in v:
                raise ValueError("Podaj osobno same wartości cookies.")
        if not re.fullmatch(r"[ -~]+", user_agent) or not user_agent.strip():
            raise ValueError("Sprawdź User-Agent.")
        self._headers = {"Cookie": f"uid={uid}; pass={password_cookie}; hashv={hashv}",
                         "User-Agent": user_agent}
        self._lock = threading.Lock()
        self._next = 0
        self.rate = {}

    @classmethod
    def from_env(cls, prompt=False):
        values = []
        for key in ("EX_UID", "EX_PASS", "EX_HASHV", "EX_USER_AGENT"):
            v = os.getenv(key)
            if not v and prompt and sys.stdin.isatty():
                v = getpass.getpass(f"{key} (ukryte): ")
            if not v:
                raise ValueError(f"Brak {key}. Ustaw zmienną środowiskową.")
            values.append(v)
        return cls(*values)

    def _get(self, suffix, binary=False):
        with self._lock:
            time.sleep(max(0, self._next - time.monotonic()))
            self._next = time.monotonic() + 1.01
            # Stały host HTTPS. Brak automatycznych przekierowań i ponowień.
            conn = http.client.HTTPSConnection("ex-torrenty.org", timeout=25)
            try:
                conn.request("GET", BASE + suffix, headers=self._headers)
                r = conn.getresponse()
                self.rate = {k: v for k, v in r.getheaders()
                             if k.lower().startswith("x-ratelimit-")}
                data = r.read(32 * 1024 * 1024 + 1)
                if len(data) > 32 * 1024 * 1024:
                    raise APIError(r.status, "Odpowiedź przekracza 32 MiB.")
                if r.status != 200:
                    try:
                        err = json.loads(data)
                    except ValueError:
                        err = {}
                    if not isinstance(err, dict):
                        err = {}
                    delay = r.getheader("Retry-After") or err.get("retry_after")
                    if r.status == 429 and str(delay).isdigit():
                        self._next = max(self._next, time.monotonic() + int(delay))
                    msg = err.get("error") or "Sprawdź sesję i adres żądania."
                    raise APIError(r.status, f"{msg} {err.get('message', '')}".strip(), delay)
                if binary:
                    if r.headers.get_content_type() != "application/x-bittorrent" or not data.startswith(b"d"):
                        raise APIError(200, "Nie otrzymano pliku .torrent.")
                    return data
                try:
                    return json.loads(data)
                except ValueError:
                    raise APIError(200, "Brak poprawnego JSON. Sprawdź sesję.") from None
            finally:
                conn.close()

    def search(self, q="", page=1, per_page=50, category=None, sort="seeders_desc"):
        if sort not in SORT or positive(per_page) > 100:
            raise ValueError("Sprawdź sortowanie i per_page (1–100).")
        params = dict(page=positive(page), per_page=per_page, sort=sort)
        if q.strip():
            params["q"] = q.strip()
        if category is not None:
            ids = str(category).split(",")
            if len(ids) > 10:
                raise ValueError("Maksymalnie 10 kategorii.")
            params["category"] = ",".join(str(positive(i.strip())) for i in ids)
        result = self._get("?" + urlencode(params))
        if not isinstance(result, dict) or not isinstance(result.get("results"), list):
            raise APIError(200, "Brak listy results.")
        return result

    def details(self, torrent_id):
        """Ścieżka przyjęta roboczo. Sekcji 2 brakuje na zrzutach."""
        return self._get(f"/{positive(torrent_id)}")

    def download(self, torrent_id):
        """Zwraca bytes. Wywołanie zużywa limit pobrań konta."""
        return self._get(f"/{positive(torrent_id)}/download", binary=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    s = commands.add_parser("search", help="Wyszukaj, maks. 8 słów lub fraz w cudzysłowie")
    s.add_argument("q", nargs="?", default="")
    s.add_argument("--category", help="np. 5,27")
    s.add_argument("--page", type=int, default=1)
    s.add_argument("--per-page", type=int, default=50)
    s.add_argument("--sort", choices=SORT, default=SORT[0])
    commands.add_parser("details", help="Szczegóły (ścieżka niepotwierdzona)").add_argument("id", type=int)
    d = commands.add_parser("download", help="Zapisz plik .torrent")
    d.add_argument("id", type=int)
    d.add_argument("--output", type=Path)
    a = parser.parse_args()
    client = ExTorrenty.from_env(prompt=True)
    if a.action == "download":
        path = a.output or Path(f"{a.id}.torrent")
        if path.exists():
            raise ValueError("Plik już istnieje.")
        data = client.download(a.id)
        with path.open("xb") as f:
            f.write(data)
        print(path)
        return
    result = (client.search(a.q, a.page, a.per_page, a.category, a.sort)
              if a.action == "search" else client.details(a.id))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (APIError, ValueError, OSError, http.client.HTTPException, EOFError) as exc:
        sys.exit(f"Błąd: {exc}")
