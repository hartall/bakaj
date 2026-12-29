// ---------- aktualizacja BAKAJ: karta w Ustawieniach i okna krok po kroku ----------
// Postep, kroki i log pochodza z serwera (/api/aktualizacja, opis w docs/AKTUALIZACJA-API.md). Okno niczego nie zgaduje.
// Stany okna i dozwolone przejscia. Pusty stan to zamkniete okno.
const PA_PRZEJSCIA={'':['sprawdza','plik','cofanie','postep','nowa','blad'],sprawdza:['','aktualna','nowa','blad','sprawdza'],aktualna:[''],nowa:['','postep'],plik:['','postep'],cofanie:['','postep'],postep:['','sukces','blad','postep'],sukces:[''],blad:['','sprawdza','plik','cofanie','nowa']};
const PA_KROKI={pobieranie:['Pobieranie',40],rozpakowanie:['Rozpakowywanie',5],weryfikacja:['Weryfikacja i próbne uruchomienie',15],kopia:['Kopia zapasowa',5],wgrywanie:['Wgrywanie plików',15],restart:['Ponowne uruchomienie panelu',20]};
const PA_ZRODLA={github:Object.keys(PA_KROKI),plik:Object.keys(PA_KROKI).slice(1),kopia:Object.keys(PA_KROKI).slice(2)};
let paStan='',paBlokada=false,paWyjscie=null,paD=null,paPlik=null,paPonow=null,paLinie=[],paPetla='';
const paCzekaj=ms=>new Promise(r=>setTimeout(r,ms)),paP=(t,k)=>el('p',{textContent:t,className:k||''}),paB=(t,f,k)=>{const b=el('button',{type:'button',textContent:t,className:k||''});b.onclick=f;return b};
const paData=k=>{const m=k.match(/(\d{4})(\d\d)(\d\d)-(\d\d)(\d\d)/);return m[3]+'.'+m[2]+'.'+m[1]+', '+m[4]+':'+m[5]};
// Opis wydania: czesc po "## English" jest dla angielskiego panelu.
const paZmiany=w=>{const cz=w.opis.split(/^## English\s*$/m);return(document.documentElement.lang=='en'&&cz[1]||cz[0]).split('\n').map(x=>x.trim()).filter(x=>x&&!x.startsWith('#')).map(x=>x.replace(/^[-*] /,''))};

function paRysuj(d){paD=d;const g=d.github,w=g.wydanie,r=d.wynik||{},z=$('paZnak'),zle=g.blad;
z.className='odz '+(zle?'c':g.nowsza?'p':w?'z':'s');z.textContent='Wersja '+(d.wersja||'?')+(zle?' · Błąd sprawdzania':g.nowsza?' · Dostępna '+w.wersja:w?' · Aktualna':'');
$('paKiedy').textContent=g.kiedy?'Ostatnie sprawdzenie: '+kuData(g.kiedy):'Jeszcze nie sprawdzano aktualizacji.';
$('paGitStan').className=zle?'uwaga':'';$('paGitStan').textContent=zle?zle.tekst:w?'Ostatnie wydanie: '+w.wersja+' · '+w.data:'';if(document.activeElement!=$('paRepo'))$('paRepo').value=g.repo;$('paGitStrona').href='https://github.com/'+g.repo+'/releases';
const p=$('paWynik');p.hidden=!r.stan||r.stan=='trwa';p.className=r.stan=='ok'?'':'uwaga';p.textContent=r.stan?r.tekst+' ('+kuData(r.kiedy)+')':'';
const s=$('paStare'),byl=s.value;s.replaceChildren(...d.kopie.map(k=>el('option',{value:k.id,textContent:(k.wersja||'nieznana wersja')+' · zapisana '+paData(k.id)})));if(!d.kopie.length)s.append(el('option',{value:'',textContent:'Nie ma jeszcze żadnej poprzedniej wersji'}));else if(d.kopie.some(k=>k.id==byl))s.value=byl;s.disabled=$('paCofnij').disabled=!d.kopie.length;
if(r.stan=='trwa'&&r.nr&&!paStan)paPostep(r.nr)}
async function paOdswiez(){paRysuj(await api('aktualizacja'))}

// Jedyne miejsce, ktore zmienia stan okna. o: tytul, tresc, guziki, haslo (pokaz pole), wyslij (Enter), wyjscie (Esc i tlo), blokada.
function paUstaw(stan,o={}){if(!PA_PRZEJSCIA[paStan].includes(stan))throw Error('Niedozwolone przejście okna: '+paStan+' > '+stan);
paStan=stan;const okno=$('paOkno');$('paHaslo').value='';$('paOkBlad').textContent='';if(!stan){paBlokada=false;okno.close();return}
paBlokada=!!o.blokada;paWyjscie=o.wyjscie||(()=>paUstaw(''));$('paOkTytul').textContent=o.tytul;$('paProcent').hidden=true;$('paOkTresc').replaceChildren(...o.tresc);$('paOkH').hidden=!o.haslo;$('paHaslo').required=!!o.haslo;$('paOkGuziki').replaceChildren(...(o.guziki||[]));$('paOkF').onsubmit=e=>{e.preventDefault();if(o.wyslij)o.wyslij()};
if(!okno.open)okno.showModal();const cel=o.haslo?$('paHaslo'):$('paOkGuziki').lastElementChild;if(cel)cel.focus()}
$('paOkno').addEventListener('cancel',e=>{e.preventDefault();if(!paBlokada)paWyjscie()});
$('paOkno').addEventListener('close',()=>{if(!paStan||$('paOkno').open)return;if(paBlokada)$('paOkno').showModal();else paWyjscie()}); // drugi Esc zamyka okno w Chrome mimo cancel
$('paOkno').addEventListener('mousedown',e=>{if(e.target==$('paOkno')&&!paBlokada){const r=$('paOkno').getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)paWyjscie()}});

function paPasek(klasa){const i=el('i'),p=el('div',{className:'paPasek '+klasa},i);p.setAttribute('role','progressbar');p.setAttribute('aria-label','Postęp aktualizacji');p.setAttribute('aria-valuemin',0);p.setAttribute('aria-valuemax',100);return p}
function paKrok(li,stan){const znak={czeka:['☐','Czeka'],trwa:['▶','W toku'],gotowe:['✓','Gotowe'],blad:['✕','Błąd']}[stan];if(li.className==stan)return;li.className=stan;li.firstChild.textContent=znak[0];li.lastChild.textContent=znak[1]}
const paKroki=l=>el('ul',{className:'paKroki'},...l.map(t=>{const b=el('b');b.setAttribute('aria-hidden','true');const li=el('li',{},b,el('span',{textContent:t}),el('small'));paKrok(li,'czeka');return li}));
const paWersje=(a,b)=>el('p',{className:'paWersje'},el('span',{textContent:a||'?'}),'→',el('span',{textContent:b||'?'}));
const paTekstLogu=()=>paLinie.map(x=>new Date(x.t*1000).toLocaleTimeString('pl')+'  '+x.tekst).join('\n');
const paSzczegoly=()=>el('details',{},el('summary',{textContent:'Szczegóły i log'}),el('pre',{id:'paLog',tabIndex:0,textContent:paTekstLogu()}));

// 1. Sprawdzanie GitHuba. Anuluj przerywa czekanie; samo sprawdzanie niczego nie zmienia.
async function paSprawdz(){const kroki=paKroki(['Łączenie z GitHubem','Pobieranie informacji o wydaniu','Sprawdzanie wersji']),stop=new AbortController(),repo=$('paRepo').value;paPonow=paSprawdz;paLinie=[{t:Date.now()/1000,tekst:'Sprawdzam repozytorium '+repo}];
const koniec=()=>{stop.abort();paUstaw('')};paUstaw('sprawdza',{tytul:'Sprawdzanie aktualizacji',tresc:[paPasek('szuka'),kroki],guziki:[paB('Anuluj',koniec)],wyjscie:koniec});
const etap=n=>[...kroki.children].forEach((li,i)=>paKrok(li,i<n?'gotowe':i==n?'trwa':'czeka'));etap(0);let trwa=true;
(async()=>{while(trwa){await paCzekaj(300);const d=trwa&&await fetch('/api/aktualizacja',{cache:'no-store'}).then(r=>r.json()).catch(()=>null);if(trwa&&d&&d.github)etap(Math.max(0,['laczenie','pobieranie','wersja'].indexOf(d.github.etap)))}})();
try{const d=(await api('aktualizacja-github',{repo},stop.signal)).ok;trwa=false;if(stop.signal.aborted)return;paRysuj(d);d.github.nowsza?paNowa():paUstaw('aktualna',{tytul:'Masz najnowszą wersję',tresc:[paP('Zainstalowana wersja: '+d.wersja),paP('Ostatnie wydanie na GitHubie: '+d.github.wydanie.wersja+' · '+d.github.wydanie.data)],guziki:[paB('Zamknij',()=>paUstaw(''),'glowny')]})}
catch(e){trwa=false;if(stop.signal.aborted)return;paOdswiez().catch(()=>{});paBlad(e.message)}}

// 2. Jest nowa wersja.
function paNowa(){const w=paD.github.wydanie;paPonow=paSprawdz;paUstaw('nowa',{tytul:'Dostępna nowa wersja '+w.wersja,tresc:[paWersje(paD.wersja,w.wersja),paP('Rozmiar: '+kuBajty(w.rozmiar)+' · Wydana: '+w.data),el('h3',{textContent:'Co nowego'}),el('ul',{className:'paOpis'},...paZmiany(w).map(x=>el('li',{textContent:x})))],haslo:true,...paStart('Zainstaluj teraz','Później','aktualizacja-start',{wersja:w.wersja},paNowa)})}

// 3. Plik z komputera: serwer sprawdza paczke, a dopiero potem mozna ja zainstalowac.
function paWybrany(f){if(!f)return;const zle=!/\.(zip|tar\.gz|tgz)$/i.test(f.name)?'Wybierz plik .zip albo .tar.gz.':f.size>1e7?'Paczka ma ponad 10 MB, więc to nie jest sam kod panelu.':'',p=$('paPlikNazwa');paPlik=zle?null:f;p.hidden=false;p.className=zle?'uwaga':'';p.textContent=zle||f.name+' · '+kuBajty(f.size);$('paZPliku').disabled=!!zle}
async function paZPliku(){const f=paPlik;paPonow=()=>{paUstaw('');akcja($('paZPliku'),paZPliku)};paLinie=[{t:Date.now()/1000,tekst:'Sprawdzam plik '+f.name}];let r;try{r=(await api('aktualizacja-sprawdz',{tresc:await kuB64(f)})).ok}catch(e){return paBlad(e.message)}paPodglad(f,r)}
function paPodglad(f,r){const ile=r.zmienione.length+r.dodane.length,t=[paP(f.name+' · '+kuBajty(f.size),'nazwa'),paWersje(r.obecna,r.wersja)];
if(!ile)return paUstaw('plik',{tytul:'Nie ma czego instalować',tresc:[...t,paP('Ta paczka niczym się nie różni od obecnego panelu.')],guziki:[paB('Zamknij',()=>paUstaw(''),'glowny')]});
t.push(paP('✓ Plik jest poprawną paczką BAKAJ.'),paP('Zmienione pliki: '+r.zmienione.length+' · Nowe: '+r.dodane.length+' · Usunięte: '+r.usuniete.length),el('details',{},el('summary',{textContent:'Lista plików'}),el('p',{className:'paOpis',textContent:[...r.zmienione,...r.dodane].join(', ')})));
if(r.starsza)t.push(paP('Uwaga: ta paczka jest starsza od obecnego panelu.','uwaga'));if(r.admin.length)t.push(paAdmin(r.admin));t.push(paP('Instaluj tylko paczki, którym ufasz, bo to program z dostępem do Twoich danych.'));
paUstaw('plik',{tytul:r.starsza?'Zainstalować starszą wersję?':'Zaktualizować z pliku?',tresc:t,haslo:true,...paStart('Aktualizuj','Anuluj','aktualizacja-wgraj',{id:r.id},()=>paPodglad(f,r))})}
const paAdmin=l=>paP('Część z prawami administratora też się zmieniła: '+l.join(', ')+'. Panel pokaże polecenie do Terminala na stronie, której to dotyczy.');

// 6. Powrot do poprzedniej wersji.
function paCofnij(){const k=paD.kopie.find(x=>x.id==$('paStare').value);if(!k)return;paPonow=()=>{paUstaw('');paCofnij()};paUstaw('cofanie',{tytul:'Przywrócić poprzednią wersję?',tresc:[paWersje(paD.wersja,k.wersja),paP('Zapisana '+paData(k.id)),paP('⚠ Znikną funkcje dodane po tej wersji. Ustawienia zostaną, a obecna wersja zapisze się na liście, więc możesz do niej wrócić.','uwaga')],haslo:true,...paStart('Przywróć','Anuluj','aktualizacja-wgraj',{kopia:k.id},paCofnij)})}

// Przyciski okna z haslem. Gdy panel jest zajety, najpierw pokazuje powod (paWolne w ustawienia-system-i-kopia.js), a potem wraca do tego okna.
function paStart(tak,nie,adres,dane,wroc){const g=el('button',{type:'submit',className:'glowny',textContent:tak}),n=paB(nie,()=>paUstaw(''));
return{guziki:[n,g],wyslij:async()=>{const haslo=$('paHaslo').value;$('paOkBlad').textContent='';g.disabled=n.disabled=paBlokada=true;
try{if((await api('zajety')).powod){paUstaw('');return await paWolne(wroc)}const r=(await api(adres,{...dane,haslo})).ok;paPostep(r.nr)}catch(e){if(paStan)$('paOkBlad').textContent=e.message;else powiedz(e.message,true);$('paHaslo').value='';$('paHaslo').focus()}finally{g.disabled=n.disabled=false;if(paStan!='postep')paBlokada=false}}}}

// 4. Postep. nr odroznia te aktualizacje od wyniku poprzedniej.
async function paPostep(nr){if(paPetla==nr)return;paPetla=nr;const pasek=paPasek('trwa'),opis=paP(''),bajty=paP(''),szcz=paSzczegoly(),stop=paB('Anuluj',async()=>{stop.disabled=true;try{powiedz((await api('aktualizacja-anuluj',{})).ok);anul=true}catch(e){$('paOkBlad').textContent=e.message}});let anul=false,ost=null,kroki=null,lista=[],max=0,tempo=null;opis.setAttribute('role','status');stop.hidden=true;
paUstaw('postep',{tytul:'Aktualizacja w toku',tresc:[pasek,opis,bajty,paP('Nie wyłączaj Raspberry Pi. Panel na chwilę przestanie odpowiadać.'),szcz],guziki:[stop],blokada:true});paLinie=[];
const pokaz=w=>{if(!kroki){lista=PA_ZRODLA[w.zrodlo]||PA_ZRODLA.kopia;kroki=paKroki(lista.map(k=>PA_KROKI[k][0]));bajty.after(kroki);$('paOkTytul').textContent=(w.zrodlo=='kopia'?'Przywracanie wersji ':'Aktualizacja do wersji ')+w.na}
const n=Math.max(0,lista.indexOf(w.krok)),suma=lista.reduce((a,k)=>a+PA_KROKI[k][1],0),ok=w.stan=='ok',p=ok?100:Math.floor(100*(lista.slice(0,n).reduce((a,k)=>a+PA_KROKI[k][1],0)+PA_KROKI[lista[n]][1]*(w.ulamek||0))/suma);max=Math.max(max,p);
[...kroki.children].forEach((li,i)=>paKrok(li,ok||i<n?'gotowe':i>n?'czeka':w.stan=='trwa'?'trwa':'blad'));pasek.firstChild.style.width=max+'%';pasek.setAttribute('aria-valuenow',max);$('paProcent').hidden=false;$('paProcent').textContent=max+'%';
if(opis.textContent!=w.tekst)opis.textContent=w.tekst;stop.hidden=!w.anuluj;const pob=w.krok=='pobieranie'&&w.razem,teraz=Date.now();if(pob){if(!tempo)tempo=[teraz,w.pobrano];const s=(teraz-tempo[0])/1000;bajty.textContent=kuBajty(w.pobrano)+' / '+kuBajty(w.razem)+(s>.5?' · '+predkosc((w.pobrano-tempo[1])/s):'')}bajty.hidden=!pob;
paLinie=w.log||[];const l=szcz.lastChild,naDole=l.scrollHeight-l.scrollTop-l.clientHeight<30;l.textContent=paTekstLogu();if(naDole)l.scrollTop=l.scrollHeight};
const od=Date.now();let widziane=Date.now(),brak=0;
try{for(;;){let r=null,d=null;try{r=await fetch('/api/aktualizacja',{cache:'no-store'});if(r.ok)d=await r.json()}catch(e){}
if(r&&r.status==401&&Date.now()-od>25000)return location.reload(); // nowa wersja prosi o ponowne logowanie; wynik czeka na stronie
if(d&&d.wynik){const w=d.wynik;widziane=Date.now();if(w.nr!=nr){if(anul){paUstaw('');return}if(++brak>4)return paBlad('Panel nie zna wyniku tej aktualizacji. Odśwież stronę i sprawdź numer wersji.')}
else{brak=0;ost=w;pokaz(w);if(w.stan=='ok')return paSukces(w);if(w.stan!='trwa')return paBlad(w.tekst)}}
else if(ost&&['wgrywanie','restart'].includes(ost.krok)&&Date.now()-widziane<240000)pokaz({...ost,krok:'restart',ulamek:null,tekst:'Panel uruchamia się ponownie…'});
else if(Date.now()-widziane>240000)return paBlad('Panel nie odpowiada od 4 minut. Sprawdź, czy Raspberry Pi działa, i odśwież stronę.');
await paCzekaj(600)}}finally{paPetla=''}}

// 5. Koniec: sukces albo blad.
function paSukces(w){const dalej=()=>location.reload(),t=[paWersje(w.z,w.na),paP(w.tekst)];if((w.admin||[]).length)t.push(paAdmin(w.admin));t.push(paSzczegoly());paUstaw('sukces',{tytul:w.zrodlo=='kopia'?'Przywrócono wersję '+w.na:'Zaktualizowano do wersji '+w.na,tresc:t,guziki:[paB('Odśwież stronę',dalej,'glowny')],wyjscie:dalej})}
function paBlad(tekst){if(!paLinie.some(x=>x.tekst==tekst))paLinie=[...paLinie,{t:Date.now()/1000,tekst}];
const kopiuj=paB('Kopiuj log',async()=>{const t='BAKAJ '+(paD?paD.wersja:'')+'\n'+paTekstLogu();try{await navigator.clipboard.writeText(t);kopiuj.textContent='Skopiowano'}catch(e){const z=getSelection(),r=document.createRange(),l=$('paLog');l.parentNode.open=true;r.selectNodeContents(l);z.removeAllRanges();z.addRange(r);$('paOkBlad').textContent='Zaznaczono log. Skopiuj go skrótem Ctrl+C.'}});
const l=[kopiuj];if(paPonow)l.push(paB('Spróbuj ponownie',()=>paPonow()));l.push(paB('Zamknij',()=>{paUstaw('');paOdswiez().catch(()=>{})},'glowny'));
paUstaw('blad',{tytul:'Nie udało się',tresc:[paP(tekst,'uwaga'),paSzczegoly()],guziki:l})}

$('paGitSprawdz').onclick=paSprawdz;$('paCofnij').onclick=paCofnij;$('paWybierz').onclick=()=>$('paPlik').click();$('paZPliku').onclick=e=>akcja(e.currentTarget,paZPliku);
$('paRepo').onkeydown=e=>{if(e.key=='Enter')paSprawdz()};
$('paPlik').onchange=()=>{const f=$('paPlik').files[0];$('paPlik').value='';paWybrany(f)};
for(const n of['dragenter','dragover'])$('paStrefa').addEventListener(n,e=>{e.preventDefault();$('paStrefa').classList.add('nad')});
$('paStrefa').addEventListener('dragleave',e=>{if(!$('paStrefa').contains(e.relatedTarget))$('paStrefa').classList.remove('nad')});
$('paStrefa').addEventListener('drop',e=>{e.preventDefault();$('paStrefa').classList.remove('nad');paWybrany(e.dataTransfer.files[0])});
$('paPobierz').onclick=e=>akcja(e.currentTarget,async()=>{await kuZapiszPlik('panel-paczka',{},'bakaj-'+(paD&&paD.wersja||'kod')+'.tar.gz','Nie udało się przygotować paczki.');powiedz('Pobrano obecną wersję panelu.')});
