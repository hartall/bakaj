async function tvWishRemove(f){
 if(f.wishRemoving)return false;
 f.wishRemoving=true;
 const L=$('tvLzL'),card=$('tvEx'+f.id)?.closest('.lzK'),cards=[...L.querySelectorAll('.lzK')],i=cards.indexOf(card),next=(cards[i+1]||cards[i-1])?.dataset.tv;
 try{
  // Persist removal in the shared wishlist, not merely in the current DOM.
  await kiOznacz(f,'');
  if(tvStr=='wish'){
   await tvLzRysuj(next);
   if(!next)$('tvScan').focus();
  }
  return true
 }finally{f.wishRemoving=false}
}
function tvWishAskRemove(f){
 if(f.wishRemoving||f.wishSending)return;
 tvChoices('Usunąć z Listy życzeń: '+f.tytul+'?',['Usuń z listy'],1,async()=>{try{await tvWishRemove(f)}catch(e){powiedz(e.message,true)}})
}
async function tvWishSend(f,r,t){
 if(f.wishSending||f.wishRemoving)return;
 f.wishSending=true;
 try{
  const result=(await api('kino-ex-dodaj',{film:f.id,release:r.id,tag:t.tag,potwierdz:true})).ok;
  if(!result?.potwierdzone){powiedz((result?.komunikat||'Nie potwierdzono dodania do qBittorrent.')+' Film pozostał na Liście życzeń.',true);return}
  try{await tvWishRemove(f);powiedz('Dodano do qBittorrent i usunięto z Listy życzeń: '+f.tytul)}
  catch(e){powiedz('Torrent dodany, ale nie udało się usunąć filmu z Listy życzeń: '+e.message,true)}
 }catch(e){powiedz(e.message,true)}
 finally{f.wishSending=false}
}
function tvWishNormalize(value){return String(value||'').toLowerCase().replace(/ł/g,'l').normalize('NFD').replace(/[̀-ͯ]/g,'').replace(/[^a-z0-9]+/g,' ').trim()}
let tvWishQueue=[],tvWishStatusSeq=0;
function tvWishQueueMatch(f,releases=[]){
 const year=String(f.data||f.rok||'').slice(0,4);
 const names=[f.tytul,f.oryginal,tvLzEn[f.id]].map(tvWishNormalize).filter(Boolean);
 const exact=new Set(releases.filter(r=>r.level===2).map(r=>tvWishNormalize(r.name)).filter(Boolean));
 const matches=tvWishQueue.filter(t=>{
  const n=tvWishNormalize(t.nazwa);if(!n)return false;
  if(exact.has(n))return true;
  return /^[0-9]{4}$/.test(year)&&names.some(title=>(' '+n+' ').includes(' '+title+' '+year+' '))
 });
 return matches.sort((a,b)=>(a.postep>=1)-(b.postep>=1)||b.postep-a.postep)[0]||null
}
function tvWishBadges(f,card){
 const area=card?.querySelector('.tvWishBadges');if(!area)return;
 const badges=[],t=tvWishQueueMatch(f,card.wishReleases||[]);
 if(f.mam)badges.push(el('span',{className:'tvWishBadge jelly',textContent:'✓ Dostępny w Jellyfin',title:'Film jest w bibliotece; jakość wydania może być inna.'}));
 if(t){
  const failed=['error','missingFiles'].includes(t.stan),done=t.postep>=1,paused=/paused|stopped/i.test(t.stan||'');
  const label=failed?'⚠ Błąd w qBittorrent':done?'✓ Pobrano w qBittorrent':paused?'Ⅱ Wstrzymane · '+Math.floor(t.postep*100)+'%':'↓ Pobieranie w toku · '+Math.floor(t.postep*100)+'%';
  badges.push(el('span',{className:'tvWishBadge queue',textContent:label,title:'Dopasowanie po nazwie wydania lub tytule i roku. Nie oznacza identycznego pliku.'}))
 }
 area.replaceChildren(...badges);area.hidden=!badges.length
}
async function tvWishRefreshStatus(list=tvLzD,library=false){
 const seq=++tvWishStatusSeq;
 const [q,lib]=await Promise.all([api('torrenty').then(x=>x.torrenty||[]).catch(()=>[]),library?api('kino-moje',{widziane:false}).then(x=>x.ok?.filmy||null).catch(()=>null):null]);
 if(seq!==tvWishStatusSeq||tvStr!=='wish'||list!==tvLzD)return;
 tvWishQueue=q;
 const byId=new Map((lib||[]).map(f=>[f.id,f]));
 for(const f of list){if(byId.has(f.id))f.mam=!!byId.get(f.id).mam;tvWishBadges(f,$('tvEx'+f.id)?.closest('.lzK'))}
}
function tvDownload(f,r){
 if(f.wishSending||f.wishRemoving)return;
 const card=$('tvEx'+f.id)?.closest('.lzK'),t=tvWishQueueMatch(f,card?.wishReleases||[]);
 if(f.mam||t){
  const notes=[f.mam?'Film jest już w Jellyfin.':'',t?'Dopasowany film jest już w qBittorrent.':''].filter(Boolean).join(' ');
  return tvChoices(notes+' Czy pobrać inne wydanie?',['Pobierz inne wydanie'],1,()=>tvDownloadSelectTag(f,r))
 }
 tvDownloadSelectTag(f,r)
}
function tvDownloadSelectTag(f,r){
 if(f.wishSending||f.wishRemoving)return;
 const tags=(dane?.tagi||[]).filter(t=>t.hotfolder);
 if(!tags.length)return powiedz('Włącz hotfolder w ustawieniach tagów.',true);
 tvChoices('Wybierz tag i folder',tags.map(t=>t.tag+' → '+t.cel),0,i=>{
  const t=tags[i];tvChoices(r.name,['Dodaj do qBittorrent → '+t.cel],1,()=>tvWishSend(f,r,t))
 })
}
let tvExSeq=0,tvExTimer,tvExList=[];
function tvLzKarta(f){
 const year=f.data?.slice(0,4)||f.rok||'',card=el('div',{className:'lzK tvWishCard',tabIndex:0},el('div',{className:'tvWishPoster'},tvObraz(tvTmdb(f.plakat))),el('div',{className:'tvWishMain'},el('h3',{},el('span',{textContent:f.tytul}),year?el('small',{textContent:'('+year+')'}):''),el('div',{className:'exArea tvWishEx',id:'tvEx'+f.id},el('span',{className:'tvWishStatus',textContent:'Wczytuję dostępność…'}))));
 card.dataset.tv='lz'+f.id+'-card';
 const remove=el('button',{type:'button',className:'tvWishRemove',textContent:'Usuń z listy',onclick:()=>tvWishAskRemove(f)});
 remove.dataset.a='usun';remove.dataset.tv='lz'+f.id+'-usun';remove.setAttribute('aria-label','Usuń z Listy życzeń: '+f.tytul);
 const badgeArea=el('div',{className:'tvWishBadges',hidden:true});card.querySelector('.tvWishMain h3').after(badgeArea);
 card.querySelector('.tvWishMain').append(remove);tvWishBadges(f,card);
 return card
}
function tvWishDraw(f,row,on){
 const box=$('tvEx'+f.id);if(!box)return;
 const card=box.closest('.lzK'),prev=document.activeElement,[v,t,raw=[]]=row||[-1,0,[]],versions=on?[...raw].sort((a,b)=>b.seeds-a.seeds||(b.pub||0)-(a.pub||0)):[];
 card.wishReleases=raw;tvWishBadges(f,card);const status=el('div',{className:'tvWishStatus',textContent:!on?'API Ex-Torrenty niedostępne':v<0?'Jeszcze nie sprawdzono':'Brak pasujących torrentów'});
 const availability=versions.length?'available':on&&v>=0?'none':'unknown';card.dataset.availability=availability;
 const badge=el('div',{className:'tvWishAvailability '+availability,textContent:availability==='available'?'✓ '+stLang('Dostępne torrenty','Torrents available')+' · '+versions.length:availability==='none'?'— '+stLang('Brak torrentów','No torrents'):stLang('Nie sprawdzono','Not checked')});box.replaceChildren(badge,status);
 card.tabIndex=0;card.setAttribute('aria-label',f.tytul+' – '+status.textContent);
 if(!versions.length){card.tabIndex=-1;if(prev===card)card.querySelector('.tvWishRemove')?.focus({preventScroll:true});return}
 let index=versions.findIndex(r=>r.id===box.exId);if(index<0)index=0;
 const caption=r=>exLang(r.name)+' · '+(r.quality||'—')+' · '+((r.size||0)/1073741824).toFixed(2).replace('.',',')+' GiB · '+r.seeds+' seedów';
 const btn=(k,label,fn)=>{const b=el('button',{type:'button',textContent:label,onclick:fn});b.dataset.a=k;b.dataset.tv='lz'+f.id+'-'+k;return b};
 const pick=btn('wyd','',()=>tvChoices(f.tytul,versions.map(caption),index,i=>{index=i;render()}));
 const download=btn('pob','Pobierz',()=>tvDownload(f,versions[index]));download.classList.add('exBlue');download.prepend(ikona('pobierz'));
 function render(){const r=versions[index],ok=(r.level??v)===2;box.exId=r.id;status.className='tvWishStatus '+(ok?'good':'possible');status.textContent=(ok?'✓ Zgodny tytuł i rok':'Możliwe dopasowanie')+' · '+versions.length+(versions.length===1?' wydanie':' wydań');pick.textContent=caption(r)+' ▾';pick.title='Wybierz torrent';card.setAttribute('aria-label',f.tytul+' – '+status.textContent)}
 box.append(el('div',{className:'tvWishActions'},pick,download));render();card.tabIndex=-1;
 if(prev===card)pick.focus({preventScroll:true})
}
let smartState='ready',smartReset,smartFinish=0,smartWait=0,smartPending=false;
function smartPaint(state){smartState=state;$('tvStrip').dataset.smart=state;const b=$('tvScan');const labels={ready:'Uruchom skan',running:'Wstrzymaj skan',paused:'Wznów skan',success:'Skan zakończony',error:'Błąd skanowania'};b.setAttribute('aria-label',labels[state]);b.title=labels[state];}
function smartUpdate(x){smartWait=Date.now()+1000*(x.wait||0);if(x.busy){clearTimeout(smartReset);smartPaint(x.paused?'paused':'running');return}if(x.finished&&x.finished!==smartFinish){smartFinish=x.finished;const left=8000-(Date.now()-x.finished*1000);if(left>0){smartPaint(x.outcome==='success'?'success':'error');clearTimeout(smartReset);smartReset=setTimeout(()=>smartPaint('ready'),Math.min(8000,left));return}}if(smartState!=='success'&&smartState!=='error')smartPaint('ready');}
$('tvScan').onclick=()=>{if(smartPending)return;if(smartState==='running'||smartState==='paused'){tvExLoad(tvExList,false,smartState==='running'?'pause':'resume');return}if(smartState!=='ready'||$('tvScan').dataset.busy==='1')return;if(Date.now()<smartWait){$('tvScanMsg').textContent='Ponów za '+Math.ceil((smartWait-Date.now())/1000)+' s';return}tvExLoad(tvExList,true)};
setInterval(()=>{if(tvStr==='wish'&&TV&&!document.hidden)tvWishRefreshStatus(tvLzD,true)},25000);
async function tvExLoad(list,start=false,control=null){
 if(smartPending)return;
 clearTimeout(tvExTimer);tvExList=list;const seq=++tvExSeq,scan=$('tvScan'),note=t=>$('tvScanMsg').textContent=t;
 scan.dataset.busy='1';scan.textContent=start?'Skanowanie…':'Sprawdź dostępność';
 if(!list.length){tvScanDisplay({busy:false},list);note('Lista jest pusta');$('tvCount').textContent='';scan.dataset.busy='0';scan.textContent='Sprawdź dostępność';return}
 if(start){note('Skanowanie…');tvScanDisplay({busy:true},list)}
 try{
  smartPending=true;
  const x=(await api('kino-ex',{scope:'watch',start,control,watch:list.map(f=>f.id)})).ok;
  smartPending=false;
  if(seq!==tvExSeq||tvKw!=='moje')return;
  const prev=document.activeElement,key=prev?.dataset.tv,card=prev?.closest('.lzK');
  for(const f of list)watchDraw(f,x.results?.[f.id],x.enabled,true);
  if(key&&!prev.isConnected)tvLzFok($('tvLzL').querySelector('[data-tv="'+CSS.escape(key)+'"]')||tvWishTarget(card)||scan);
  scan.dataset.busy=x.busy?'1':'0';scan.textContent=x.busy?'Skanowanie…':'Sprawdź dostępność';
  tvScanDisplay(x,list);smartUpdate(x);tvWishSort();
  note(x.busy?(x.paused?'Pauza · ':'Skanowanie ')+(x.done||0)+' / '+(x.total||list.length):!x.enabled?x.message:start&&x.wait?'Ponów za '+x.wait+' s':x.last?'Ostatni skan '+tekstDaty(x.last*1000).slice(0,16):x.message||'Nie sprawdzono');
  if(x.busy||x.wait)tvExTimer=setTimeout(()=>tvExLoad(list),1500)
 }catch(e){smartPending=false;if(seq===tvExSeq){smartPaint('error');clearTimeout(smartReset);smartReset=setTimeout(()=>smartPaint('ready'),8000);scan.dataset.busy='0';scan.textContent='Sprawdź dostępność';tvScanDisplay({busy:false},list);note(e.message)}}
}
