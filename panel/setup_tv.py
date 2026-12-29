"""Read-only TV setup telemetry and diagnostic job."""
import glob
import importlib
import ipaddress
import json
import re
import os
import socket
import sqlite3
import subprocess
import threading
import time
import urllib.request
import urllib.error
import narzedzia, pomiary, kino, codziennie, biblioteka

def stats():
    d = narzedzia.pulpit()
    net = kino.tv_stan()
    now = int(time.time())
    b = pomiary.baza()
    try:
        cpu, ram, oldest = b.execute('SELECT max(cpu_max),max(ram_max),min(t) FROM pomiary WHERE t>=?', (now-86400,)).fetchone()
    finally:
        b.close()
    d.update(net=net, peak={'cpu':cpu,'ram':ram,'oldest':oldest})
    return d

lock = threading.Lock()
job = {'running': False, 'rows': [], 'current': '', 'completed': None}
def state():
    with lock:
        return dict(job, rows=[dict(x) for x in job['rows']])

def command(args, timeout=8):
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout)

def http(url, timeout=7):
    with urllib.request.urlopen(url,timeout=timeout) as r:
        return r.read(2048).decode('utf-8','replace').strip()

def disk():
    if not os.path.ismount(codziennie.DYSK):
        raise RuntimeError('Sprawdź połączenie i zamontowanie dysku z filmami. / Check drive connection and mount.')
    os.statvfs(codziennie.DYSK)
    with os.scandir(codziennie.DYSK) as it:
        next(it,None)
    return ('ok',codziennie.DYSK)

def jellyfin():
    text=http('http://127.0.0.1:8096/health')
    if text.lower()!='healthy':
        raise RuntimeError('Jellyfin: '+text[:80])
    return ('ok','HTTP /health: Healthy')

def qbit(qb):
    v=qb('app/version').strip()
    if not v: raise RuntimeError('No version')
    data=json.loads(qb('transfer/info'))
    if not isinstance(data,dict): raise RuntimeError('Invalid transfer API')
    return ('ok',v+' · API OK')

def smb_check():
    with socket.create_connection(('127.0.0.1',445),timeout=4):
        pass
    return ('ok','TCP 445')

def modules():
    for name in ('biblioteka','kino','kino_ex','ex_torrenty','monitor','narzedzia','pomiary','siec','wtyczki','skany','kontenery','kopia','plany'):
        importlib.import_module(name)
    import siec, monitor, wtyczki
    if not isinstance(siec.karty(),list): raise RuntimeError('Network module')
    if not isinstance(monitor.stan(),dict): raise RuntimeError('Monitoring module')
    wtyczki.pulpit()
    return ('ok','13 modułów · sieć, monitoring, wtyczki OK / 13 modules · network, monitoring, plugins OK')

def db_check():
    with sqlite3.connect('file:'+biblioteka.BAZA+'?mode=ro', uri=True, timeout=4) as db:
        db.execute('SELECT name FROM sqlite_master LIMIT 1').fetchone()
    b=pomiary.baza()
    try: b.execute('SELECT max(t) FROM pomiary').fetchone()
    finally: b.close()
    return ('ok','SQLite: Jellyfin + BAKAJ')

def router():
    p=command(['ip','-4','route','show','default'])
    words=p.stdout.split()
    if 'via' not in words: raise RuntimeError('Brak bramy domyślnej / No default gateway')
    gateway=str(ipaddress.ip_address(words[words.index('via')+1]))
    p=command(['ping','-n','-c','2','-W','2',gateway],6)
    if p.returncode: return ('warn',gateway+' · brak ICMP / no ICMP response')
    return ('ok',gateway)

def dns():
    p=command(['getent','ahostsv4','api.ipify.org'],8)
    if p.returncode or not p.stdout.strip(): raise RuntimeError('Sprawdź DNS / Check DNS')
    return ('ok','DNS OK')

def internet():
    addr=http('https://api.ipify.org',10)
    ipaddress.ip_address(addr)
    return ('ok',addr)

def updates():
    p=command(['apt','list','--upgradable'],20)
    if p.returncode: return ('warn','Nie można sprawdzić APT / APT check unavailable')
    n=sum('/' in x for x in p.stdout.splitlines()[1:])
    lists=[os.path.getmtime(x) for x in glob.glob('/var/lib/apt/lists/*InRelease')]
    age=(time.time()-max(lists))/3600 if lists else float('inf')
    suffix='; odśwież katalog APT / refresh APT cache' if age>48 else ''
    if n or suffix:
        return ('warn',str(n)+' pakietów do aktualizacji / upgradable packages'+suffix)
    return ('ok','APT: 0 oczekujących / pending (cached)')

def app_updates(qb):
    import skladniki
    results=[]
    warning=False
    for name,key,current in (
        ('Jellyfin','jellyfin',skladniki.wersja_jellyfin()),
        ('qBittorrent','qbittorrent',skladniki.wersja_qb(qb))):
        try:
            latest=skladniki.pobierz(skladniki.WYDANIA[key],12)['tag_name']
            c,l=skladniki.liczby(current),skladniki.liczby(latest)
            if not c or not l: raise ValueError()
            if c<l:
                warning=True
                results.append(name+': '+str(current)+' → '+str(latest)+' (aktualizacja / update)')
            else: results.append(name+': '+str(current)+' OK')
        except Exception:
            warning=True
            results.append(name+': '+(current or '?')+' · nie potwierdzono aktualności / latest version not verified')
    return ('warn' if warning else 'ok','; '.join(results))

FAIL={
'disk':'Sprawdź USB i montowanie / Check USB and mount',
'jellyfin':'Sprawdź kontener Jellyfin i port 8096 / Check Jellyfin container and port 8096',
'qbit':'Sprawdź kontener qBittorrent i port 8080 / Check qBittorrent container and port 8080',
'smb':'Sprawdź usługę Samba / Check Samba service',
'modules':'Sprawdź instalację BAKAJ / Check BAKAJ installation',
'db':'Sprawdź dostęp do bazy Jellyfin i BAKAJ / Check database access',
'router':'Sprawdź kabel, Wi-Fi i bramę / Check cable, Wi-Fi and gateway',
'dns':'Sprawdź serwer DNS / Check DNS server',
'internet':'Sprawdź router i łącze internetowe / Check router and internet',
'updates':'Sprawdź APT / Check APT',
'app_updates':'Sprawdź wersje kontenerów / Verify container versions'}

def run(qb):
    tests=[('disk',disk),('jellyfin',jellyfin),('qbit',lambda:qbit(qb)),('smb',smb_check),('modules',modules),('db',db_check),('router',router),('dns',dns),('internet',internet),('updates',updates),('app_updates',lambda:app_updates(qb))]
    try:
        for key, f in tests:
            with lock: job['current']=key
            try: status, detail=f()
            except Exception:
                status,detail='fail',FAIL.get(key,'Check service')
            with lock: job['rows'].append({'key':key,'status':status,'detail':detail})
    finally:
        with lock: job.update(running=False,current='',completed=int(time.time()))

def start(d,qb):
    with lock:
        if job['running']: return {'started':False}
        job.update(running=True,rows=[],current='',completed=None)
    threading.Thread(target=run, args=(qb,), daemon=True).start()
    return {'started':True}


# Persist a single validated wallpaper server-side, visible to authenticated clients.
import base64, io, tempfile
from pathlib import Path
from PIL import Image
BG=Path.home()/'.config/media-panel/tv-background.img'
BGMAX=2*1024*1024
BGTYPES={'JPEG':'image/jpeg','PNG':'image/png','WEBP':'image/webp'}
def bg_validate(raw):
    if not raw or len(raw)>BGMAX: raise ValueError('Maksymalny rozmiar: 2 MB.')
    with Image.open(io.BytesIO(raw)) as im:
        if im.format not in BGTYPES: raise ValueError('Dozwolone: JPG, PNG, WebP.')
        w,h=im.size
        if not (320<=w<=7680 and 180<=h<=4320 and w*h<=33177600):
            raise ValueError('Nieprawidłowe wymiary obrazu.')
        if getattr(im,'is_animated',False): raise ValueError('Wybierz statyczny obraz.')
        mime=BGTYPES[im.format]; im.verify()
    return mime,w,h
def bg_get():
    try:
        raw=BG.read_bytes()
        mime,w,h=bg_validate(raw)
        return {'data':'data:'+mime+';base64,'+base64.b64encode(raw).decode('ascii'),'width':w,'height':h}
    except (OSError,ValueError): return {'data':None}
def bg_set(d):
    try:
        if d.get('reset') is True:
            if BG.exists(): os.replace(BG,BG.with_suffix('.previous'))
            return {'saved':True}
        data=d.get('data')
        if not isinstance(data,str) or len(data)>2800000 or ',' not in data: raise ValueError('Nieprawidłowy plik.')
        header,encoded=data.split(',',1)
        if header not in ('data:image/jpeg;base64','data:image/png;base64','data:image/webp;base64'): raise ValueError('Dozwolone: JPG, PNG, WebP.')
        raw=base64.b64decode(encoded,validate=True)
        mime,w,h=bg_validate(raw)
        if header!='data:'+mime+';base64': raise ValueError('Format pliku nie zgadza się z typem.')
        BG.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=BG.parent,prefix='.tv-background-',delete=False) as f:
            tmp=Path(f.name); f.write(raw)
        try: os.replace(tmp,BG)
        finally:
            if tmp.exists(): tmp.unlink()
        return {'saved':True,'width':w,'height':h}
    except Exception as e:
        return {'error':str(e)[:160] if isinstance(e,ValueError) else 'Nieprawidłowy obraz lub błąd zapisu.'}

GET={'/api/tv-setup':stats,'/api/tv-selftest':state,'/api/tv-background':bg_get}
POST={'/api/tv-background':bg_set}
