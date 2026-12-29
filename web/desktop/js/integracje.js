// ---------- integracje: pasek na gorze strony i Ustawienia -> Integracje (API) ----------
// [id, nazwa, do czego sluzy, gdzie sie to ustawia, czy panel bez tego nie dziala]; stan podaje serwer (integracje.py)
const IG=[['qbittorrent','qBittorrent','Pobieranie filmów i logowanie do panelu.','#ustawienia/api/qbittorrent',true],
['jellyfin','Jellyfin','Odtwarzanie na telewizorze, ulubione i wznawianie filmów.','#ustawienia/api/jellyfin',true],
['tmdb','TMDB','Plakaty, opisy, premiery, polskie nazwy i platformy.','#ustawienia/api/tmdb',true],
['ex','Ex-Torrenty','Szukanie wydań filmów i seriali z listy życzeń.','#ustawienia/api/ex',true],
['omdb','OMDb','Oceny z IMDb, Rotten Tomatoes i Metacritic.','#ustawienia/api/omdb'],
['motn','Streaming Availability','Linki prosto do filmu na platformie.','#ustawienia/api/motn'],
['wikidata','Wikidata','Link do Filmwebu przy filmie.','#ustawienia/api/wikidata'],
['wtyczki','Smart plugi Shelly','Pobór prądu i automatyczny restart urządzeń.','#ustawienia/wtyczki/wtyczki']];
const IG_STAN={ok:['Działa','z'],brak:['Nieskonfigurowane','c'],blad:['Nie działa','c'],czeka:['Sprawdzam…','s']};
// Dokladne kroki dla rzeczy, ktorych nie da sie zrobic za uzytkownika: [kroki, [[napis, adres]]]
const IG_INSTR={
qbittorrent:[['Nic nie trzeba wpisywać. Panel używa loginu i hasła, którymi logujesz się do BAKAJ.','Gdy świeci się na czerwono, otwórz qBittorrent i sprawdź, czy strona się wczytuje.','Hasło zmienisz w qBittorrencie: Narzędzia → Opcje → Interfejs WWW → Uwierzytelnianie. Potem zaloguj się do BAKAJ nowym hasłem.']],
jellyfin:[['Kliknij „Połącz z Jellyfinem”. Pojawi się tu sześcioznakowy kod.','Kliknij „Otwórz Quick Connect w Jellyfinie” i zaloguj się na konto, z którego telewizor ma odtwarzać filmy.','Wpisz kod i zatwierdź. Panel sam zauważy zgodę i zapisze połączenie, nie trzeba nic kopiować.','Jeśli Jellyfin nie zna Quick Connect, włącz go jako administrator: Kokpit → Ogólne → „Włącz Quick Connect na tym serwerze”.']],
tmdb:[['Załóż darmowe konto w TMDB i zaloguj się. Najlepiej na komputerze, bo formularz źle działa na telefonie.','Otwórz stronę klucza API (przycisk poniżej), zaakceptuj warunki i wypełnij krótki formularz. Jako zastosowanie wybierz użytek osobisty.','Skopiuj „Klucz API” (API Key): 32 znaki. Nie kopiuj długiego tokenu odczytu, który zaczyna się od eyJ.','Wklej klucz w pole poniżej i kliknij „Sprawdź i zapisz”.'],[['Załóż konto TMDB','https://www.themoviedb.org/signup'],['Strona klucza API','https://www.themoviedb.org/settings/api']]],
omdb:[['Otwórz stronę OMDb przyciskiem poniżej i wybierz „FREE! (1,000 daily limit)”.','Wpisz swój adres e-mail i wyślij formularz.','Klucz przyjdzie mailem, zwykle w ciągu godziny. Jeśli w mailu jest też link aktywacyjny, kliknij go.','Wklej klucz w pole poniżej i kliknij „Sprawdź i włącz”.'],[['Zamów klucz OMDb','https://www.omdbapi.com/apikey.aspx']]],
motn:[['Załóż darmowe konto na stronie dla programistów Movie of the Night. Karta płatnicza nie jest potrzebna.','Na stronie głównej konta kliknij „Copy” obok klucza.','Poniżej zostaw wybór „Movie of the Night”, wklej klucz i kliknij „Sprawdź i włącz”.','Masz już klucz z serwisu RapidAPI? Wtedy wybierz „RapidAPI”.'],[['Załóż konto i weź klucz','https://developers.movieofthenight.com']]],
wikidata:[['Kliknij „Włącz”. Konto ani klucz nie są potrzebne.']]};
const IG_SAME=[['Open-Meteo','Pogoda na telewizorze'],['ipwho.is','Miejsce dla pogody'],['NBP','Kursy walut'],['CoinGecko','Kursy kryptowalut'],['GitHub','Nowe wersje Jellyfina i qBittorrenta'],['ipinfo.io','Nazwa dostawcy internetu'],['Cloudflare','Test prędkości internetu']];
const igBrak=s=>IG_STAN[s]==IG_STAN.brak;  // slowo „brak” w cudzyslowie tlumacz strony zamienilby na angielskie
let igDane=null,igZegar,igNr=0;
const igOpis=i=>IG.find(x=>x[0]==i),igStanN=x=>IG_STAN[x.stan][0];
function igRysuj(){if(!igDane)return;const l=igDane.integracje,w=l.filter(x=>x.pasek),ok=w.filter(x=>x.stan=='ok').length,zle=w.some(x=>igBrak(x.stan)||x.stan=='blad'),p=$('igPasek'),fok=p.contains(document.activeElement)?document.activeElement.dataset.i:null;
const link=(k,i,h,...d)=>{const a=el('a',{className:k,href:h},...d);a.dataset.i=i;a.onclick=()=>{if(location.hash==h)igPokaz()};return a};
p.replaceChildren(link('igNaglowek'+(zle?' zle':''),'','#ustawienia/api','Integracje',el('b',{textContent:ok+'/'+w.length})),...w.map(x=>{const[,n,,h]=igOpis(x.id),a=link('igZnak '+x.stan,x.id,h,el('i'),n);atr(a,{'aria-label':n+': '+igStanN(x),title:x.tekst||igStanN(x)});return a}));
if(fok!=null)p.querySelector('[data-i="'+fok+'"]')?.focus();
document.querySelectorAll('[data-ig-stan]').forEach(e=>{const x=l.find(x=>x.id==e.dataset.igStan),[t,k]=IG_STAN[x.stan];e.className='odz '+k;e.textContent=t});
document.querySelectorAll('[data-ig-tekst]').forEach(e=>{const x=l.find(x=>x.id==e.dataset.igTekst);e.textContent=x.tekst;e.className=x.stan=='blad'?'uwaga':''});
document.querySelectorAll('[data-ig-pasek]').forEach(e=>e.checked=l.find(x=>x.id==e.dataset.igPasek).pasek)}
async function igStan(){clearTimeout(igZegar);if(TV||$('panel').hidden)return;const nr=++igNr,d=await api('integracje');if(nr!=igNr)return;igDane=d;igRysuj();pwSprawdz();if(d.trwa||d.integracje.some(x=>x.stan=='czeka'))igZegar=setTimeout(()=>igStan().catch(()=>{}),1500)}
odpytuj(20000,()=>ekran()=='komputer',()=>igStan().catch(()=>{}));
function igLinki(l){return l?el('div',{className:'rzad'},...l.map(([n,h])=>el('a',{className:'igLink',href:h,target:'_blank',rel:'noreferrer noopener',textContent:n+' ↗'}))):''}
function igInstrukcja(i){const[kroki,linki]=IG_INSTR[i],x=igDane&&igDane.integracje.find(x=>x.id==i);return el('details',{className:'igInstr',open:!!x&&x.stan!='ok'&&x.stan!='czeka'},el('summary',{textContent:'Instrukcja krok po kroku'}),el('ol',{},...kroki.map(k=>el('li',{textContent:k}))),igLinki(linki))}
const igZnacznik=i=>{const e=el('span',{className:'odz s',textContent:'Sprawdzam…'});e.dataset.igStan=i;return e},igTekst=i=>{const e=el('small');e.dataset.igTekst=i;return e};
function igKarta(i,...tresc){const[,n,o]=igOpis(i);return el('section',{id:'ig-'+i},el('div',{className:'sglowa'},el('h2',{textContent:n}),igZnacznik(i)),el('p',{},o+' ',igTekst(i)),igInstrukcja(i),...tresc)}
function igPrzeglad(){const teraz=el('button',{type:'button',textContent:'Sprawdź teraz'});teraz.onclick=()=>akcja(teraz,async()=>{await api('integracje-sprawdz',{});await igStan();for(let n=0;n<25&&igDane.trwa;n++){await spij(800);await igStan()}powiedz('Sprawdzono integracje.')});
const kreator=el('button',{type:'button',textContent:'Kreator konfiguracji'});kreator.onclick=()=>pwOtworz();
const wiersz=([i,n,o,h,musi])=>{const c=el('input',{type:'checkbox'}),a=el('a',{className:'igLink',href:h,textContent:'Ustawienia'});c.dataset.igPasek=i;a.setAttribute('aria-label',n+': ustawienia');a.onclick=()=>{if(location.hash==h)igPokaz()};
c.onchange=async()=>{try{await api('integracje-pasek',{id:i,tak:c.checked})}catch(e){powiedz(e.message,true)}igStan().catch(()=>{})};
return el('div',{className:'igWiersz'},igZnacznik(i),el('div',{},el('b',{textContent:n}),musi?el('span',{className:'igMusi',textContent:'potrzebna'}):'',el('small',{textContent:o}),igTekst(i)),el('label',{className:'pole'},c,el('span',{textContent:'Na pasku'})),a)};
return el('section',{id:'igPrzeglad'},el('div',{className:'sglowa'},el('h2',{textContent:'Integracje'}),el('div',{className:'rzad'},kreator,teraz)),el('p',{textContent:'Wszystko, z czym łączy się BAKAJ. Integracje oznaczone jako potrzebne są niezbędne do działania panelu, reszta dodaje kolejne funkcje. Jeśli z czegoś nie korzystasz, odznacz „Na pasku”.'}),...IG.map(wiersz),
el('details',{className:'igInstr'},el('summary',{textContent:'Działa samo, bez konfiguracji'}),el('ul',{},...IG_SAME.map(([n,o])=>el('li',{},el('b',{textContent:n}),': ',o)))))}
function igJellyfin(){const b=el('button',{type:'button',className:'glowny',textContent:'Połącz z Jellyfinem'}),okno=el('div',{className:'igKod',hidden:true}),kod=el('output'),s=el('small',{role:'status'}),adres='http://'+location.hostname+':8096/web/#/quickconnect';let nr=0;
okno.append(el('span',{textContent:'Wpisz ten kod w Jellyfinie:'}),kod,el('a',{className:'igLink',href:adres,target:'_blank',rel:'noreferrer noopener',textContent:'Otwórz Quick Connect w Jellyfinie ↗'}),s);
b.onclick=async()=>{const n=++nr;b.disabled=true;try{for(;;){kod.textContent=(await api('jf-polacz',{})).ok.kod;okno.hidden=false;s.textContent='Czekam na zatwierdzenie kodu…';let x={};while(!x.polaczony&&!x.wygasl){await spij(3000);if(n!=nr||!b.isConnected||ktora()!='ustawienia'&&!b.closest('dialog'))return;x=(await api('jf-polacz-stan',{})).ok}
if(x.polaczony){okno.hidden=true;powiedz('Połączono z Jellyfinem.');return igStan()}}}catch(e){s.textContent='';okno.hidden=true;powiedz(e.message,true)}finally{b.disabled=false}};
return el('div',{},okno,el('div',{className:'sstopa'},el('small',{textContent:'BAKAJ nie poznaje hasła do Jellyfina. Zgodę cofniesz w Jellyfinie na liście urządzeń. Ponowne połączenie zmienia konto, z którego gra telewizor.'}),b))}
function igTmdb(){const k=el('input',{type:'password',autocomplete:'new-password',required:true,maxLength:300}),ok=el('button',{className:'glowny',textContent:'Sprawdź i zapisz'}),f=el('form',{autocomplete:'off'},el('label',{className:'sw'},el('b',{textContent:'Klucz API'}),k,el('small',{textContent:'Zostaje na Raspberry Pi i panel go już nie pokazuje.'})),el('div',{className:'sstopa'},el('small',{textContent:'Panel najpierw sprawdza klucz, a potem zastępuje nim poprzedni.'}),ok));
f.onsubmit=e=>{e.preventDefault();akcja(ok,async()=>{const r=await api('tmdb-klucz',{klucz:k.value});k.value='';await igStan();powiedz(r.ok)})};return f}
function igKarty(){const h=location.hostname;$('igKarty').replaceChildren(igPrzeglad(),igKarta('qbittorrent',igLinki([['Otwórz qBittorrent','http://'+h+':8080/']])),igKarta('jellyfin',igJellyfin()),igKarta('tmdb',igTmdb()));igRysuj()}
// Trzecia czesc adresu to integracja: przewin do niej i na chwile ja zaznacz.
let igPok=0;async function igPokaz(){const i=location.hash.split('/')[2]||location.hash.split('/')[1],nr=++igPok,x=IG.some(x=>x[0]==i)&&{ex:'exSettings',wtyczki:'wtLista'}[i]||'ig-'+i;if(!igOpis(i))return;
for(let n=0,byl=0;n<24&&byl<4;n++){await spij(byl?200:150);if(nr!=igPok)return;const e=$(x),c=e&&e.closest('section')||e;if(!c||!c.offsetParent)continue;c.scrollIntoView({block:'start'});if(!byl++){c.classList.add('igBlysk');setTimeout(()=>c.classList.remove('igBlysk'),2500)}const d=c.querySelector('details.igInstr');if(d&&byl==1&&igDane&&igDane.integracje.find(x=>x.id==i).stan!='ok')d.open=true}}
addEventListener('wheel',()=>igPok++,{passive:true});addEventListener('hashchange',()=>{if(!TV)igPokaz()});
