let watchTimer,watchFilms=[],watchSeq=0,watchWynik=null;
function watchBox(f){
 const box=el('div',{id:'watchEx'+f.id,style:'margin:8px 0;overflow-wrap:anywhere;min-width:0'});
 box.textContent='Ex-Torrenty · sprawdzam status…';
 return box
}
function exLang(name){
 let s=' '+name.toLowerCase().replace(/ł/g,'l').normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/[^a-z0-9]+/g,' ')+' ';
 const flags=[];
 if(/ (?:bez pl|no pl|brak pl|bez polskiej wersji|bez polskiego lektora i polskich napisow) /.test(s))return 'Bez PL';
 s=s.replace(/ (?:bez|brak) (?:polskich )?napisow(?: pl)? /g,()=>{flags.push('Bez napisów PL');return ' '})
 .replace(/ (?:bez|brak) (?:polskiego )?lektora(?: pl)? /g,()=>{flags.push('Bez lektora PL');return ' '});
 if(/ (?:lektor(?: pl| polski)?|lek pl|pl lek|pllek|lekpl|lektorpl|pllektor|polski lektor) /.test(s))flags.push('Lektor PL');
 if(/ (?:napisy(?: pl| polskie)?|polskie napisy|napisypl|plnapisy|sub(?:s|bed)? pl|pl sub(?:s|bed)?|plsub(?:s|bed)?|subs?pl|pl nap|nap pl) /.test(s))flags.push('Napisy PL');
 if(/ (?:dubbing(?: pl| polski)?|dub pl|pl dub|dubpl|pldub|dubbingpl|pldubbing) /.test(s))flags.push('Dubbing PL');
 if(/ (?:polski audio|polish audio|audio pl|pl audio|polski oryginal) /.test(s))flags.push('Audio PL');
 return flags.join(' + ')||(/ (?:pl|pol|polish|multi pl|multipl) /.test(s)?'PL · typ nieznany':'Język nieznany')
}
function watchDraw(f,row,on,tv=false){if(tv)return tvWishDraw(f,row,on);
 const box=$(tv?'tvEx'+f.id:'watchEx'+f.id);if(!box)return;
 const [v,t,wszystkie=[]]=row||[-1,0,[]],versions=wszystkie.filter(zyWydanie);
 box.scanTime=t;const label=!on?'Ustawienia → API → Ex-Torrenty':v<0?'Nie sprawdzono':v===0?'Brak dopasowania':!versions.length&&wszystkie.length?'Brak wydań dla wybranych filtrów':v===1?'Możliwe dopasowanie':'Zgodny tytuł i rok';
 const key=JSON.stringify([on,row,$('zyJakosc').value,$('zyJezyk').value]);if(box.exKey===key)return;box.exKey=key;
 box.replaceChildren(el('div',{className:'kiDost '+(v===2?'bez':v===1?'sklep':''),textContent:'Ex-Torrenty · '+label+(t?' · '+tekstDaty(t*1000):'')}));
 const link=tv?el('a',{}):(box.openLink||= $('exView'+f.id));
 if(link){link.hidden=true;link.removeAttribute('href')}
 if(!versions.length)return;
 versions.sort((a,b)=>b.seeds-a.seeds||(b.pub||0)-(a.pub||0));
 const version=el('select',{style:'max-width:100%;width:100%',title:'Wydanie'},...versions.map((r,i)=>el('option',{value:i,textContent:(r.level===1?'Możliwe · ':'')+exLang(r.name)+' · '+r.quality+' · '+(r.size/1073741824).toFixed(2)+' GiB · seedów '+r.seeds+' · '+(r.pub?'Dodano '+new Date(r.pub*1000).toLocaleString('pl-PL',{dateStyle:'short',timeStyle:'short',timeZone:'Europe/Warsaw'}):'Brak daty')})));
 const name=el('small',{}),btn=el('button',{type:'button',textContent:'Pobierz'});
 const language=el('small',{title:'Na podstawie nazwy wydania. Sprawdź szczegóły w serwisie.'});
 const keep=versions.findIndex(r=>r.id===box.exId);if(keep>=0)version.selectedIndex=keep;
 version.onchange=()=>{
 const r=versions[version.value];box.exId=r.id;name.textContent=r.name;
 const badge=box.firstElementChild;badge.classList.remove('releaseStatus');delete badge.dataset.render;
 badge.className='kiDost '+(r.level===2?'bez':'sklep');
 badge.textContent='Ex-Torrenty · '+(r.level===2?(f.id<0?'Zgodny tytuł serialu':'Zgodny tytuł i rok'):'Możliwe dopasowanie')+(t?' · '+tekstDaty(t*1000):'');
 language.textContent='Wersja według nazwy · '+exLang(r.name)+(r.pub?' · Dodano '+new Date(r.pub*1000).toLocaleString('pl-PL',{timeZone:'Europe/Warsaw'}):'');
 if(link&&Number.isSafeInteger(r.id)&&r.id>0){link.href='https://ex-torrenty.org/torrent/'+r.id;link.hidden=false;link.title=r.name}
 };version.onchange();
 btn.onclick=()=>{
 const r=versions[version.value],tags=dane.tagi.filter(t=>t.hotfolder);
 if(!tags.length)return powiedz('Włącz hotfolder w ustawieniach tagów.',true);
 const dialog=el('dialog',{style:'max-width:min(92vw,540px);overflow-wrap:anywhere'});
 const tag=el('select',{style:'max-width:100%'},el('option',{value:'',textContent:'Wybierz tag i folder'}),...tags.map(t=>el('option',{value:t.tag,textContent:t.tag+' → '+t.cel})));
 const cancel=el('button',{textContent:'Anuluj'}),ok=el('button',{textContent:'Dodaj do qBittorrent',disabled:true}),msg=el('p',{});
 tag.onchange=()=>ok.disabled=!tag.value;
 cancel.onclick=()=>dialog.close();dialog.onclose=()=>dialog.remove();
 ok.onclick=async()=>{if(!tag.value)return;ok.disabled=tag.disabled=cancel.disabled=true;
 try{const res=await api('kino-ex-dodaj',{film:f.id,release:r.id,tag:tag.value});dialog.close();powiedz(res.ok)}
 catch(e){msg.textContent=e.message;ok.disabled=tag.disabled=cancel.disabled=false}};
 dialog.append(el('h2',{textContent:f.tytul}),el('p',{textContent:r.name}),el('p',{textContent:'Sprawdź wydanie i folder. Jakość odczytano z nazwy. Pobieraj tylko materiały, do których masz prawa.'}),tag,msg,el('div',{className:'rzad'},cancel,ok));
 document.body.append(dialog);dialog.showModal()
 };
 const button=(k,t,fn)=>{const b=el('button',{type:'button',textContent:t,onclick:fn});b.dataset.a=k;b.dataset.tv='lz'+f.id+'-'+k;return b};
const caption=r=>exLang(r.name)+' · '+(r.quality||'—')+' · '+(r.size/1073741824).toFixed(2).replace('.',',')+' GiB · '+r.seeds+' seedów';
const pick=button('wyd','',()=>tvChoices(f.tytul,versions.map(caption),version.selectedIndex,i=>{version.selectedIndex=i;version.onchange()}));
const details=button('opis','› Szczegóły wydania',()=>{name.hidden=!name.hidden});
name.hidden=true;
const change=version.onchange;version.onchange=()=>{change();releaseHeader(f,box.prefs,tv);const r=versions[version.value];pick.textContent=caption(r)+'  ▾';language.textContent=r.pub?'Dodano '+tekstDaty(r.pub*1000):''};version.onchange();
btn.dataset.tv='lz'+f.id+'-pob';btn.dataset.a='pob';btn.classList.add('exBlue');
if(tv)btn.onclick=()=>tvDownload(f,versions[version.value]);
if(!tv)for(let i=0;i<versions.length;i++)version.options[i].textContent=caption(versions[i]);btn.prepend(ikona('pobierz'));const open=tv?button('str','Otwórz na stronie ↗',()=>tvLink(link.href)):link;
if(open)open.textContent='Otwórz na stronie ↗';
box.classList.add('exBox');
box.append(el('div',{className:'exBar'},tv?pick:version,open||'',btn),el('div',{className:'exFoot'},details,language),name)
}
function watchSummary(x){
 const box=$('scanSummary'),data=x.newByDay||{};
 const key=JSON.stringify([x.last,data]);if(box.dataset.key===key)return;
 box.dataset.key=key;
 let total=0;const rows=[];
 const plural=(n,one,few,many)=>n+' '+(n===1?one:n%10>=2&&n%10<=4&&!(n%100>=12&&n%100<=14)?few:many);
 for(const f of watchFilms){
  const days=data[f.id];if(!days?.length)continue;
  const count=days.reduce((a,d)=>a+d[1],0);total+=count;
  const dates=days.map(([day,n])=>(day?day.split('-').reverse().join('.'):'Brak daty')+' · '+plural(n,'wydanie','wydania','wydań')).join('   /   ');
  rows.push(el('div',{style:'padding:9px 0;border-top:1px solid #ffffff15'},
    el('div',{className:'rzad',style:'justify-content:space-between;flex-wrap:wrap;gap:6px'},
     el('strong',{textContent:f.tytul,style:'overflow-wrap:anywhere'}),
     el('span',{style:'color:var(--neon)',textContent:plural(count,'torrent','torrenty','torrentów')})),
    el('small',{textContent:dates})))
 }
 const toggle=$('scanToggle');
 toggle.disabled=!total;
 toggle.textContent='Nowe torrenty · '+total+(total?'  ▾':'');
 toggle.title='Nowe wydania w ostatnim pełnym skanie';
 toggle.setAttribute('aria-controls','scanSummary');
 function expand(open){
  box.hidden=!open;toggle.setAttribute('aria-expanded',String(open));
  toggle.textContent='Nowe torrenty · '+total+(total?(open?'  ▴':'  ▾'):'')
 }
 toggle.onclick=()=>expand(box.hidden);
 expand(total>0&&!box.hidden);
 box.replaceChildren(...rows,el('small',{textContent:'Daty publikacji w Ex-Torrenty'}));
}
async function watchLoad(start=false){
 clearTimeout(watchTimer);const n=++watchSeq,b=$('watchScan'),info=$('watchInfo');if(!b)return;
 b.disabled=true;
 try{
 const x=(await api('kino-ex',{start,scope:'watch',watch:watchFilms.map(f=>f.id)})).ok;watchWynik=x;
 const prefs=(await api('notify-settings',{})).ok;
 if(n!==watchSeq||kiW!=='chce')return;
 $('ntTiming').textContent=ntInterval(prefs.hours);
 watchSummary(x);
 for(const f of watchFilms)ntFilm(f,prefs);
 for(const f of watchFilms){watchDraw(f,x.results[f.id],x.enabled);releaseHeader(f,prefs,false)}
 zyFiltrStan();const total=x.total||watchFilms.length,done=Math.min(x.done||0,total);
 const pct=total?Math.round(done*100/total):0;
 $('watchTrack').hidden=!x.busy;
 $('watchCount').textContent=x.busy?done+' z '+total+' · '+pct+'%':'';
 $('watchFill').style.width=pct+'%';
 $('watchTrack').setAttribute('aria-valuenow',pct);
 const last=x.last?'Ostatni skan '+tekstDaty(x.last*1000).slice(0,16):'';
 info.textContent=x.busy?(x.message.startsWith('Czekam')?x.message:'Skanowanie…'):
  ((!x.message||x.message.startsWith('Sprawdzono tytułów'))?last:x.message)+(x.wait?' · ponów za '+x.wait+' s':'');
 b.disabled=!watchFilms.length||!x.enabled||x.busy||!!x.wait;
 watchTimer=setTimeout(()=>{if(kiW==='chce'&&!b.closest('[hidden]')&&b.isConnected)watchLoad()},x.busy?1000:x.wait?5000:60000)
 }catch(e){if(n!==watchSeq||!b.isConnected)return;info.textContent=e.message;b.disabled=false;$('watchTrack').hidden=true;$('watchCount').textContent=''}
}
async function watchEnglish(list){
 for(let i=0;i<list.length;i+=20){
  if(list!==watchFilms||kiW!=='chce')return;
  const rows=list.slice(i,i+20);
  try{
   const names=(await api('kino-en',{ids:rows.map(f=>f.id)})).ok;
   if(list!==watchFilms||kiW!=='chce')return;
   for(const f of rows){
    const node=$('watchEn'+f.id),en=names[f.id];
    if(node&&en&&en.localeCompare(f.tytul,'en',{sensitivity:'accent'})!==0)node.textContent=en;
   }
  }catch(e){powiedz('Nie udało się wczytać angielskich tytułów.',true);return}
 }
}
function watchInit(l){
 clearTimeout(watchTimer);if(kiW!=='chce')return;
 watchFilms=l;watchEnglish(l);
 const b=el('button',{type:'button',disabled:true,id:'watchScan',textContent:'Sprawdź dostępność'});b.onclick=()=>watchLoad(true);
 const track=el('div',{className:'watchTrack',id:'watchTrack'},el('div',{id:'watchFill',style:'width:0%'}));
 track.setAttribute('role','progressbar');track.setAttribute('aria-label','Postęp skanowania Ex-Torrenty');track.setAttribute('aria-valuenow','0');
 track.hidden=true;
 $('kiMoje').prepend(el('section',{className:'watchPanel'},
  el('div',{className:'scanBar'},el('strong',{className:'scanBrand'},zyLogo()),
   el('small',{id:'ntTiming',title:'Skan obejmuje tylko tytuły z listy życzeń'}),
   el('small',{id:'watchInfo',role:'status'}),el('span',{id:'watchCount'}),
   el('button',{id:'scanToggle',type:'button',disabled:true,textContent:'Nowe torrenty · …'}),b),
  track,el('div',{id:'scanSummary',hidden:true})));
 watchLoad()
}
function kiKartaMoja(f){const g=f.gdzie,{mine,free}=myOffers(g),wiesci=f.wiesci.filter(w=>!w.tekst.includes('jest już w abonamencie: ')||w.tekst.split('jest już w abonamencie: ').pop().split(', ').every(n=>mine.includes(n))),link=(n,h)=>el('a',{href:h,target:'_blank',rel:'noopener noreferrer',textContent:n}),znak=(k,t)=>el('span',{className:'fkZnak '+k,textContent:t}),otworz=()=>f.id<0?window.open(titleLink(f),'_blank','noopener,noreferrer'):kiOtworz(f);
const tytul=el('button',{type:'button',textContent:f.tytul,title:'Szczegóły'}),usun=el('button',{type:'button',className:'usun',textContent:'Usuń z listy'}),rozwin=(k,s,...d)=>el('details',{className:k},el('summary',{},...s),el('div',{className:'fkMenu'},...d));
tytul.onclick=otworz;usun.onclick=()=>akcja(usun,()=>kiOznacz(f,''));
const dzwonek=rozwin('fkDzwonek',[ikona('dzwonek'),...(f.nowe?[el('b',{title:'Nowe'})]:[]),'Powiadomienia'],el('div',{id:'notice'+f.id}),...(wiesci.length?wiesci.slice(0,5).map(w=>el('p',{},w.tekst,el('small',{textContent:tekstDaty(w.t*1000).slice(0,16)}))):[el('p',{textContent:'Nie ma jeszcze wiadomości o dostępności tego tytułu.'})]));
const wiecej=rozwin('fkWiecej',['•••'],link('Strona w TMDB',titleLink(f)),link('Gdzie obejrzeć',kiOgladaj(f)),usun);wiecej.firstChild.setAttribute('aria-label','Więcej: '+f.tytul);
const znaki=[...(f.mam?[znak('mam','✓ W Jellyfin')]:[]),...mine.map(n=>znak('abo','✓ '+n+' w abonamencie')),...free.map(n=>znak('mam','✓ '+n+' za darmo')),...(!g?[znak('','Czeka na sprawdzenie')]:[])];
if(!znaki.length)znaki.push(znak('',g.etap?'Brak na Twoich platformach':'Jeszcze niedostępny'));
const daty=kiGdzie(g&&{...g,abonament:[],darmowe:[],sklep:[]}).replace(/^Jeszcze niedostępny(\. )?/,'');
return el('div',{className:'fk filmRef'+(f.nowe?' nowy':'')},el('div',{className:'fkPlakat'},kiPlakat(f)),el('div',{className:'fkTresc'},
el('div',{className:'fkGora'},el('div',{className:'fkNazwa'},tytul,f.data?el('span',{textContent:'('+f.data.slice(0,4)+')'}):'',el('small',{id:'watchEn'+f.id,lang:'en',title:'Tytuł angielski według TMDB'})),el('div',{className:'fkAkcje'},dzwonek,wiecej)),
el('div',{className:'fkZnaki'},...znaki),el('p',{className:'fkOpis',textContent:[f.id<0?'Serial':'Film',g?.premiera?'premiera w Polsce '+kiDzien(g.premiera):f.data?'premiera '+kiDzien(f.data):'',daty].filter(Boolean).join(' · ')}),
el('div',{className:'fkInne'},watchBox(f),el('a',{id:'exView'+f.id,hidden:true,target:'_blank',rel:'noopener noreferrer',textContent:'Otwórz na Ex-Torrenty ↗',style:'padding:7px 9px;border:1px solid currentColor;border-radius:7px;font-size:12px;text-align:center'}))))}
function kiRzad(f){if(f.stan==='chce')return kiKartaMoja(f);const t=el('button',{type:'button',className:'kiTytulB',textContent:f.tytul}),g=f.gdzie,o=watchBadge(f),desc=kiGdzie(g);t.onclick=()=>f.id<0?window.open(titleLink(f),'_blank','noopener,noreferrer'):kiOtworz(f);
const b=el('button',{type:'button',textContent:f.stan=='chce'?'Usuń z listy':'Przywróć'});b.onclick=()=>akcja(b,()=>kiOznacz(f,''));return el('div',{className:'kiRzad'+(f.stan==='chce'?' watchRow':'')+(f.nowe?' nowy':'')},f.stan==='chce'?el('div',{className:'watchPoster'},kiPlakat(f),f.id>0?kiTrailer(f):''):kiPlakat(f),el('div',{},t,f.stan==='chce'?el('small',{id:'watchEn'+f.id,lang:'en',title:'Tytuł angielski według TMDB',style:'color:#9baec5;font-size:12px;font-style:italic;line-height:1.45;overflow-wrap:anywhere'}):'',o,el('small',{textContent:(f.id<0?'Serial':'Film')+(f.data?' · '+kiDzien(f.data):'')}),f.stan=='chce'&&desc?el('small',{textContent:desc+'.'}):'',f.stan==='chce'?el('div',{},el('div',{id:'notice'+f.id}),watchBox(f)):'',...f.wiesci.filter(w=>!w.tekst.includes('jest już w abonamencie: ')||w.tekst.split('jest już w abonamencie: ').pop().split(', ').every(n=>myOffers(g).mine.includes(n))).slice(0,3).map(w=>el('small',{textContent:'🔔 '+tekstDaty(w.t*1000).slice(0,16)+' '+w.tekst}))),f.stan==='chce'?el('div',{style:'display:flex;flex-direction:column;gap:8px;align-items:stretch'},el('a',{id:'exView'+f.id,hidden:true,target:'_blank',rel:'noopener noreferrer',textContent:'Otwórz na Ex-Torrenty ↗',style:'padding:7px 9px;border:1px solid currentColor;border-radius:7px;font-size:12px;text-align:center'}),b):b)}
async function kiMojeRysuj(){const nr=++kiMojeNr,w=kiW;if(!$('kiMoje').childElementCount)$('kiMoje').textContent='Wczytuję filmy…';const d=(await api('kino-moje',{widziane:w=='chce'})).ok;if(nr!=kiMojeNr||w!=kiW)return;kiPlat=d.platformy;kiLiczby(d);
const l=d.filmy.filter(f=>f.stan==w&&f.id>0).sort((a,b)=>b.nowe-a.nowe||(w=='chce'?myOffers(b.gdzie).rank-myOffers(a.gdzie).rank:0)||b.data.localeCompare(a.data)),s=el('button',{type:'button',textContent:'Odśwież streaming'}),ost=Math.max(0,...l.map(f=>f.sprawdzono||0));s.onclick=()=>akcja(s,async()=>{const r=await api('kino-sprawdz',{});await kiMojeRysuj();powiedz(r.ok)});
$('kiMoje').replaceChildren(el('section',{},...(l.length?l.map(kiRzad):[el('p',{textContent:w=='chce'?'Lista jest pusta. Wpisz tytuł filmu u góry albo wybierz „Lista życzeń” przy filmie w Szukaj filmów.':'Nie ignorujesz żadnego filmu.'})]),...(w=='chce'?[el('h2',{textContent:'Platformy streamingowe'}),el('p',{},'Częstotliwość ustawisz w Ustawienia → Harmonogramy → Media. ',d.mail?'Powiadomienia przychodzą też mailem.':el('span',{},'Maile są wyłączone, włączysz je w ',el('a',{href:'#ustawienia/email',textContent:'Ustawieniach'}),'.')),el('div',{className:'rzad',style:'margin-bottom:10px'},s,el('small',{textContent:ost?'Ostatnio sprawdzono: '+tekstDaty(ost*1000).slice(0,16):''}))]:[el('p',{textContent:'Tych filmów nie ma na liście według miesięcy. „Przywróć” sprawi, że znowu się tam pojawią.'})])));watchInit(l)}
