// ---------- kino ----------
let hitSeq=0,hitRows=[];
// Jedna wyszukiwarka dla dwoch zakladek: w Kinie tylko filmy, na Platformach filmy i seriale.
function szukOpis(){const v=kiW==='vod',i=$('searchQuery');$('szukajka').hidden=!v&&kiW!=='miesiace';$('searchType').hidden=!v;
 i.placeholder=v?'Wpisz tytuł filmu lub serialu…':'Wpisz tytuł filmu…';i.setAttribute('aria-label',v?'Tytuł filmu lub serialu':'Tytuł filmu');
 if($('searchClear').hidden)$('searchInfo').textContent=v?'Szukaj w TMDB konkretnego tytułu. Pod plakatem zobaczysz, na jakich platformach jest dostępny.':'Szukaj w TMDB również poza repertuarem. Wybierz „Dodaj do listy życzeń”, aby zapisać film.'}
function clearHits(){
 hitSeq++;hitRows=[];$('searchQuery').value='';$('searchClear').hidden=true;
 $('titleHits').replaceChildren();pasekStron('hit',0);szukOpis();
}
function titleLink(f){return 'https://www.themoviedb.org/'+(f.id<0?'tv/':'movie/')+Math.abs(f.id)+'?language=pl-PL'}
let vodRows=[],vodSeq=0,vodOpts,optsSeq=0;
const subscribed=n=>kiPlat.includes(n);
const services=()=>[...document.querySelectorAll('#vodProviders input')];
function vodReset(){
 vodSeq++;vodRows=[];$('vodHits').replaceChildren();pasekStron('vod',0);
 $('vodAll').setAttribute('aria-pressed',!services().some(i=>i.checked));
 $('vodInfo').textContent='Kliknij „Pokaż wyniki”, aby zastosować filtry.';
}
async function vodStart(){
 const seq=++optsSeq,type=$('vodType').value,prior=services().filter(i=>i.checked).map(i=>i.name),genre=$('vodGenre').value;
 vodReset();$('vodInfo').textContent='Pobieram listę platform…';
 $('vodGo').disabled=$('vodMine').disabled=$('vodAll').disabled=true;
 $('vodProviders').replaceChildren();
 try{
 const o=(await api('vod-opcje',{type})).ok;if(seq!==optsSeq||kiW!=='vod')return;
 vodOpts=o;kiPlat=o.platformy;
 $('vodGenre').replaceChildren(new Option('Wszystkie','0'),...o.genres.map(g=>new Option(g.name,g.id,false,String(g.id)===genre)));
 const grid=list=>el('div',{style:'display:flex;flex-wrap:wrap;gap:10px 18px;margin:10px 0'},...list.map(p=>el('label',{},el('input',{type:'checkbox',name:p.name,value:p.id,checked:prior.includes(p.name)}),' '+p.name.replace('Disney Plus','Disney+'))));
 $('vodProviders').append(grid(o.providers.slice(0,10)));
 if(o.providers.length>10)$('vodProviders').append(el('details',{open:o.providers.slice(10).some(p=>prior.includes(p.name))},el('summary',{textContent:'Więcej platform'}),grid(o.providers.slice(10))));
 $('vodGo').disabled=$('vodMine').disabled=$('vodAll').disabled=false;
 vodReset();vodFind(1);
 }catch(e){if(seq===optsSeq)$('vodInfo').textContent=e.message}
}
$('vodForm').onchange=e=>{if(e.target.id==='vodType')vodStart();else vodReset()};
$('vodForm').onsubmit=e=>{e.preventDefault();vodFind(1)};
$('vodAll').onclick=()=>{services().forEach(i=>i.checked=false);vodReset();vodFind(1)};
$('vodMine').onclick=()=>{
 if(!services().some(i=>subscribed(i.name)))return powiedz('Zaznacz usługę w zakładce „Platformy i źródła”.',true);
 services().forEach(i=>i.checked=subscribed(i.name));
 const more=$('vodProviders').querySelector('details');if(more&&more.querySelector(':checked'))more.open=true;
 vodReset();vodFind(1)
};
async function vodFind(page,dalej){
 if(dalej){vodSeq++;vodRows=[];$('vodHits').replaceChildren()}else vodReset();const n=vodSeq,st=strLista('vod');
 $('vodInfo').textContent='Pobieram katalog…';
 try{
 const d=(await api('vod-lista',{page,size:st.ile,type:$('vodType').value,providers:services().filter(i=>i.checked).map(i=>+i.value),genre:+$('vodGenre').value,from:$('vodFrom').value,to:$('vodTo').value,sort:$('vodSort').value})).ok;
 if(n!==vodSeq||kiW!=='vod')return;
 kiPlat=d.platformy;vodRows=d.results;
 $('vodInfo').textContent=d.results.length?'Wyniki: '+d.total:'Brak wyników. Zmień platformę lub zakres dat.';
 st.s=page;pasekStron('vod',d.results.length?d.pages:0,p=>vodFind(p,true));
 offers(vodRows,()=>n===vodSeq&&kiW==='vod')
 }catch(e){if(n===vodSeq)$('vodInfo').textContent=e.message}
}
async function offers(rows,valid){
 rows.forEach(f=>f.loading=true);paintHits();if(!rows.length)return;
 for(let i=0;i<rows.length;i+=20){const cz=rows.slice(i,i+20);
 let data={};try{data=(await api('vod-dostep',{ids:cz.map(f=>f.id)})).ok}catch{}
 if(!valid())return;
 for(const f of cz){f.loading=false;if(data[f.id])kiDost[f.id]={...kiDost[f.id],gdzie:data[f.id]}}
 paintHits()}
}
function paintHits(){renderCards('titleHits',hitRows);renderCards('vodHits',vodRows)}
function renderCards(id,rows){
 $(id).replaceChildren(...rows.map(f=>{
  const saved=f.stan==='chce',tag=f.id<0?'Serial':'Film';
  const btn=el('button',{type:'button',textContent:saved?'✓ Na liście':'Dodaj do listy życzeń',title:saved?'Przejdź do listy':f.tytul});
  btn.onclick=async()=>{
   if(saved){location.hash=f.id<0?'#wish/seriale':'#wish';return}
   btn.disabled=true;btn.textContent='Zapisuję…';
   try{await kiOznacz(f,'chce');paintHits()}
   catch(e){btn.disabled=false;btn.textContent='Dodaj do listy życzeń';powiedz(e.message,true)}
  };
  return el('div',{className:'kiKarta'},el('a',{href:titleLink(f),target:'_blank',rel:'noopener noreferrer',className:'plakat',title:f.opis||f.tytul},kiPlakat(f),el('span',{className:'nazwa',textContent:f.tytul}),el('small',{textContent:tag+(f.data?' · '+f.data.slice(0,4):'')})),...kiZnaki(f),btn)
 }))
}
async function findTitles(q,type,page=1,dalej){
 const n=++hitSeq,st=strLista('hit');hitRows=[];paintHits();if(!dalej)pasekStron('hit',0);$('searchClear').hidden=false;
 $('searchInfo').textContent='Wyszukiwanie w TMDB…';
 try{
  const d=(await api('kino-szukaj',{q,type,page,size:st.ile})).ok;if(n!==hitSeq)return;
  hitRows=d.results;kiPlat=d.platformy;offers(hitRows,()=>n===hitSeq);
  $('searchInfo').textContent=(hitRows.length?'Wyniki dla „'+q+'” · kliknij plakat, aby zobaczyć szczegóły w TMDB.':type==='movie'?'Brak pasujących filmów.':'Brak pasujących filmów lub seriali.');
  st.s=page;pasekStron('hit',d.pages,p=>findTitles(q,type,p,true))
 }catch(e){if(n===hitSeq)$('searchInfo').textContent=e.message}
}
$('titleSearch').onsubmit=e=>{e.preventDefault();const q=$('searchQuery').value.trim();if(q)findTitles(q,kiW==='vod'?$('searchType').value:'movie')};
$('searchClear').onclick=clearHits;
$('searchQuery').oninput=()=>{if(!$('searchQuery').value)clearHits()};
