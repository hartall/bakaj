async function kino(){
 if(kiW=='chce')kiW=kiWKino;kiWidok(kiW);const nr=++kiNr;
 if(kiW==='vod')return vodStart();
 if(kiW==='zrodla')return kiZrodla();
 kiPasek();kiStanD='';$('kiLista').replaceChildren();pasekStron('kino',0);
 const months=filmPeriod(kiR,kiM,+rangeSel.value),groups=[],seen=new Set(),jobs=[],missing=[];
 for(const x of months){
 if(nr!==kiNr)return;
 $('kiIle').textContent='Wczytuję premiery… '+(groups.length+1)+' / '+months.length;
 let films=seen.has(x.rok+'-'+x.miesiac)?groups[groups.length-1].poprzednie:null;
 let data;
 if(films){data={...x,filmy:films}}else{
 try{data=(await api('kino',x)).ok}catch(e){missing.push(x.miesiac+'/'+x.rok);continue}
 if(nr!==kiNr)return;
 jobs.push(x);
 if(data.poprzednie?.length){const prev=new Date(x.rok,x.miesiac-2,1);seen.add(prev.getFullYear()+'-'+(prev.getMonth()+1))}
 }
 groups.push(data)
 }
 if(nr!==kiNr)return;
 if(!groups.length){$('kiIle').textContent='Nie udało się pobrać premier z TMDB.';return}
 const first=groups[0],ids=new Set();
 for(const x of groups)x.filmy=x.filmy.filter(f=>!ids.has(f.id)&&ids.add(f.id));
 kiDane={...first,groups,poprzednie:groups.slice(1).flatMap(x=>x.filmy),partial:missing.length?' · brak danych: '+missing.join(', '):''};
 kiBusy=true;
 for(const group of groups)for(const f of group.filmy){
  if(f.platformy_start)kiDost[f.id]={...kiDost[f.id],gdzie:f.platformy_start}
 }
 kiPlat=first.platformy;kiLiczby(first.ile);kiPasek();kiRysuj();exLoad(false);
 for(const x of jobs){if(nr!==kiNr)return;await kiPobierzDost(nr,x)}
 if(nr===kiNr&&kiW==='miesiace'){kiBusy=false;kiRysuj()}
}
function kiIdz(r,m){kiR=r;kiM=m;return kino()}
async function kiOtworz(f){const nr=++kiFilmNr,dane=l=>$('kiDane').replaceChildren(...l.filter(x=>x[1]).flatMap(([a,b])=>[el('dt',{textContent:a}),el('dd',{textContent:b})])),link=(n,h)=>el('a',{href:h,target:'_blank',rel:'noreferrer noopener',textContent:n}),stale=[['W kinach od',kiDzien(f.data)],['Ocena',f.ocena?f.ocena.toLocaleString('pl')+' (głosy: '+f.glosy.toLocaleString('pl')+')':'']],linki=[...((kiDost[f.id]||{}).zrodla||[]).map(z=>link(z.nazwa,z.url)),link('Gdzie obejrzeć',kiOgladaj(f)),link('Strona w TMDB','https://www.themoviedb.org/movie/'+f.id+'?language=pl-PL'),link('Multikino','https://multikino.pl/'),link('Cinema City','https://www.cinema-city.pl/')];
$('kiTytul').textContent=f.tytul;$('kiPod').textContent=[f.oryginal,f.gatunki.join(', '),f.mam&&'masz już w Jellyfin'].filter(Boolean).join(' · ');$('kiObraz').replaceChildren(kiPlakat(f));$('kiOpis').textContent=f.opis?f.opis+(f.po_angielsku?' (brak polskiego opisu)':''):'Brak opisu.';dane(stale);$('kiLinki').replaceChildren(...linki);$('kiPrzyciski').replaceChildren(...kiPrzyciski(f));$('kiOkno').showModal();
try{const d=(await api('kino-film',{id:f.id})).ok;if(nr!=kiFilmNr)return;dane([...stale,['Dostępność w domu',kiGdzie(d.gdzie)],['Czas trwania',d.minuty?Math.floor(d.minuty/60)+' godz. '+d.minuty%60+' min':''],['Reżyseria',d.rezyseria.join(', ')],['Obsada',d.obsada.join(', ')]]);if(d.zwiastun)$('kiLinki').prepend(link('Zwiastun','https://www.youtube.com/watch?v='+d.zwiastun))}catch(e){if(nr==kiFilmNr)$('kiDane').append(el('dt',{textContent:'Szczegóły'}),el('dd',{textContent:e.message}))}
try{const d=(await api('kino-bazy-film',{id:f.id})).ok;if(nr!=kiFilmNr)return;const wiersz=(a,...b)=>$('kiDane').append(el('dt',{textContent:a}),el('dd',{},...b));if(d.oceny.length)wiersz('Oceny',d.oceny.map(o=>o.join(': ')).join(' · '));if(d.oferty.length)wiersz('Oferty w Polsce',...d.oferty.map(o=>el('div',{},link(o.serwis,o.url),' · '+[o.typ,o.cena,o.jakosc].filter(Boolean).join(' · '))),el('small',{textContent:'Dane: Movie of the Night'}));$('kiLinki').append(...d.linki.map(z=>link(z.nazwa,z.url)));if(d.bledy.length)wiersz('Bazy z API',d.bledy.join(' · '))}catch(e){if(nr==kiFilmNr)$('kiDane').append(el('dt',{textContent:'Bazy z API'}),el('dd',{textContent:e.message}))}}
$('kiRok').onchange=()=>kiIdz(+$('kiRok').value,kiM);$('kiMies').onchange=()=>kiIdz(kiR,+$('kiMies').value);$('kiWstecz').onclick=()=>kiM>1?kiIdz(kiR,kiM-1):kiIdz(kiR-1,12);$('kiDalej').onclick=()=>kiM<12?kiIdz(kiR,kiM+1):kiIdz(kiR+1,1);$('kiTeraz').onclick=()=>{const t=new Date();kiIdz(t.getFullYear(),t.getMonth()+1)};$('kiKolej').onchange=$('kiFiltr').onchange=()=>kiDane&&kiRysuj();

document.querySelectorAll('#kiWidoki button').forEach(b=>b.onclick=()=>{if(hitRows.length||!$('searchClear').hidden)clearHits();kiW=b.dataset.w;kino().catch(e=>powiedz(e.message,true))});

