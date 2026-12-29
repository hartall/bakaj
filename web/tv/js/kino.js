// ---------- Szukaj filmow: 4 kafelki oraz ekrany Kina (kina), Platformy (vod) i Wedlug kategorii (kat) ----------
// Trzy ekrany maja wspolny widok #tvFi, a dane ida z kino.py: tv-lista, tv-portale, tv-krytycy.
let tvKw='',tvKwO='kina',tvF={k:''},tvFiNr=0,tvFiZ,tvFiO='',tvPor=null;const tvGen={};
const TV_GLOWNE=[[8,'Netflix'],[337,'Disney+'],[119,'Prime Video'],[1899,'HBO Max'],[1773,'SkyShowtime'],[15,'Hulu (USA)']],TV_GKOL=[28,10759,35,18,53,27,878,10765,16,10751,12,14,80,9648,10749,36,10752,10768,99,10402,37],
TV_OCENY=[[0,'Dowolna'],...[9,8,7,6,5].map(n=>[n,'★ '+n+'+'])],tvRokT=()=>new Date().getFullYear();
// Premiery: dane z premiery.py (tv-premiery). Miejsce to kino, telewizja, internet albo nazwa platformy.
const TV_PREM={kino:'W kinach',vod:'Online (VOD)',tv:'W telewizji'},tvPremG=g=>g[2].length?g[2].join(', '):TV_PREM[g[1]]||'',
tvPremD=(d,o)=>new Date(d+'T12:00').toLocaleDateString('pl',o||{weekday:'short',day:'numeric',month:'short'}),tvPremS=f=>f.sezon?f.sezon==1?'Nowy serial':'Sezon '+f.sezon:'',
tvPremDane=f=>f.gdzie_premiera.map(g=>[f.sezon?'Premiera sezonu':'Premiera',[kiDzien(g[0]),tvPremS(f),tvPremG(g)].filter(Boolean).join(' · ')]);
function tvPremKafel(f){const b=tvKinoKafel('f',f),[data,...reszta]=b.querySelectorAll('small');data.textContent=[tvPremD(f.premiera,f.sezon&&{day:'numeric',month:'short'}),tvPremS(f)].filter(Boolean).join(' · ');reszta.forEach(x=>x.remove());b.oceny=null;const g=[...new Set(f.gdzie_premiera.map(tvPremG))].join(', ');b.append(el('small',{className:'tvPg',textContent:g,title:g}));return b}
const tvKwB=()=>document.querySelector('#tvKw [data-kw="'+tvKwO+'"]')||$('tvKw').firstElementChild;
function tvKwPokaz(k){tvKw=tvStr=='wish'?'moje':k;if(tvKwO=='moje')tvKwO='kina';const n=tvStr=='kino';$('tvSzuk').hidden=!n||!!tvKw;$('tvLz').hidden=tvStr!='wish';$('tvFi').hidden=!n||!tvKw||tvKw=='moje';$('tvFi').className='f-'+tvKw;$('tvTresc').scrollTop=0}
function tvKwWroc(){if(tvStr=='wish'){tvMenuB().focus();return}tvFiNr++;clearTimeout(tvFiZ);tvKwPokaz('');tvKwB().focus()}
document.querySelectorAll('#tvKw button').forEach(b=>b.onclick=()=>tvKwOtworz(tvKwO=b.dataset.kw));
function tvKwOtworz(k){if(k=='moje')return tvIdz('wish');tvKwPokaz(k);tvFiOtworz(k)}
// Kazde wejscie zaczyna od nowa: bez zaznaczonych portali i filtrow.
function tvFiOtworz(k){tvF={k,typ:'movie',por:[],gat:0,rok:0,mies:0,ocena:0,pol:false,str:1};tvFiO='';for(const i in tvKr)if(tvKr[i]==null)delete tvKr[i];$('tvFs').replaceChildren();document.querySelectorAll('.tvFk').forEach(e=>e.scrollTop=0);tvFiFiltry();tvFiPocz().focus();tvFiGat();
if(k=='vod'&&!tvPor)tvPortale().catch(()=>{});if(k=='kina'||k=='prem')tvFiWczytaj(true);else tvFiPusto()}
const tvPortale=async()=>{if(!tvPor){tvPor=(await api('tv-portale',{})).ok.portale;for(const p of tvPor)tvLoga[p.name]=p.logo;if(tvF.k=='vod')tvFiFiltry()}return tvPor};
async function tvFiGat(){const t=tvF.typ;if(!tvGen[t]){try{const w=i=>(TV_GKOL.indexOf(i)+99)%99;tvGen[t]=(await api('vod-opcje',{type:t})).ok.genres.sort((a,b)=>w(a.id)-w(b.id))}catch{return}}tvFiFiltry()}
const tvGatN=g=>(TV_GAT[g.name]||[g.name])[0],tvFiPocz=()=>tvKw=='prem'?tvFiAkt('tvTy'):tvKw=='kat'?$('tvKa').firstElementChild:tvKw=='vod'?$('tvPl').querySelector('[aria-pressed=true]')||$('tvPl').firstElementChild:tvFiAkt('tvFg'),
tvFiAkt=id=>$(id).querySelector('[aria-pressed=true]')||$(id).firstElementChild,tvFiKarta=()=>tvFiO&&$('tvFs').querySelector('[data-tv="'+CSS.escape(tvFiO)+'"]')||$('tvFs').querySelector('.tvP');
// Ponowne OK na zaznaczonym filtrze prowadzi do wynikow.
const tvFiDo=()=>{const b=tvFiKarta()||(tvF.k=='vod'&&!tvF.por.length?$('tvPl').firstElementChild:null);if(b)tvFok(b)};
function tvFiUst(z){Object.assign(tvF,z,{str:1});tvFiFiltry();tvFiWczytaj()}
function tvPorB(id,n,klik,akt=tvF.por.includes(id)){const p=(tvPor||[]).find(p=>p.id==id),b=el('button',{type:'button'},p&&/^[A-Za-z0-9]+\.(png|jpg)$/.test(p.logo)?el('img',{src:'/api/plakat/tmdb-'+p.logo,alt:'',loading:'lazy'}):tvIk('M3 5h18v12H3zM8 21h8'),el('span',{textContent:n||p&&p.name||''}));b.dataset.tv='p'+id;b.setAttribute('aria-pressed',akt);b.onclick=klik;return b}
const tvPorZ=id=>tvF.por.includes(id)?tvF.por.filter(i=>i!=id):[...tvF.por,id];
function tvFiFiltry(){const F=tvF,k=F.k,b=(p,id,n,akt,klik,c)=>{const x=el('button',{type:'button',className:c||''},el('span',{textContent:n}));x.dataset.tv=p+id;x.setAttribute('aria-pressed',akt);x.onclick=klik;return x},gen=tvGen[F.typ]||[];
$('tvSzBt').textContent=F.typ=='tv'?'Wpisz tytuł serialu':'Wpisz tytuł filmu';
if(k=='prem')return document.querySelectorAll('#tvTy button').forEach(x=>x.setAttribute('aria-pressed',x.dataset.ty==F.typ));
if(k=='kat'){const w=(id,n,v,l,klik)=>{const x=el('button',{type:'button',className:'tvLis'},el('small',{textContent:n}),el('b',{textContent:v}),tvIk('m6 9 6 6 6-6'));x.dataset.tv=id;x.onclick=()=>tvWybor(n,l(),klik);return x},g=gen.find(g=>g.id==F.gat),s=el('button',{type:'button',id:'tvKaS'},tvIk('M10.500 3.500a7 7 0 1 0 .01 0M16 16l5.500 5.500'),el('span',{textContent:'Szukaj'}));s.dataset.tv='ka-s';s.onclick=()=>{F.str=1;tvFiWczytaj(true)};
// przelacznik Film / Serial i suwak: jedno OK zmienia na drugie
const tv=F.typ=='tv',ty=el('button',{type:'button',className:'tvKaT'},el('span',{textContent:'Film'}),el('span',{textContent:'Serial'})),pl=el('button',{type:'button',className:'tvKaP'},el('b',{textContent:'Tylko polskie produkcje'}),el('i',{}));
ty.dataset.tv='ka-t';ty.children[+tv].className='akt';ty.setAttribute('aria-label',tv?'Rodzaj: seriale':'Rodzaj: filmy');ty.onclick=()=>{tvFiPrz?.abort();clearTimeout(tvFiZ);tvFiNr++;Object.assign(F,{typ:tv?'movie':'tv',gat:0,str:1});tvFiO='';tvFiFiltry();tvFiPusto();tvFiGat()};
pl.dataset.tv='ka-p';pl.setAttribute('role','switch');pl.setAttribute('aria-checked',F.pol);pl.onclick=()=>{F.pol=!F.pol;tvFiFiltry()};
return tvWstaw('tvKa',ty,w('ka-r','Rok wydania',F.rok||'Dowolny',()=>[[0,'Dowolny'],...Array.from({length:tvRokT()-1949},(_,i)=>[tvRokT()-i,''+(tvRokT()-i)])].map(x=>[...x,x[0]==F.rok]),v=>{F.rok=v;tvFiFiltry()}),
w('ka-g','Kategoria',g?tvGatN(g):'Wszystkie',()=>[[0,'Wszystkie'],...gen.map(g=>[g.id,tvGatN(g)])].map(x=>[...x,x[0]==F.gat]),v=>{F.gat=v;tvFiFiltry()}),w('ka-o','Średnia ocena',TV_OCENY.find(o=>o[0]==F.ocena)[1],()=>TV_OCENY.map(x=>[...x,x[0]==F.ocena]),v=>{F.ocena=v;tvFiFiltry()}),pl,s)}
if(k=='vod'){document.querySelectorAll('#tvTy button').forEach(x=>x.setAttribute('aria-pressed',x.dataset.ty==F.typ));const ile=F.por.filter(i=>!TV_GLOWNE.some(g=>g[0]==i)).length,w=el('button',{type:'button'},tvIk('M5 12h.01M12 12h.01M19 12h.01'),el('span',{textContent:'Więcej'}),ile?el('small',{textContent:ile}):'');w.dataset.tv='p-wiecej';w.setAttribute('aria-pressed',!!ile);w.onclick=tvWiecej;tvWstaw('tvPl',...TV_GLOWNE.map(([id,n])=>tvPorB(id,n,()=>tvFiUst({por:tvPorZ(id)}))),w)}
tvWstaw('tvFg',b('g',0,'Wszystkie',!F.gat,()=>F.gat?tvFiUst({gat:0}):tvFiDo()),...gen.map(g=>b('g',g.id,tvGatN(g),F.gat==g.id,()=>F.gat==g.id?tvFiDo():tvFiUst({gat:g.id}))));
const lata=Array.from({length:tvRokT()-(k=='kina'?1989:1959)+(k=='kina'?1:0)},(_,i)=>tvRokT()+(k=='kina'?1:0)-i);
tvWstaw('tvFr',b('r',0,k=='kina'?'Teraz':'Dowolny',!F.rok,()=>F.rok?tvFiUst({rok:0,mies:0}):tvFiDo()),...lata.flatMap(r=>[b('r',r,''+r,F.rok==r,()=>F.rok!=r?tvFiUst({rok:r,mies:0}):F.mies?tvFiUst({mies:0}):tvFiDo()),...(F.rok==r?MIES.map((n,i)=>b('m',i+1,n,F.mies==i+1,()=>tvFiUst({mies:F.mies==i+1?0:i+1}),'mies')):[])]))}
// Dwie listy obok siebie moga miec naraz zaznaczony rok i miesiac: aktywny do powrotu jest miesiac.
function tvFiTytul(d){const F=tvF,g=(tvGen[F.typ]||[]).find(g=>g.id==F.gat),t=F.k=='prem'?F.typ=='tv'?'Premiery seriali':'Premiery filmów':F.k=='kina'&&!F.rok?'Teraz w kinach':F.k=='kina'?'Kina':F.k=='kat'?'Wyniki':F.typ=='tv'?'Seriale':'Filmy',z=F.k=='prem'?d&&d.od?[d.od,d.do].map(x=>tvPremD(x,{day:'numeric',month:'long'})).join(' – '):'':F.k=='kat'?'':[F.rok&&(F.mies?MIES[F.mies-1]+' ':'')+F.rok,g&&tvGatN(g)].filter(Boolean).join(' · ');
$('tvFiT').replaceChildren(el('span',{textContent:t}),z?el('span',{textContent:z}):'',d&&d.results.length?el('small',{},'Tytuły: ',''+d.total,...(d.pages>1?[' · ','Strona ',' '+F.str+' / '+d.pages]:[])):'')}
function tvFiPusto(t,blad){tvFiTytul();const b=el('button',{type:'button',textContent:'Spróbuj ponownie'});b.dataset.tv='dal';b.onclick=()=>tvFiWczytaj(true);$('tvFs').replaceChildren(el('p',{textContent:t||(tvF.k=='vod'?'Zaznacz u góry co najmniej jeden portal. Kategoria i rok po lewej nie są konieczne.':tvF.typ=='tv'?'Ustaw filtry, a potem wybierz Szukaj. Pokażę seriale ze wszystkich platform streamingowych.':'Ustaw filtry, a potem wybierz Szukaj. Pokażę filmy z kin i ze wszystkich platform streamingowych.')}),blad?el('div',{className:'tvDal'},b):'')}
let tvFiPrz=null;
function tvFiWczytaj(fok){clearTimeout(tvFiZ);tvFiPrz?.abort();const {signal}=tvFiPrz=new AbortController,nr=++tvFiNr,F=tvF,S=$('tvFs');tvFiO='';if(F.k=='vod'&&!F.por.length)return tvFiPusto();const wS=S.contains(document.activeElement);tvFiTytul();S.replaceChildren(el('p',{textContent:F.k=='prem'?'Wczytuję premiery…':'Wczytuję filmy…'}));S.scrollTop=0;if(wS)(F.k=='kat'?$('tvKaS'):F.k=='prem'?tvFiAkt('tvTy'):$('tvSzB')).focus();const od=document.activeElement.dataset.tv;
tvFiZ=setTimeout(async()=>{let d;try{d=(await (F.k=='prem'?api('tv-premiery',{type:F.typ},signal):api('tv-lista',{co:{kina:'kina',vod:'vod',kat:'wszystko'}[F.k],type:F.typ,providers:F.por,genre:F.gat,rok:F.rok,miesiac:F.mies,ocena:F.ocena,polskie:F.pol,page:F.str,size:100},signal))).ok}catch(e){if(nr==tvFiNr)tvFiPusto(e.message,true);return}
if(nr!=tvFiNr)return;kiPlat=d.platformy;d.results=d.results.filter(f=>f.stan!='ignoruj');const l=d.results,s=(n,t)=>{const b=el('button',{type:'button',textContent:t});b.dataset.tv='dal'+n;b.onclick=()=>{F.str+=n;tvFiWczytaj(true)};return b};tvFiTytul(d);
if(!l.length&&F.str<2)return tvFiPusto(F.k=='prem'?'Nie znaleziono premier na najbliższy miesiąc.':F.typ=='tv'?'Brak seriali dla tych filtrów.':'Brak filmów dla tych filtrów.');S.replaceChildren(...l.map(f=>F.k=='prem'?tvPremKafel(f):tvKinoKafel('f',f)),...(d.pages>1?[el('div',{className:'tvDal'},...(F.str>1?[s(-1,'Poprzednia strona')]:[]),...(F.str<d.pages?[s(1,'Następna strona')]:[]))]:[]));S.scrollTop=0;
if(fok&&document.activeElement.dataset.tv==od&&!document.querySelector('dialog[open]')&&l.length)S.firstElementChild.focus({preventScroll:true});if(F.k!='prem'){tvKrytycy(l,S);tvOferty(l,S)}},F.k=='vod'&&!fok?450:0)}
document.querySelectorAll('#tvTy button').forEach(b=>b.onclick=()=>{if(b.dataset.ty==tvF.typ)return tvFiDo();tvF.gat=0;tvF.typ=b.dataset.ty;tvFiGat();tvFiUst({})});
// Lista rozwijana na srodku ekranu: strzalki i OK.
function tvWybor(n,l,klik){const o=$('tvWy');o.setAttribute('aria-label',n);o.replaceChildren(el('h2',{textContent:n}),el('div',{},...l.map(([v,t,akt])=>{const b=el('button',{type:'button'},el('span',{textContent:t}),akt?ikona('ok'):'');if(akt)b.setAttribute('aria-current','true');b.onclick=()=>{o.close();klik(v)};return b})));o.showModal();const a=o.querySelector('[aria-current]')||o.querySelector('button');a.focus({preventScroll:true});a.scrollIntoView({block:'center'})}
// Pelna lista portali; wyniki odswiezaja sie po zamknieciu okna.
let tvWieP='';
const tvWieTytul=t=>{$('tvWieG').firstElementChild.textContent=t;$('tvWie').setAttribute('aria-label',t)};
async function tvWiecej(){tvWieTytul('Wybierz portale');const L=$('tvWieL'),rys=()=>L.replaceChildren(...tvPor.map(p=>tvPorB(p.id,(TV_GLOWNE.find(g=>g[0]==p.id)||[])[1]||p.name,e=>{tvF.por=tvPorZ(p.id);e.currentTarget.setAttribute('aria-pressed',tvF.por.includes(p.id))})));tvWieP=''+tvF.por;L.replaceChildren(el('p',{textContent:'Wczytuję portale…'}));$('tvWie').showModal();$('tvWieZ').focus();try{await tvPortale();rys()}catch(e){L.replaceChildren(el('p',{textContent:e.message}))}
$('tvWieC').onclick=()=>{tvF.por=[];if(tvPor)rys()}}
// Moje platformy (Ustawienia): ten sam zapis co w Szukaj filmow -> Zrodla na komputerze. Kazde klikniecie zapisuje od razu.
async function tvMojePlatformy(){tvWieTytul('Moje platformy');const L=$('tvWieL');tvWieP=''+tvF.por;L.replaceChildren(el('p',{textContent:'Wczytuję portale…'}));$('tvWieC').onclick=()=>{};$('tvWie').showModal();$('tvWieZ').focus();
try{const d=(await api('kino-zrodla',{})).ok;await tvPortale();let kol=Promise.resolve();const zapisz=p=>{kiPlat=d.platformy=p;rys();return kol=kol.then(()=>api('kino-platformy',{platformy:p,archiwum:d.archiwum})).catch(e=>powiedz(e.message,true))},
rys=()=>{const b=document.activeElement?.closest('#tvWieL')&&document.activeElement.dataset.tv;L.replaceChildren(...d.wszystkie.map(n=>{const p=tvPor.find(p=>p.name==n)||{id:n,name:n},w=d.platformy.includes(n);return tvPorB(p.id,(TV_GLOWNE.find(g=>g[0]==p.id)||[])[1]||n,()=>zapisz(w?d.platformy.filter(x=>x!=n):[...d.platformy,n]),w)}));if(b)L.querySelector('[data-tv="'+CSS.escape(b)+'"]')?.focus({preventScroll:true});tvMojeOpis()};
rys();$('tvWieC').onclick=()=>zapisz([])}catch(e){L.replaceChildren(el('p',{textContent:e.message}))}}
function tvMojeOpis(){$('setupPlatformy').textContent=kiPlat.length?kiPlat.join(', '):'Nie wybrano jeszcze żadnej platformy.'}
$('setupPlatB').onclick=()=>tvMojePlatformy();
$('tvWieZ').onclick=()=>$('tvWie').close();$('tvWie').addEventListener('close',()=>{if(tvWieP!=''+tvF.por)tvFiUst({})});
// Strzalki: u gory portale albo trzy listy, po lewej kategoria i rok, po prawej filmy.
function tvFiBlisko(id,a){const s=b=>{const r=b.getBoundingClientRect();return r.top+r.height/2},y=s(a),K=$(id).getBoundingClientRect(),l=[...$(id).children].filter(b=>{const r=b.getBoundingClientRect();return r.top>=K.top-4&&r.bottom<=K.bottom+4});return(l.length?l:[...$(id).children]).reduce((p,b)=>Math.abs(s(b)-y)<Math.abs(s(p)-y)?b:p)}
function tvFiRuch(a,d,w,pion,e){const k=tvF.k,S=$('tvFs'),id=b=>b&&tvFok(b,e),gora=()=>k=='kat'?$('tvKaS'):k=='prem'?tvFiAkt('tvTy'):$('tvSzB'),wyn=()=>tvFiKarta()||S.querySelector('.tvDal button');
if(a.closest('#tvPo')||a.closest('#tvKa')){const B=a.closest('#tvKa')?[...$('tvKa').children]:[...$('tvTy').children,...(k=='prem'?[]:$('tvPl').children)];if(!pion){const b=B[B.indexOf(a)+w];return b&&b.focus()}if(w<0)return tvMenuB().focus();return id(a.closest('#tvTy')&&k!='prem'?tvFiAkt('tvFg'):wyn()||(k=='vod'?$('tvSzB'):null))}
if(a.closest('.tvFk')){if(pion){const b=w>0?a.nextElementSibling:a.previousElementSibling;return b?id(b):w<0&&(k=='vod'?tvFiAkt('tvTy'):tvMenuB()).focus()}if(a.closest('#tvFg'))return w>0&&id(tvFiBlisko('tvFr',a));return id(w<0?tvFiBlisko('tvFg',a):wyn()||$('tvSzB'))}
if(a==$('tvSzB'))return pion?w>0?id(wyn()):(k=='vod'?$('tvPl').lastElementChild:tvMenuB()).focus():w<0&&id(tvFiBlisko('tvFr',a));
const C=[...S.querySelectorAll('.tvP')],D=[...S.querySelectorAll('.tvDal button')],i=C.indexOf(a),n=k=='kat'||k=='prem'?7:5;
if(i<0){const j=D.indexOf(a);if(pion)return w<0?id(C[C.length-1]||gora()):0;return D[j+w]?D[j+w].focus():w<0&&k!='kat'&&k!='prem'?id(tvFiBlisko('tvFr',a)):0}
tvFiO=a.dataset.tv;if(!pion)return w<0&&i%n==0?k!='kat'&&k!='prem'&&id(tvFiBlisko('tvFr',a)):w>0&&i%n==n-1?0:id(C[i+w]);
if(i+w*n<0)return gora().focus();return id(C[i+w*n]||(w>0&&Math.floor(i/n)<Math.floor((C.length-1)/n)?C[C.length-1]:w>0?D[D.length-1]:null))}
