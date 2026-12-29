const MIES=['styczeń','luty','marzec','kwiecień','maj','czerwiec','lipiec','sierpień','wrzesień','październik','listopad','grudzień'],kiDzien=d=>!d?'Brak daty':new Date(d+'T12:00').toLocaleDateString('pl',{day:'numeric',month:'long',year:'numeric'});
let kiDane=null,kiR=new Date().getFullYear(),kiM=new Date().getMonth()+1,kiNr=0,kiFilmNr=0;
function kiPlakat(f){const brak=()=>el('span',{className:'obraz'},ikona('film'));if(!/^[A-Za-z0-9]+\.jpg$/.test(f.plakat))return brak();const i=el('img',{className:'obraz',loading:'lazy',alt:'',src:'/api/plakat/tmdb-'+f.plakat});i.onerror=()=>i.replaceWith(brak());return i}
function kiTrailer(f){
 const b=el('button',{type:'button',textContent:'▶ Zwiastun',title:'Zwiastun filmu „'+f.tytul+'” w nowej karcie',style:'display:block;width:100%;margin:5px 0;color:var(--neon)'});
 b.setAttribute('aria-label','Zwiastun filmu '+f.tytul);
 b.onclick=async()=>{
  const tab=window.open('about:blank','_blank');
  if(tab){tab.opener=null;tab.document.title='Zwiastun';tab.document.body.textContent='Szukam zwiastuna filmu „'+f.tytul+'”…'}
  b.disabled=true;
  const query=[f.tytul,f.oryginal,(f.data||'').slice(0,4),'zwiastun PL'].filter(Boolean).join(' ');
  let url='https://www.youtube.com/results?search_query='+encodeURIComponent(query);
  try{
   const data=(await api('kino-film',{id:f.id})).ok;
   if(/^[a-zA-Z0-9_-]{11}$/.test(data.zwiastun||''))url='https://www.youtube.com/watch?v='+data.zwiastun
  }catch(e){powiedz('Nie udało się pobrać zwiastuna. Otwieram wyszukiwanie YouTube.')}
  b.disabled=false;
  if(!tab)location.assign(url);else if(!tab.closed)tab.location.replace(url)
 };
 return b
}
function kiKarta(f){const z=el('span',{className:'odznaki'});if(f.data>kiDane.dzis)z.append(el('b',{className:'wkrotce',textContent:'Wkrótce'}));if(f.ocena)z.append(el('b',{title:'Ocena w TMDB',textContent:'★ '+f.ocena.toLocaleString('pl')}));
const b=el('button',{type:'button',className:'plakat'},kiPlakat(f),el('span',{className:'nazwa',textContent:f.tytul}),el('small',{textContent:kiDzien(f.data)}),z);b.onclick=()=>kiOtworz(f);return el('div',{className:'kiKarta'},b,...kiZnaki(f),...exBadge(f),kiTrailer(f),el('div',{className:'kiAkcje'},...kiPrzyciski(f,true)))}
function kiUloz(l){const T=(a,b)=>a.tytul.localeCompare(b.tytul,'pl',{numeric:true});return[...l].sort({popularne:(a,b)=>b.popularnosc-a.popularnosc,data:(a,b)=>a.data.localeCompare(b.data)||T(a,b),ocena:(a,b)=>(b.ocena||0)-(a.ocena||0)||T(a,b),tytul:T}[$('kiKolej').value])}
function kiGrupa(n,o,l){return l.length?[el('h2',{textContent:n}),el('p',{},el('small',{textContent:o})),el('div',{className:'kiSiatka'},...l.map(kiKarta))]:[]}
function kiPasek(){const t=new Date(),r=t.getFullYear(),od=kiDane?kiDane.od_roku:1990,d=kiDane?kiDane.do_roku:r+2;if($('kiRok').options.length!=d-od+1)$('kiRok').replaceChildren(...Array.from({length:d-od+1},(_,i)=>el('option',{value:d-i,textContent:d-i})));$('kiRok').value=kiR;
if(!$('kiMies').options.length)$('kiMies').replaceChildren(...MIES.map((n,i)=>el('option',{value:i+1,textContent:n[0].toUpperCase()+n.slice(1)})));$('kiMies').value=kiM;$('kiWstecz').disabled=kiR==od&&kiM==1;$('kiDalej').disabled=kiR==d&&kiM==12}
const genres={
 'Wszystkie gatunki':[], 'Bajki i filmy familijne':['animac','familijn','dla dzieci','bajk'], 'Animacje':['animac'], 'Horrory':['horror'], 'Sensacyjne':['sensac','thriller','akcj','krymin'], 'Akcja':['akcj'], 'Dramaty':['dramat'], 'Komedie':['komedi'], 'Komedie romantyczne':['komedi','romans|romant'], 'Romanse':['romans','romant'], 'Thrillery':['thriller'], 'Kryminały':['krymin'], 'Przygodowe':['przygod'], 'Fantasy':['fantasy'], 'Science fiction':['sci-fi','science fiction','fantastycznonauk'], 'Dokumentalne':['dokument'], 'Historyczne':['historycz'], 'Muzyczne':['muzycz'], 'Wojenne':['wojenn'], 'Tajemnica':['tajemnic'], 'Westerny':['western']};
const genreSel=$('filmGenre'),rangeSel=$('filmMonths');
for(const k of Object.keys(genres))genreSel.add(new Option(k,k));
for(let i=1;i<=12;i++)rangeSel.add(new Option(i===1?'Wybrany miesiąc':i+(i<5?' miesiące wstecz':' miesięcy wstecz'),i));
function matchGenre(f,k){
 const g=(f.gatunki||[]).join(' ').toLowerCase(),a=genres[k];
 const test=t=>new RegExp(t).test(g);
 return !a.length||(k==='Komedie romantyczne'?a.every(test):a.some(test))
}
function filmPeriod(r,m,n){
 return Array.from({length:n},(_,i)=>new Date(r,m-1-i,1)).map(x=>({rok:x.getFullYear(),miesiac:x.getMonth()+1})).filter(x=>x.rok>=(kiDane?.od_roku||1990))
}
genreSel.onchange=()=>kiDane&&kiRysuj();
rangeSel.onchange=()=>kino();
function kiRysuj(){
 const d=kiDane,groups=d.groups||[d],label=x=>MIES[x.miesiac-1]+' '+x.rok;
 const all=groups.flatMap(x=>kiUloz(x.filmy.filter(f=>f.stan!=='ignoruj'&&matchGenre(f,genreSel.value)&&kiPasuje(f))).map(f=>({x,f}))),total=all.length;
 const page=naStrone('kino',all,[kiR,kiM,rangeSel.value,genreSel.value,$('kiFiltr').value,$('kiKolej').value].join('|'),kiRysuj);
 const l=groups.flatMap(x=>kiGrupa(label(x),'',page.filter(p=>p.x===x).map(p=>p.f)));
 $('rangeDesc').textContent=genreSel.value.startsWith('Bajki')?'Animacje i filmy familijne według TMDB, bez weryfikacji wieku.':genreSel.value==='Sensacyjne'?'Akcja, thrillery i kryminały.':'';
 $('kiIle').textContent=label(groups[groups.length-1])+(groups.length>1?' – '+label(groups[0]):'')+' · filmów: '+total+kiStanD+(groups.some(x=>x.stare)?' · część danych z pamięci podręcznej':'')+(d.partial||'');
 $('kiLista').replaceChildren(...(l.length?l:[el('p',{textContent:'Brak filmów dla wybranych filtrów.'})]))
}
let kiDost={},kiPlat=[],kiStanD='',kiWszystkieP=false;
const kiBez=g=>g?[...new Set([...g.abonament.filter(n=>kiPlat.includes(n)),...(g.darmowe||[])])]:[],kiOgladaj=f=>'https://www.themoviedb.org/'+(f.id<0?'tv/':'movie/')+Math.abs(f.id)+'/watch?locale=PL';
function kiPasuje(f){const w=$('kiFiltr').value,x=kiDost[f.id]||{},bez=f.mam||(x.zrodla||[]).length||kiBez(x.gdzie).length;if(w.startsWith("ex"))return exData[f.id]?.[0]===Number(w[2]);return!w||bez||(w=='dom'&&x.gdzie&&x.gdzie.etap>1)}
$('kiChooseServices').onclick=()=>document.querySelector('#kiWidoki [data-w="zrodla"]').click();
function kiZnaki(f){
 const x=kiDost[f.id]||{},g=x.gdzie,l=[];
 const badge=(k,t)=>l.push(el('span',{className:'kiDost '+k,textContent:t}));
 const link=(k,t,h=kiOgladaj(f))=>l.push(el('a',{className:'kiDost '+k,href:h,target:'_blank',rel:'noopener noreferrer',textContent:'▶ '+t}));
 if(f.mam)badge('bez','✓ W Twojej bibliotece Jellyfin');
 for(const z of x.zrodla||[])link('wlasne',z.nazwa,z.url);
 if(!g){
  badge('',f.loading||(kiBusy&&kiW==="miesiace")?'Sprawdzam platformy…':'Brak danych o platformach');
  return l
 }
 const all=[...new Set(g.abonament||[])],mine=all.filter(n=>subscribed(n)&&!(g.darmowe||[]).includes(n)),free=[...new Set(g.darmowe||[])];
 if(mine.length)link('bez','W Twoim abonamencie: '+mine.join(', '));
 if(free.length)link('bez','Bezpłatnie: '+free.join(', '));
 if(!mine.length&&!free.length){
  if(all.length&&kiW==='vod')link('abo','W katalogu: '+all.join(', '));
  else if(g.sklep?.length)link('sklep','Zakup lub wypożyczenie: '+g.sklep.join(', '));
  else if(g.polska)link('sklep',g.polska[2]==='plyta'?'Na płycie':'Wydany cyfrowo');
  else if(!all.length&&!l.length)badge('', 'Brak ofert streamingu w Polsce')
 }
 return l
}
let kiBusy=false;
async function kiPobierzDost(nr,x){kiStanD=' · sprawdzam dostępność…';kiRysuj();try{const d=(await api('kino-dostep',x)).ok;if(nr!=kiNr)return;Object.assign(kiDost,d.filmy);kiPlat=d.platformy;kiStanD=(d.brakuje?' · bez danych o dostępności: '+d.brakuje:'')+(d.bledy.length?' · '+d.bledy.join(' · '):'')}catch(e){if(nr!=kiNr)return;kiStanD=' · '+e.message}if(kiW=='miesiace')kiRysuj()}
async function kiZrodla(){const d=(await api('kino-zrodla',{})).ok;if(kiW!='zrodla')return;kiPlat=d.platformy;const widac=d.wszystkie.filter((n,i)=>kiWszystkieP||i<18||d.platformy.includes(n)),zap=async()=>{const wid=[...document.querySelectorAll('#kiPlatformy input')],p=[...d.platformy.filter(n=>!widac.includes(n)),...wid.filter(i=>i.checked).map(i=>i.value)];await api('kino-platformy',{platformy:p,archiwum:$('kiArch').checked});kiPlat=d.platformy=p;powiedz('Zapisano.')},blad=e=>{powiedz(e.message,true);kiZrodla().catch(()=>{})};
const pol=(v,n,c)=>{const i=el('input',{type:'checkbox',value:v,checked:c});i.onchange=()=>zap().catch(blad);return el('label',{className:'pole'},i,el('span',{textContent:n}))},wiecej=el('button',{type:'button',textContent:kiWszystkieP?'Pokaż mniej':'Pokaż wszystkie ('+d.wszystkie.length+')'}),arch=pol('','Szukaj też w Internet Archive',d.archiwum);wiecej.onclick=()=>{kiWszystkieP=!kiWszystkieP;akcja(wiecej,kiZrodla)};arch.firstChild.id='kiArch';
$('kiZr').replaceChildren(el('section',{},el('h2',{textContent:'Moje platformy'}),el('p',{textContent:'Zaznacz to, co opłacasz. Filmy z tych platform dostaną przy plakacie zielony znak „Bez dopłaty”, a na telewizorze pomarańczowy. Zmiany zapisują się od razu.'}),d.wszystkie.length?el('div',{id:'kiPlatformy'},...widac.map(n=>pol(n,n,d.platformy.includes(n)))):el('p',{textContent:'TMDB teraz nie odpowiada, więc nie ma listy platform. Spróbuj za chwilę.'}),d.wszystkie.length>18?el('div',{className:'rzad'},wiecej):''),
el('section',{},el('h2',{textContent:'Internet Archive'}),arch,el('p',{},el('small',{textContent:'Internet Archive: tylko pełnometrażowe filmy z podaną wolną licencją lub z domeny publicznej. Przy nowych premierach prawie nigdy nic tam nie będzie.'}))))}
let kiW='miesiace',kiMojeNr=0;const kiKraj=(()=>{let n;try{n=new Intl.DisplayNames(['pl'],{type:'region'})}catch{}return k=>{try{return n.of(k)||k}catch{return k}}})();
function kiLiczby(i){$('kiMenu').textContent='nowe: '+i.nowe;$('kiMenu').hidden=!i.nowe}
function myOffers(g){
 if(!g)return {mine:[],free:[],rank:0};
 const free=[...new Set(g.darmowe||[])],mine=[...new Set(g.abonament||[])].filter(n=>subscribed(n)&&!free.includes(n));
 const rank=mine.length||free.length?3:g.sklep?.length||g.polska?2:g.zagranica?1:0;
 return {mine,free,rank}
}
function watchBadge(f){
 if(f.stan!=='chce')return '';
 if(f.mam)return odz('W Jellyfin','z');
 const g=f.gdzie;
 if(!g)return odz('Czeka na sprawdzenie','s');
 const {mine,free}=myOffers(g);
 if(mine.length)return odz('W Twoim abonamencie','z');
 if(free.length)return odz('Bezpłatnie','z');
 if(g.sklep?.length)return odz('Zakup lub wypożyczenie','p');
 return ''
}
function kiGdzie(g){if(!g)return'';const data=d=>(d[2]=='plyta'?'na płycie':'cyfrowo')+(d[1]=='PL'?' w Polsce':' za granicą ('+kiKraj(d[1])+')')+' od '+kiDzien(d[0]),l=[],{mine,free,rank}=myOffers(g);if(mine.length)l.push('W Twoim abonamencie: '+mine.join(', '));if(free.length)l.push('Bezpłatnie: '+free.join(', '));if(g.sklep.length)l.push('Do kupienia lub wypożyczenia: '+g.sklep.join(', '));if(rank<3&&g.polska)l.push('Wydany '+data(g.polska));if(rank==1)l.push('Wydany '+data(g.zagranica));if(!g.etap)l.push('Jeszcze niedostępny');if(g.plan)l.push('Zapowiedziany '+data(g.plan));return l.join('. ')}
async function kiOznacz(f,stan){const usun=kiW=='chce'&&!stan,powiadom=usun&&(await api('notify-settings',{}).catch(()=>({ok:{}}))).ok['notify:'+f.id];const r=(await api('kino-oznacz',{id:f.id,stan})).ok;f.stan=stan;for(const h of [...hitRows,...vodRows])if(h.id===f.id)h.stan=stan;paintHits();if(kiDane)for(const x of[...kiDane.filmy,...kiDane.poprzednie])if(x.id==f.id)x.stan=stan;kiLiczby(r);if(kiW=='miesiace'){if(kiDane)kiRysuj()}else if(kiW=='chce')await zyRysuj();
if($('kiOkno').open)$('kiPrzyciski').replaceChildren(...kiPrzyciski(f));if(usun)return zyCofnij(f,powiadom);powiedz(stan=='chce'?'Obserwujesz „'+f.tytul+'”. '+(r.film&&kiGdzie(r.film)?kiGdzie(r.film)+'.':'Panel da znać, gdy będzie można go obejrzeć w domu.'):stan?'Film „'+f.tytul+'” jest ignorowany i znika z listy. Wróci, gdy wyszukasz tytuł i dodasz go do listy życzeń.':'Usunięto oznaczenie „'+f.tytul+'”.')}
function kiPrzyciski(f,krotko){return[['chce','Lista życzeń'],['ignoruj','Ignoruj']].map(([s,n])=>{const na=f.stan==s,b=el('button',{type:'button',title:na?'Kliknij, żeby cofnąć':s=='chce'?'Dodaj do listy życzeń':n,textContent:s=='ignoruj'&&krotko?'✕':(na?'✓ ':'')+n});b.setAttribute('aria-label',n+': '+f.tytul);b.setAttribute('aria-pressed',na);b.onclick=()=>akcja(b,()=>kiOznacz(f,na?'':s));return b})}
function kiWidok(w){kiW=w;document.querySelectorAll('#kiWidoki button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.w==w));$('kiMiesiace').hidden=w!='miesiace';$('vodPanel').hidden=w!=='vod';$('kiZr').hidden=w!='zrodla';szukOpis()}
