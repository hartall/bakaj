"""Kopiowanie pobranych filmow do folderow tagow. Zadania do folderu kolejka odklada kopiuj.sh z kontenera qBittorrenta."""
import datetime, os, re, shutil
import codziennie, historia, logi, nazwij
from bakaj.core.sciezki import DYSK, PANEL
from bakaj.core.wideo import WIDEO
from bakaj.services.tagi import tagi

KOLEJKA = os.path.join(PANEL, 'kolejka')
KLOG = os.path.join(PANEL, 'kopiuj.log')


def klog(t):
    with logi.blok, open(KLOG, 'a', encoding='utf-8') as f:
        f.write('%s %s\n' % (datetime.datetime.now().strftime('%F %T'), t))


def zadania():
    try:
        return sorted(n for n in os.listdir(KOLEJKA) if n[0] != '.')
    except FileNotFoundError:
        return []


def kopiuj(nr, lista, sciezka):
    """Kopiuje, nigdy nie nadpisuje."""
    pobrane = os.path.realpath(os.path.join(DYSK, 'pobrane'))
    src = os.path.normpath(pobrane + '/' + sciezka[len('/downloads/'):])
    if not sciezka.startswith('/downloads/') or not src.startswith(pobrane + os.sep):
        return klog('BLAD nieznana sciezka: ' + sciezka)
    if not os.path.exists(src):
        return klog('BLAD brak pliku: ' + sciezka)
    name, polska, ustawienia = os.path.basename(src), None, tagi()
    for t in [x.strip() for x in lista.split(',')]:
        if t not in ustawienia:
            continue
        final = name
        if ustawienia[t]['nazwy'] and (os.path.isdir(src) or re.search(WIDEO, name, re.I)):
            if polska is None:
                try:
                    polska = nazwij.nowa_nazwa(name)
                except nazwij.Niepewne as e:
                    polska = name
                    klog('NAZWA bez zmian: %s (%s)' % (name, e))
            final = polska
        d = os.path.join(DYSK, ustawienia[t]['cel'])
        jest = [n for n in dict.fromkeys((name, final)) if os.path.lexists(os.path.join(d, n))]
        if jest:
            klog('POMINIETO, juz istnieje: %s/%s (z: %s)' % (t, jest[0], name))
            historia.dopisz(name, t, jest[0], src, 'istnieje')
            continue
        tmp = os.path.join(d, '.kopia.' + nr)
        try:
            shutil.rmtree(tmp, ignore_errors=True)  # resztka po przerwanym kopiowaniu tego zadania
            os.makedirs(tmp)
            cel = os.path.join(tmp, final)
            if os.path.isdir(src):
                shutil.copytree(src, cel, symlinks=True, copy_function=shutil.copyfile)
            elif final != name:
                os.mkdir(cel)
                shutil.copyfile(src, os.path.join(cel, name))
            else:
                shutil.copyfile(src, cel)
            if os.path.lexists(os.path.join(d, final)):
                raise OSError('w miedzyczasie pojawil sie ' + final)
            os.rename(cel, os.path.join(d, final))
            klog('SKOPIOWANO: %s/%s (z: %s)' % (t, final, name))
            historia.dopisz(name, t, final, src, 'skopiowano')
        except (OSError, shutil.Error) as e:
            klog('BLAD kopiowania: %s/%s: %s' % (t, name, str(e)[:300]))
            historia.dopisz(name, t, '', src, 'blad')
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


def obsluz_kolejke():
    for nr in zadania():
        if not codziennie.dysk_jest():
            return
        p = os.path.join(KOLEJKA, nr)
        with open(p, 'rb') as f:
            cz = f.read().decode('utf-8', 'surrogateescape').split('\0')
        if len(cz) == 2:
            kopiuj(nr, *cz)
        else:
            klog('BLAD: nieczytelne zadanie ' + nr)
        os.remove(p)
