"""Porównanie metadanych. Bez pobierania torrentów."""
import datetime
import getpass
import json
import os
import re
import threading
import time
import unicodedata
from pathlib import Path
from ex_torrenty import ExTorrenty, APIError

CONFIG = Path.home()/'.config/media-panel/ex-session.json'
LOCK = threading.RLock()
STATE = dict(busy=False, message='', results={}, last=0)
CINEMA = dict(busy=False, message='', results={}, last=0)
NEXT = {'watch':0,'cinema':0}
WORKER = threading.Lock()
SCAN_COND = threading.Condition(LOCK)

def scan_checkpoint(state):
    with SCAN_COND:
        while state.get("paused"):
            SCAN_COND.wait()



import sqlite3
import contextlib
from zoneinfo import ZoneInfo
from siec import Blad as InputError

DEFAULTS=dict(hours=6,stream=12,mode='off',finish=False,alerts=False)
@contextlib.contextmanager
def db():
    path=cache().with_name('torrent-history.sqlite3')
    path.parent.mkdir(parents=True,exist_ok=True)
    with contextlib.closing(sqlite3.connect(path,timeout=10)) as c:
        if c.execute('pragma user_version').fetchone()[0]<3:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS prefs(k TEXT PRIMARY KEY,v TEXT);
            CREATE TABLE IF NOT EXISTS baseline(f TEXT PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS seen(f TEXT,r INTEGER,stamp INTEGER,fresh INTEGER,PRIMARY KEY(f,r));
            CREATE TABLE IF NOT EXISTS downloads(h TEXT PRIMARY KEY,added INTEGER,done INTEGER);
            CREATE TABLE IF NOT EXISTS queue(id INTEGER PRIMARY KEY AUTOINCREMENT,f TEXT,msg TEXT,due INTEGER);
            UPDATE queue SET f='download' WHERE f LIKE 'mute:%';
            DELETE FROM prefs WHERE k LIKE 'mute:%';
            CREATE TABLE IF NOT EXISTS scan_new(f TEXT,r INTEGER,day TEXT,pending INTEGER,PRIMARY KEY(f,r));
            PRAGMA user_version=3;
            """)
        with c:
            yield c

def prefs(c):
    return dict(DEFAULTS,**{k:json.loads(v) for k,v in c.execute('select k,v from prefs')})

def options(d):
    import alerty
    key=d.get('key')
    v=d.get('value')
    if key is not None:
        if key in ('hours','stream'):
            ok=type(v)==int and v in (0,1,2,3,6,12,24,48,168)
        elif key=='mode':
            ok=v in ('off','now','week')
        elif key in ('finish','alerts') or re.fullmatch(r'notify:-?[0-9]{1,12}',str(key)):
            ok=type(v)==bool
        else:
            ok=False
        if not ok:
            raise InputError('Błędna opcja powiadomień.')
    with db() as c:
        if key is not None:
            c.execute('insert or replace into prefs values(?,?)',(key,json.dumps(v)))
            if key=='mode':
                if v=='off':
                    c.execute("delete from queue where f!='download'")
                else:
                    c.execute("update queue set due=? where f!='download'",(due(v),))
            if key=='finish' and not v:
                c.execute("delete from queue where f='download'")
            if key.startswith('notify:') and not v:
                c.execute('delete from queue where f=?',(key[7:],))
        if 'read' in d:
            c.execute('update seen set fresh=0 where f=? and stamp<=?',(str(d['read']),int(d.get('until',0))))
        p=prefs(c)
        p['fresh']={f:[n,t] for f,n,t in c.execute('select f,count(*),max(stamp) from seen where fresh=1 group by f')}
    p['mail']=bool(alerty.mail_konfig().get('wl'))
    return p

def due(mode):
    now=datetime.datetime.now(ZoneInfo('Europe/Warsaw'))
    if mode!='week':
        return int(now.timestamp())
    end=now.replace(hour=20,minute=0,second=0,microsecond=0)+datetime.timedelta(days=6-now.weekday())
    return int((end if end>now else end+datetime.timedelta(days=7)).timestamp())

def record(f,title,rows):
    with db() as c:
        c.execute('begin immediate')
        initial=c.execute('insert or ignore into baseline values(?)',(f,)).rowcount
        added=[]
        for r in rows:
            if c.execute('insert or ignore into seen values(?,?,?,?)',(f,r['id'],int(time.time()),1-initial)).rowcount and not initial:
                added.append(r['name'])
                pub=r.get('pub') or 0
                day=datetime.datetime.fromtimestamp(pub,ZoneInfo('Europe/Warsaw')).date().isoformat() if 0<pub<253402210800 else ''
                c.execute('insert or replace into scan_new values(?,?,?,1)',(f,r['id'],day))
        p=prefs(c)
        if added and p['mode']!='off' and p.get('notify:'+f):
            c.execute('insert into queue(f,msg,due) values(?,?,?)',(f,title+' — nowe torrenty: '+str(len(added))+'\n'+'\n'.join(added),due(p['mode'])))

def finish_summary():
    with db() as c:
        c.execute('delete from scan_new where pending=0')
        c.execute('update scan_new set pending=0')

def summary(keys):
    grouped={}
    with db() as c:
        for f,day,n in c.execute('select f,day,count(*) from scan_new where pending=0 group by f,day order by day desc'):
            if f in keys:
                grouped.setdefault(f,[]).append([day,n])
    return grouped

def completed(rows):
    import alerty
    events=[]
    with db() as c:
        c.execute('begin immediate')
        p=prefs(c)
        for r in rows:
            h=r['hash']
            a=int(r.get('added_on') or 0)
            done=int(r.get('progress',0)>=1)
            old=c.execute('select added,done from downloads where h=?',(h,)).fetchone()
            if old and old[0]==a and old[1]>=done:
                continue
            c.execute('insert or replace into downloads values(?,?,?)',(h,a,done))
            if done and (old==(a,0) or (p.get('observed') and a>p['observed'])):
                msg='Pobrano torrent: '+r['name']
                if p['finish']:
                    c.execute('insert into queue(f,msg,due) values(?,?,0)',('download',msg))
                if p['alerts']:
                    events.append((h,msg))
        if not p.get('observed'):
            c.execute("insert into prefs values('observed',?)",(str(int(time.time())),))
    for h,msg in events:
        with alerty.blok:
            alerty.otworz('download:'+h,'kino',msg,None,'','Osobne ustawienia powiadomień')
            alerty.zamknij('download:'+h)

def deliver():
    import alerty
    if not alerty.mail_konfig().get('wl'):
        return
    with db() as c:
        rows=c.execute('select id,f,msg from queue where due<=? order by id',(int(time.time()),)).fetchall()
        p=prefs(c)
    if not rows:return
    watching=targets('watch',[])
    for download in (False,True):
        group=[r for r in rows if (r[1]=='download')==download]
        if not group:continue
        msgs=[msg for _,f,msg in group if (p['finish'] if download else f in watching and p.get('notify:'+f) and p['mode']!='off')]
        if msgs:
            subject='Zakończone pobieranie' if download else 'Nowe torrenty' if p['mode']=='now' else 'Nowe torrenty — podsumowanie tygodnia'
            alerty.wyslij(subject,'\n\n'.join(msgs))
        with db() as c:
            c.executemany('delete from queue where id=?',[(r[0],) for r in group])

def mail_loop():
    while True:
        try:
            deliver()
        except Exception as e:
            print('Powiadomienia:',type(e).__name__,flush=True)
            time.sleep(300)
        time.sleep(30)

def configure():
    values = [getpass.getpass(k + ' (ukryte): ').strip()
              for k in ('uid', 'pass (cookie)', 'hashv', 'User-Agent')]
    client = ExTorrenty(*values)
    try:
        client.search('ubuntu', per_page=1)
    except APIError as e:
        raise SystemExit(f'Błąd HTTP {e.status}. Sprawdź sesję, dostęp API i limity.')
    except Exception:
        raise SystemExit('Nie udało się połączyć z Ex-Torrenty.')
    CONFIG.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = CONFIG.with_suffix('.tmp')
    with tmp.open('x') as out:
        json.dump(values, out)
    tmp.replace(CONFIG)
    print('Test API OK. Zapisano sesję użytkownika.')


def norm(s):
    s = unicodedata.normalize('NFKD', s.casefold().replace('ł','l'))
    return ' '.join(re.findall(r'[^\W_]+', ''.join(c for c in s if not unicodedata.combining(c))))


MOVIES={573:'Filmy 4K UHD',17:'Filmy HD',23:'Filmy x264',265:'Filmy x265 HEVC',1:'Filmy XviD/DivX',642:'Filmy / Bajki',12:'Filmy 3D',20:'Filmy DVD',530:'Filmy TS/CAM',826:'REMUX / Complete'}
SERIES={922:'Seriale zagraniczne'}
CATEGORIES={**MOVIES,**SERIES}
FILTER_VERSION=1

def selected():
    with db() as c:
        return set(prefs(c).get('categories',list(CATEGORIES))) & set(CATEGORIES)

def allowed_categories(tv):
    return selected().intersection(SERIES if tv else MOVIES)

def change_categories(ids):
    if not isinstance(ids,list) or any(type(i)!=int or i not in CATEGORIES for i in ids):
        raise InputError('Nieznana kategoria.')
    with LOCK:
        if STATE['busy'] or CINEMA['busy']:
            raise InputError('Poczekaj na zakończenie skanu i zapisz ponownie.')
        if set(ids)!=selected():
            with db() as c:
                c.execute("insert or replace into prefs values('categories',?)",(json.dumps(sorted(set(ids))),))
                c.execute("delete from queue where f!='download'")
                c.execute("update seen set fresh=0 where fresh=1")
                c.execute("delete from scan_new")
            for state in (STATE,CINEMA):
                state.update(results={},last=0,done=0,total=0,message='Zmieniono kategorie. Uruchom skan.')
            save()
    return dict(selected=sorted(selected()))

def score(name,titles,year,tv=False):
    text=norm(name)
    if re.search(r'\b(?:porn\w*|erot\w*|xxx\w*|sex|hentai|hardcore|nsfw|18 plus|soundtrack|ost|trailer|zwiastun|audiobook)\b',text) or '18+' in name:
        return 0
    titles=set(filter(None,titles))
    variants=titles|{a+' '+b for a in titles for b in titles if a!=b}
    for title in variants:
        if not text.startswith(title+' '):
            continue
        tail=text[len(title):].strip()
        if tv:
            if year and tail.startswith(year+' '):
                tail=tail[len(year):].strip()
            if re.match(r'^(?:s\d{1,3}(?:e\d{1,4})*|sezony?|seasons?|odcinek|odc|episode|e\d{2,4}|\d{1,2}x\d{2,3})\b',tail):
                return 2
        elif re.fullmatch(r'(?:19|20)\d\d',year) and tail.split()[:1]==[year]:
            return 2
    return 0

def safe_row(row,ids,titles,year,tv):
    if str(row.get('category_id')) not in {str(i) for i in ids}:
        return 0
    if re.search(r'erot|porn|xxx|adult|18\+',str(row.get('category','')),re.I):
        return 0
    return score(row.get('name') or '',titles,year,tv)


def search_titles(film):
    import kino
    en=kino.english_title(film['id']) if film.get('id') else ''
    return list(dict.fromkeys(filter(None,map(norm,[film['tytul'],en,film.get('oryginal') or '']))))

def check(client, film, checkpoint=lambda:None):
    best = 0
    releases = {}
    tv=film.get('typ')=='tv' or film.get('id',0)<0
    ids=allowed_categories(tv)
    if not ids:
        return 0,[]
    titles=search_titles(film)
    for query in dict.fromkeys(' '.join(t.split()[:8]) for t in titles):
        checkpoint()
        time.sleep(2)
        checkpoint()
        data = client.search(query, per_page=100,category=','.join(map(str,sorted(ids))))
        for row in data['results']:
            level = safe_row(row,ids,titles,film['data'][:4],tv)
            if not level:
                continue
            best = max(best, level)
            name = row['name'][:300]
            labels = re.findall(r'(?i)\b(?:2160p?|1080[pi]?|720p?|576p?|480p?|4k|uhd|hdr10?|dolby[ .-]?vision|web[ .-]?(?:dl|rip)|blu[ .-]?ray|bdrip|brrip|remux|hdcam|cam|dvd(?:rip)?|x26[45]|hevc)\b',name.replace('_',' '))
            releases[int(row['id'])] = dict(id=int(row['id']),name=name,category_id=int(row['category_id']),level=level,pub=int(row.get('pub_date') or 0),
                quality=' · '.join(dict.fromkeys(x.upper() for x in labels)) or 'Jakość niepodana',
                size=int(row.get('size') or 0),seeds=int(row.get('seeds') or 0))
    return best,sorted(releases.values(),key=lambda x:(x['seeds'],x['pub']),reverse=True)


def submit(qb,d):
    import base64, kino, torrenty, codziennie
    from siec import Blad
    key=str(d.get('film'))
    with kino.blok:
        saved=kino.oznaczone().get(key,{})
        if saved.get('stan')!='chce':
            raise Blad('Odśwież listę obserwowanych.')
    tag=str(d.get('tag',''))
    if not codziennie.wczytaj(codziennie.TAGI).get(tag,{}).get('hotfolder'):
        raise Blad('Wybierz aktywny tag.')
    with LOCK:
        entry=STATE['results'].get(key,[])
        if len(entry)<3 or not any(x['id']==d.get('release') for x in entry[2]):
            raise Blad('Odśwież listę wydań.')
        if time.time()<STATE.get('retry',0):
            raise Blad('Poczekaj na odnowienie limitu API.')
        try:
            client=ExTorrenty(*json.loads(CONFIG.read_text()))
            row=client.details(d['release'])
            film=saved['film']
            tv=film.get('typ')=='tv' or film['id']<0
            titles=search_titles(film)
            if str(row.get('id'))!=str(d['release']) or not safe_row(row,allowed_categories(tv),titles,film['data'][:4],tv):
                raise Blad('Wydanie nie spełnia filtrów. Odśwież wyniki.')
            blob=client.download(d['release'])
        except APIError as e:
            if e.status==429:
                STATE['retry']=time.time()+(int(e.retry_after) if str(e.retry_after).isdigit() else 60)
            raise Blad(f'Ex-Torrenty HTTP {e.status}. Sprawdź sesję i limity pobrań.')
        except Exception:
            raise Blad('Nie udało się pobrać pliku torrent.')
        result=torrenty.dodaj(qb,dict(tag=tag,tresc=base64.b64encode(blob).decode(),potwierdz=d.get('potwierdz') is True))
        if isinstance(result,dict) and 'potwierdzone' not in result:
            raise Blad('Film jest już w historii pobrań. Nie dodano ponownie.')
        return result



def session_settings(request,d):
    import tempfile
    from siec import Blad
    import ssl
    local=isinstance(request.connection,ssl.SSLSocket) and request.headers.get('Origin')=='https://'+request.headers.get('Host','')
    if d.get('action')=='status':
        return dict(saved=CONFIG.is_file(),local=bool(local),busy=STATE['busy'],categories=CATEGORIES,selected=sorted(selected()))
    if not local:
        raise Blad('Otwórz panel przez HTTPS.')
    if d.get('action')=='categories':
        return change_categories(d.get('ids'))
    if d.get('action')!='save':
        raise Blad('Nieprawidłowa operacja.')
    values=[d.get(k) for k in ('uid','pass','hashv','agent')]
    if not all(isinstance(v,str) and 0<len(v)<=4096 for v in values):
        raise Blad('Uzupełnij wszystkie cztery pola.')
    try:
        client=ExTorrenty(*values)
    except ValueError:
        raise Blad('Wklej same wartości bez nazw, średników i znaków nowej linii.')
    try:
        client.search('ubuntu',per_page=1)
    except APIError as e:
        raise Blad({403:'Odmowa dostępu. Sprawdź ważność konta, włączenie API, cookies i User-Agent.',429:'Limit zapytań. Odczekaj przed ponownym testem.'}.get(e.status,'API nie potwierdziło sesji.'))
    except Exception:
        raise Blad('Nie udało się połączyć z Ex-Torrenty.')
    with LOCK:
        try:
            CONFIG.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            with tempfile.NamedTemporaryFile(mode='w',dir=CONFIG.parent,delete=False) as f:
                try:
                    json.dump(values,f)
                    f.flush()
                    os.fsync(f.fileno())
                    os.replace(f.name,CONFIG)
                finally:
                    Path(f.name).unlink(missing_ok=True)
        except OSError:
            raise Blad('Nie udało się zapisać ustawień na Raspberry Pi.')
        NEXT["watch"]=0
        status({'start':True})
    return dict(saved=True,local=True,busy=True)

def cache():
    from monitor import DANE
    return Path(DANE)/'kino-ex.json'


def save():
    import codziennie
    path = cache()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    codziennie.zapisz(str(path), dict(summary_ready=True,filters=FILTER_VERSION,categories=sorted(selected()),results=STATE['results'],last=STATE['last'],cinema=CINEMA['results'],cinema_last=CINEMA['last']))


def targets(scope, ids):
    import kino
    with kino.blok:
        saved=kino.oznaczone()
        if scope=='watch':
            return {k:x['film'] for k,x in saved.items() if x['stan']=='chce'}
        allowed={str(i) for i in ids if type(i) is int and i>0}
        import codziennie
        return {str(f['id']):f for month in codziennie.wczytaj(kino.PLIK,{}).values()
                for f in month['filmy'] if str(f['id']) in allowed and
                saved.get(str(f['id']),{}).get('stan')!='ignoruj'}


def scan(scope,ids):
    state=STATE if scope=='watch' else CINEMA
    with WORKER:
        try:
            films=targets(scope,ids)
            with LOCK:
                state.update(done=0,total=len(films),found=0,matched=0)
            if not films:
                if scope=='watch':
                    finish_summary()
                with LOCK:
                    state['outcome']='success'
                    state['message']='Brak obserwowanych tytułów.' if scope=='watch' else 'Brak premier do sprawdzenia.'
                    NEXT[scope]=0
                return
            client=ExTorrenty(*json.loads(CONFIG.read_text()))
            count=0
            for key,film in films.items():
                scan_checkpoint(state)
                with LOCK:
                    if STATE.get('retry',0)>time.time():
                        state['outcome']='error'
                        state['message']='Limit API. Spróbuj później.'
                        return
                    state['message']=f'Sprawdzam {count+1} z {len(films)}'
                if scope=='watch' and key not in targets(scope,[]):
                    with LOCK:
                        state["total"]-=1
                    continue
                result,versions=check(client,film,lambda:scan_checkpoint(state))
                scan_checkpoint(state)
                if scope=='watch' and key in targets(scope,[]):
                    record(key,film['tytul'],versions)
                count+=1
                with LOCK:
                    state['done']=count
                    if scope=='watch':
                        state['found']+=len(versions)
                        state['matched']+=int(bool(versions))
                    state['results'][key]=[result,int(time.time()),versions] if scope=='watch' else [result,int(time.time())]
                    if count%20==0:
                        save()
            with LOCK:
                if scope=='watch':
                    finish_summary()
                state.update(outcome='success',last=int(time.time()),message=f'Sprawdzono tytułów: {count}')
        except APIError as e:
            delay=int(e.retry_after) if str(e.retry_after).isdigit() else 60
            with LOCK:
                state['outcome']='error'
                if e.status==429:
                    STATE['retry']=time.time()+max(delay,60)
                state['message']='Sprawdź sesję i dostęp API.' if e.status==403 else f'Błąd Ex-Torrenty HTTP {e.status}'
        except Exception:
            state['outcome']='error'
            state['message']='Skan przerwany. Sprawdź konfigurację i połączenie.'
        finally:
            with LOCK:
                state.update(busy=False,paused=False,finished=time.time())
                try:
                    save()
                except OSError:
                    state['outcome']='error'
                    state['message']='Nie udało się zapisać wyników.'


def status(d):
    scope='cinema' if d.get('scope')=='cinema' else 'watch'
    state=CINEMA if scope=='cinema' else STATE
    ids=d.get('ids',[])
    if not isinstance(ids,list):
        ids=[]
    with LOCK:
        if not CONFIG.is_file():
            return dict(busy=False,results={},message='Skonfiguruj Ex-Torrenty w Ustawienia → API.',enabled=False)
        now=time.time()
        until=max(NEXT[scope],STATE.get('retry',0))
        if scope=='watch' and state['busy'] and d.get('control') in ('pause','resume'):
            state['paused']=d['control']=='pause'
            SCAN_COND.notify_all()
        if d.get('start') is True and not state['busy'] and now>=until:
            state.update(busy=True,paused=False,outcome=None,finished=0,done=0,total=0,found=0,matched=0,message='Czekam na zakończenie drugiego skanu…' if WORKER.locked() else 'Rozpoczynam skan…')
            NEXT[scope]=now+60
            threading.Thread(target=scan,args=(scope,ids),daemon=True).start()
        keys={str(i) for i in d.get('watch',[]) if type(i) is int} if isinstance(d.get('watch'),list) else set()
        return dict(state,enabled=True,newByDay=summary(keys) if scope=='watch' else {},results={k:v for k,v in state['results'].items() if scope=='cinema' or k in keys},
                    wait=max(0,int(max(until,NEXT[scope])-now+1)))


def loop():
    try:
        saved=json.loads(cache().read_text())
        if saved.get('filters')!=FILTER_VERSION or saved.get('categories')!=sorted(selected()):
            saved=dict(results={},last=0)
        with LOCK:
            if not STATE['busy']:
                STATE.update(results=saved['results'],last=saved['last'] if saved.get('summary_ready') else 0)
                if any('pub' not in r for row in STATE['results'].values() if len(row)>2 for r in row[2]):
                    STATE['last']=0
            if not CINEMA['busy']:
                CINEMA.update(results=saved.get('cinema',{}),last=saved.get('cinema_last',0))
    except (OSError,ValueError,TypeError,KeyError):
        pass
    with db() as c:
        if prefs(c).get('filtered')!=FILTER_VERSION:
            c.execute("delete from queue where f!='download'")
            c.execute("update seen set fresh=0 where fresh=1")
            c.execute("insert or replace into prefs values('filtered',?)",(str(FILTER_VERSION),))
    threading.Thread(target=mail_loop,daemon=True).start()
    attempt=0
    while True:
        try:
            with db() as c:
                hours=prefs(c)['hours']
        except (OSError,sqlite3.Error):
            time.sleep(60)
            continue
        if hours and CONFIG.is_file() and time.time()-max(STATE['last'],attempt)>=hours*3600 and not STATE['busy']:
            status({'start':True,'scope':'watch'})
            attempt=time.time()
        time.sleep(30)


if __name__ == '__main__':
    os.umask(0o077)
    configure()
