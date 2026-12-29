# BAKAJ

### Automatyczne domowe centrum multimedialne. Jak Plex czy Jellyfin, tylko o wiele lepsze!

Domowe centrum filmów na Raspberry Pi: telewizor obsługiwany pilotem, panel w przeglądarce, Jellyfin i qBittorrent. Instalator przygotowuje wszystko sam, a Ty odpowiadasz na kilka pytań.

> Pobieraj i udostępniaj tylko te treści, do których masz prawa.

## Jak to wygląda

Filmy i plakaty na zdjęciach są wymyślone.

### Na telewizorze

![Biblioteka filmów z wyróżnionym filmem i kontynuowaniem oglądania](zdjecia/tv-biblioteka.webp)

| | |
|---|---|
| ![Karty filmów w bibliotece](zdjecia/tv-siatka.webp) **Biblioteka** | ![Ekran filmu z wyborem dźwięku i napisów](zdjecia/tv-film.webp) **Ekran filmu** |
| ![Wybór profilu: Rodzic albo Dziecko](zdjecia/tv-profile.webp) **Profile: rodzic i dziecko** | ![Postęp pobierania i ostatnio pobrane filmy](zdjecia/tv-pulpit.webp) **Pobieranie** |
| ![Cztery sposoby szukania filmów](zdjecia/tv-szukaj.webp) **Szukanie filmów** | ![Lista filmów w kinach](zdjecia/tv-kina.webp) **Kina** |

### Na komputerze

![Strona Pobierz film ze stanem Raspberry Pi](zdjecia/pc-pobierz.webp)

| | |
|---|---|
| ![Biblioteka filmów w przeglądarce](zdjecia/pc-biblioteka.webp) **Biblioteka** | ![Lista życzeń](zdjecia/pc-lista.webp) **Lista życzeń** |

## Co przygotować

| Rzecz | Uwagi |
|---|---|
| Raspberry Pi 5 | program powstał i działa na tym modelu |
| Karta SD, co najmniej 32 GB | na system |
| **Zewnętrzny dysk USB na filmy** | wymagany. **Instalator formatuje go w całości**, więc najpierw skopiuj z niego swoje pliki |
| Telewizor przez HDMI | opcjonalnie; pilot działa, jeśli telewizor obsługuje HDMI-CEC |
| Internet | najlepiej kablem |

## Krok 1. Nagraj system

1. Pobierz [Raspberry Pi Imager](https://www.raspberrypi.com/software/) na komputer i włóż kartę SD.
2. Wybierz swój model i system **Raspberry Pi OS (64-bit)** z pulpitem. Musi być oparty na Debianie 13 (trixie).
3. W ustawieniach Imagera podaj nazwę użytkownika, hasło, Wi-Fi i strefę czasową.
4. Nagraj kartę, włóż ją do Raspberry Pi i poczekaj na pulpit.

## Krok 2. Podłącz dysk

Podłącz dysk do niebieskiego portu USB 3. Duży dysk (3,5 cala) potrzebuje własnego zasilacza.

## Krok 3. Uruchom instalator

Otwórz **Terminal** na pulpicie Raspberry Pi, wklej tę linię i naciśnij Enter:

```
curl -fsSL https://raw.githubusercontent.com/hartall/bakaj/main/instaluj.sh | bash
```

**Z pendrive'a:** na stronie tego repozytorium wybierz **Code → Download ZIP**, rozpakuj plik i skopiuj folder na pendrive. W Terminalu wpisz `bash `, przeciągnij do okna plik `instaluj.sh` i naciśnij Enter. Internet nadal jest potrzebny.

Instalator zapyta o:

1. **wariant**: z telewizorem albo tylko serwer,
2. **dysk**: pokaże, co na nim jest. Dysk z danymi sformatuje dopiero, gdy wpiszesz słowo `FORMATUJ`,
3. **kto będzie korzystać**: tylko dorośli albo dorośli i dzieci,
4. **nazwy folderów, login i hasło**.

Potem pracuje sam i pokazuje pasek postępu. Trwa to zwykle kilkanaście minut, zależnie od internetu. Jeśli coś się nie uda, możesz powtórzyć ten krok.

## Krok 4. Dokończ w przeglądarce

1. Po ponownym uruchomieniu otwórz na komputerze adres, który podał instalator, np. `https://192.168.1.20:8090`.
2. Przeglądarka ostrzeże o certyfikacie, bo Raspberry Pi wystawia go samo. Wybierz **Zaawansowane → Przejdź dalej**.
3. Zaloguj się. Pojawi się okno **Skonfiguruj teraz**, które prowadzi przez dwa kroki wymagające Twoich kont:
   - **TMDB**: darmowy klucz do plakatów, opisów i szukania filmów,
   - **Ex-Torrenty**: sesja Twojego konta. Ten krok można pominąć.

## Co zrobi instalator

| Element | Szczegóły |
|---|---|
| Dysk | sprawdza go, formatuje (ext4) i podłącza na stałe w `/mnt/media` |
| Programy systemowe | Samba, FFmpeg, mpv, Chromium i narzędzia dysków z repozytorium systemu |
| Docker | z oficjalnego repozytorium `download.docker.com` |
| Jellyfin i qBittorrent | kontenery z hasłem podanym w instalatorze |
| Foldery, tagi i hotfoldery | Na każdym dysku te same: `dysk1_rodzic`, `dysk1_dziecko` i `dysk1_wspolne`, a w nich `filmy` i `seriale`. Kolejny dysk przygotujesz w zakładce „Foldery i tagi” |
| Konta w Jellyfinie | `Rodzic` widzi wszystko, `Dziecko` tylko foldery `dziecko` i `wspolne` |
| Foldery sieciowe | `torrenty` (tu wrzucasz pliki `.torrent`) i `dysk` |

Kolejne dyski i foldery dodasz później w panelu: **Disk Manager** oraz **Foldery i tagi**.

## Aktualizacja, naprawa i usunięcie

Nową wersję wgrasz w panelu: **Ustawienia → Aktualizacja systemu → Sprawdź aktualizację**. Lista zmian jest też w [wydaniach](https://github.com/hartall/bakaj/releases).

Żeby naprawić albo usunąć BAKAJ, uruchom jeszcze raz to samo polecenie co przy instalacji i wybierz czynność z menu. Filmy, konta i ustawienia zostają.

## Gdy coś nie działa

| Problem | Co zrobić |
|---|---|
| Instalator nie widzi dysku | zmień port lub kabel; duży dysk podłącz przez zasilacz |
| Krok się nie udał | wybierz „Spróbuj ponownie”; szczegóły są w `~/bakaj-instalacja.log` |
| Panel się nie otwiera | wpisz adres z `https://` na początku i z `:8090` na końcu |
| Pusty telewizor | poczekaj 2 minuty po włączeniu; sprawdź `systemctl --user status jam-kiosk` |

## Bezpieczeństwo

BAKAJ jest przeznaczony do sieci domowej. Nie przekierowuj na routerze portów 8080, 8090, 8096 ani 445. Hasła i klucze zostają na Raspberry Pi.
