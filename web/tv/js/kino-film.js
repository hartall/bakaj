// Oceny filmow z TMDB: widzowie sa w danych filmu, krytycy (Rotten Tomatoes, a gdy go brak Metacritic) dochodza osobno.
const tvKr={},tvOcF=f=>{const o=f.ocena&&(f.glosy==null||f.glosy>=10)?Math.round(f.ocena*10)/10:0,k=tvKr[f.id];return[o?'★ '+o.toLocaleString('pl',{minimumFractionDigits:1}):'★ –',k!=null?'Krytycy '+k+'%':f.id in tvKr?'Krytycy –':'']};
// Jedno pytanie o oceny naraz, tylko dla listy, ktora wciaz widac: zalegle pytania zajmowaly wszystkie polaczenia z panelem.
let tvKrKol=Promise.resolve();
function tvKrytycy(l,S){const z=S.querySelector('.tvP'),moje=()=>z&&S.contains(z);return tvKrKol=tvKrKol.then(()=>moje()&&tvKrPobierz(l,S,moje)).catch(()=>{})}
async function tvKrPobierz(l,S,moje){const o=()=>S.querySelectorAll('.tvP').forEach(b=>b.oceny&&b.oceny()),brak=l.map(f=>f.id).filter(i=>tvKr[i]==null);for(let i=0;i<brak.length;i+=100)for(let n=0;n<6;n++){let r;try{r=(await api('tv-krytycy',{ids:brak.slice(i,i+100)})).ok}catch{return}Object.assign(tvKr,r.oceny);if(!moje())return;o();if(!r.reszta)break}}
// Platformy, za ktore ktos placi (kiPlat: Ustawienia telewizora albo Szukaj filmow na komputerze), i oferty tytulow z listy.
const tvLoga={},tvMojeP=f=>myOffers((kiDost[f.id]||{}).gdzie||f.gdzie).mine;
function tvDostZapisz(id,gdzie){kiDost[id]={...kiDost[id],gdzie,kiedy:Date.now()}}
let tvOfKol=Promise.resolve();
function tvOferty(l,S){const z=S.querySelector('.tvP'),moje=()=>z&&S.contains(z);if(!kiPlat.length)return;return tvOfKol=tvOfKol.then(async()=>{const brak=l.map(f=>f.id).filter(i=>!(kiDost[i]?.kiedy>Date.now()-432e5));
for(let i=0;i<brak.length&&moje();i+=20){const r=(await api('vod-dostep',{ids:brak.slice(i,i+20)})).ok;for(const id in r)if(r[id])tvDostZapisz(id,r[id]);S.querySelectorAll('.tvP').forEach(b=>b.znaki&&b.znaki())}}).catch(()=>{})}
const tvPtak=()=>svg('svg',{class:'i',viewBox:'0 0 24 24'},svg('path',{d:'m5 12.500 5 5 9-10'}));
// Znaki na plakacie: zielony (jest na serwerze) albo gwiazdka (lista zyczen), a obok pomaranczowy (oplacana platforma).
function tvKinoKafel(k,f){const oc=el('small',{className:'tvOc'}),b=tvKafel(k+f.id,tvTmdb(f.plakat),f.tytul,[(f.data||'').slice(0,4),tvKw=='kat'&&f.skad&&(f.skad.includes('kino')?'w kinach':'streaming')].filter(Boolean).join(' · '));
b.znaki=()=>{const p=tvMojeP(f),im=b.querySelector('.im'),a=f.mam?el('span',{className:'zn'},tvPtak()):f.stan=='chce'?el('span',{className:'zn gw',textContent:'★'}):'';im.querySelectorAll('.zn').forEach(x=>x.remove());im.append(a,p.length?el('span',{className:'zn plat'+(a?' obok':''),title:'W Twoim abonamencie: '+p.join(', ')},tvPtak()):'')};b.znaki();
b.oceny=()=>oc.replaceChildren(...tvOcF(f).filter(Boolean).map(t=>el('span',{textContent:t})));b.oceny();b.append(oc);b.onclick=()=>tvFilmKina(f,b.znaki);return b}
// Ramka „Dostępne w domu”: najwazniejsze zrodlo decyduje o kolorze (zielony: serwer, pomaranczowy: oplacona platforma).
function tvDom(f){const g=(kiDost[f.id]||{}).gdzie||f.gdzie,{mine,free}=myOffers(g),box=el('div',{className:'kinoDom'}),wiersz=(kl,t,l)=>el('div',{className:'kinoSkad '+kl},el('span',{textContent:t}),...l.map(n=>el('b',{},tvLoga[n]?el('img',{src:'/api/plakat/tmdb-'+tvLoga[n],alt:''}):'',n)));
if(f.mam)box.append(wiersz('mam','Na Twoim serwerze',['BAKAJ']));if(!g)return f.mam?(box.classList.add('mam'),box.prepend(el('h3',{textContent:'Dostępne w domu'})),box):box;
const inne=g.abonament.filter(n=>!mine.includes(n)&&!free.includes(n)),daty=kiGdzie({...g,abonament:[],darmowe:[],sklep:[]});
if(mine.length)box.append(wiersz('moje','W Twoim abonamencie',mine));if(free.length)box.append(wiersz('','Bezpłatnie',free));if(inne.length)box.append(wiersz('inne','Na platformach, których nie masz',inne));if(g.sklep.length)box.append(wiersz('inne','Do kupienia lub wypożyczenia',g.sklep.slice(0,5)));
if(!box.children.length)box.append(el('p',{textContent:daty||'Jeszcze niedostępny'}));box.classList.add(...(f.mam?['mam']:mine.length?['moje']:['brak']));box.prepend(el('h3',{textContent:'Dostępne w domu'}));return box}
// Czesc pod przyciskami, widoczna po przewinieciu: caly opis, oceny z serwisow i obsada.
function tvFilmNiz(f,s){const dane=[[f.id<0?'Twórcy':'Reżyseria',s.rezyseria.join(', ')],['Scenariusz',s.scenariusz.join(', ')],['Czas trwania',s.minuty?jfMin(s.minuty*60):''],['Sezony',s.sezony||''],['Kraj',s.kraje.map(kiKraj).join(', ')]].filter(x=>x[1]),
o=[...(s.ocena&&s.glosy?[['TMDB',s.ocena.toLocaleString('pl',{maximumFractionDigits:1})+'/10']]:[]),...s.oceny.map(([n,w])=>[n,w.replace('.',',')]),...(tvKr[f.id]!=null&&!s.oceny.some(x=>x[0]=='Rotten Tomatoes')?[['Krytycy',tvKr[f.id]+'%']]:[])];
return[el('h3',{textContent:'O filmie'}),s.haslo?el('p',{className:'kinoHaslo',textContent:s.haslo}):'',el('p',{textContent:s.opis||f.opis||'Brak opisu.'}),dane.length?el('dl',{},...dane.flatMap(([a,b])=>[el('dt',{textContent:a}),el('dd',{textContent:b})])):'',
el('h3',{textContent:'Oceny'}),o.length?el('div',{className:'kinoOceny'},...o.map(([n,w])=>el('div',{},el('b',{textContent:w}),el('small',{textContent:n})))):el('p',{textContent:'Nie ma jeszcze ocen.'}),
...(s.obsada.length?[el('h3',{textContent:'Obsada'}),el('div',{className:'jfLudzie'},...s.obsada.map(p=>el('div',{},p.foto?tvObraz(tvTmdb(p.foto)):el('span',{className:'obraz'},ikonaProfilu()),p.imie,el('small',{textContent:p.rola}))))]:[])]}
// Baner pod ocena. Polska obok innych krajow to koprodukcja (panel/kino.py _polska).
function tvPolska(o,p){if(p)o.querySelector('.kinoDom').before(el('div',{className:'kinoPL'},el('i',{}),el('b',{textContent:p=='tak'?'Polska produkcja':'Polska koprodukcja'})))}
function tvFilmKina(f,zmiana){const g=el('button',{type:'button',className:'glowny'}),opis=()=>{g.textContent=f.stan=='chce'?'★ Na liście życzeń':'Dodaj do listy życzeń'};opis();g.onclick=async()=>{g.textContent='Zapisuję…';try{await kiOznacz(f,f.stan=='chce'?'':'chce')}catch(e){powiedz(e.message,true)}opis();zmiana()};
const trailer=el('button',{type:'button',className:'tvTrailerButton',textContent:'▶ Zwiastun'});trailer.onclick=()=>tvSearchTrailer(trailer,f);
tvOkno(tvTmdb(f.plakat),f.tytul+(f.data?' ('+f.data.slice(0,4)+')':''),[f.oryginal!=f.tytul&&f.oryginal,(f.gatunki||[]).join(', ')].filter(Boolean).join(' · '),[...(f.gdzie_premiera?tvPremDane(f):[['Premiera',f.data?kiDzien(f.data):'']]),['Ocena',tvOcF(f).filter(t=>t&&!t.endsWith('–')).join(' · ')]],f.opis||'Brak opisu.',g,trailer);
const o=$('tvFilm'),niz=el('div',{className:'kinoNiz'},el('p',{textContent:'Wczytuję opis, oceny i obsadę…'}));let dom=tvDom(f);o.querySelector('.rzad').before(dom);o.append(el('div',{className:'kinoDalej'},el('span',{textContent:'Opis, oceny i obsada'}),tvIk('m6 9 6 6 6-6')),niz);o.scrollTop=0;
const odswiez=()=>{const n=tvDom(f);dom.replaceWith(n);dom=n;zmiana()};
api('tv-film',{id:f.id}).then(r=>{const s=r.ok;Object.assign(tvLoga,s.loga);tvDostZapisz(f.id,s.gdzie);f.zwiastun=s.zwiastun;if(!niz.isConnected)return;odswiez();tvPolska(o,s.polska);niz.replaceChildren(...tvFilmNiz(f,s).filter(Boolean))}).catch(e=>{if(niz.isConnected)niz.replaceChildren(el('p',{textContent:e.message}))})}
