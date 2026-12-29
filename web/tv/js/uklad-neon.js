// ---------- uklad Neon: menu z lewej, baner filmu, karty (wyglad: tv/css/uklad-neon.css) ----------
// Elementy powstaja przy pierwszym wlaczeniu trybu telewizora, wiec telefon i komputer ich nie maja.
// Klase tv ustawia tryb() razem z rozpoznaniem telefonu; wczesniej ekran() jeszcze nie wie, ze to telefon.
const tvNeon=()=>ekran()=='tv'&&document.documentElement.classList.contains('tv');
const neFilmy=new Map(),NE_BEZ=['Horror','Thriller'];let neMoje=null,neNr=0;
function neBuduj(){if($('neMarka'))return;const m=el('div',{id:'neMarka'});m.append($('neMarkaT').content.cloneNode(true));$('tvMenu').before(m);$('tvMenu').after(el('div',{id:'neStan'}));
$('tvBib').prepend(el('section',{id:'neBaner'}),el('section',{id:'neDalej'}),el('h2',{id:'neTytul',textContent:'Biblioteka'}))}
// Karta i wiersz filmu; te same dane co w pozostalych ukladach.
const neCzas=f=>f.minuty?jfMin(f.minuty*60):'',neOceny=f=>el('span',{className:'neOc'},...tvOceny(f).map(t=>el('span',{className:t[0]=='★'?'neGw':'neKr',textContent:t}))),neSerce=f=>bibliotekaM.stan.moje.ulubione.includes(f.id)?el('span',{className:'neSe'},tvIk(JF_IK.serce)):'';
function neKarta(k,src,f){const b=el('button',{type:'button',className:'tvP neK'},el('span',{className:'im'},tvObraz(src),f.jakosc?el('span',{className:'neJ',textContent:f.jakosc}):'',neSerce(f)),el('b',{textContent:f.tytul}),el('small',{textContent:[f.rok,f.serial?bOdc(f):neCzas(f)].filter(Boolean).join(' • ')}),neOceny(f));b.dataset.tv=k;return b}
function neWiersz(k,src,f){const b=el('button',{type:'button',className:'tvL neW'},tvObraz(src),el('span',{className:'tvO'},el('b',{},el('span',{textContent:f.tytul}),f.jakosc?el('span',{className:'neJ',textContent:f.jakosc}):''),el('small',{},[f.rok,f.serial?bOdc(f):neCzas(f),(f.gatunki||[]).map(g=>(TV_GAT[g]||[g])[0]).join(', ')].filter(Boolean).join(' • ')+' • ',el('i',{textContent:GB(f.rozmiar)}))),neOceny(f),el('span',{className:'neGr'},tvIk(JF_IK.graj)));b.dataset.tv=k;return b}
// Wyrozniony film: codziennie inny, dobrze oceniany, bez horrorow i thrillerow, bo telewizora uzywaja tez dzieci.
function neWybrany(){const F=bFilmy().filter(f=>f.id&&!(f.gatunki||[]).some(g=>NE_BEZ.includes(g))),d=F.filter(f=>f.ocena>=7),l=(d.length?d:F).sort((a,b)=>a.id<b.id?-1:1),t=new Date();return l[Math.floor((t-t.getTimezoneOffset()*6e4)/864e5)%l.length]}
async function neOpis(id){if(!neFilmy.has(id))neFilmy.set(id,(await api('jf-film',{id})).ok);return neFilmy.get(id)}
function neBaner(f,x){const g=[],b=(k,ik,t,klik,kl)=>{const p=jfB(ik,t,klik,kl);p.dataset.tv=k;g.push(p)},w=x&&(x.wersje||[])[0];
if(ODTWARZA&&w){const o={wersja:w.id,audio:w.audio_nr,napisy:w.napisy_nr??-1};b('ne-graj','graj',x.pozycja>5?'Wznów od '+jfC(x.pozycja):'Odtwórz',()=>jfGraj(x.id,x.pozycja>5?{...o,pozycja:x.pozycja}:o),'glowny')}b('ne-wiecej','info','Szczegóły',()=>tvPokazFilm(f));
const tlo=el('div',{className:'neTlo'});if(x&&x.tlo)tlo.style.backgroundImage='url("'+jfObraz(f.id,'Backdrop',1920)+'")';
tvWstaw('neBaner',tlo,el('div',{},el('p',{className:'neZnak',textContent:'Wyróżniony film'}),el('h1',{textContent:f.tytul}),el('div',{className:'neMeta'},...[f.rok&&el('span',{textContent:f.rok}),f.jakosc&&el('span',{className:'neJ',textContent:f.jakosc}),(f.gatunki||[]).length&&el('span',{textContent:f.gatunki.slice(0,3).map(g=>(TV_GAT[g]||[g])[0]).join(' / ')}),neOceny(f)].filter(Boolean)),el('p',{className:'neOpis',textContent:x?x.opis:''}),el('div',{className:'neGuz'},...g)))}
function neTrwa(l){$('neDalej').hidden=!l.length;if(!l.length)return $('neDalej').replaceChildren();
tvWstaw('neDalej',el('h2',{},tvIk(JF_IK.graj),el('span',{textContent:'Kontynuuj oglądanie'}),el('small',{textContent:l.length})),el('div',{},...l.map(([f,x])=>{const o=x&&(x.odcinki||[]).find(i=>i.id==x.nastepny)||x,z=o&&o.dlugosc?o.dlugosc-o.pozycja:0;
const b=el('button',{type:'button',className:'neD'},el('span',{className:'im'},tvObraz(x&&x.tlo?jfObraz(f.id,'Backdrop',480):'/api/plakat/'+f.id),el('span',{className:'neGr'},tvIk(JF_IK.graj))),el('span',{},el('b',{textContent:f.tytul}),el('small',{textContent:[o&&o!=x&&jfOdcN(o),z>0&&'Pozostało '+jfMin(z),f.jakosc].filter(Boolean).join(' • ')}),o&&o.pozycja?jfPasek(o):''));b.dataset.tv='ne-d'+f.id;b.onclick=()=>tvPokazFilm(f);return b})))}
async function neBiblioteka(){if(!tvNeon()||tvStr!='biblioteka'||!bibl())return;neBuduj();const nr=++neNr,{moje}=bibliotekaM.stan,l=ODTWARZA?moje.trwa.map(bPoId).filter(Boolean).slice(0,4):[],f=neWybrany();
if(neMoje!=moje){neMoje=moje;for(const i of moje.trwa)neFilmy.delete(i)}
$('neBaner').hidden=!f;if(f&&$('neBaner').dataset.f!=f.id){$('neBaner').dataset.f=f.id;neBaner(f)}
const x=await Promise.all([f,...l].map(i=>i?neOpis(i.id).catch(()=>null):null));if(nr!=neNr)return;if(f)neBaner(f,x[0]);neTrwa(l.map((i,n)=>[i,x[n+1]]))}
widok('tv',bibliotekaM,()=>{neBiblioteka()});
widok('tv',dyskiM,({dyski:l,brakFilmow})=>{if(!tvNeon())return;neBuduj();$('neStan').classList.toggle('zle',brakFilmow);$('neStan').replaceChildren(el('i',{}),el('span',{},el('b',{textContent:brakFilmow?'Dysk z filmami odłączony':'Zajęte miejsce na dyskach'}),el('small',{textContent:l.map(d=>telDyskNazwa(d)+' '+d.procent+'%').join(' • ')})))});
odpytuj(3000,()=>tvNeon()&&!profilDziecko(),dyskiOdswiez);
function neWlacz(){if(!tvNeon())return;neBuduj();if($('panel').hidden)return;tvUzyte.bib='';widokiRysuj();if(!profilDziecko())dyskiOdswiez()}
new MutationObserver(neWlacz).observe(document.documentElement,{attributes:true,attributeFilter:['class']});
// Menu jest rozsuniete tylko wtedy, gdy zaznaczony jest jego przycisk; polozenie kursora nie ma znaczenia.
document.addEventListener('focusin',e=>$('tv').classList.toggle('neOtwarte',$('tvMenu').contains(e.target)));
$('tvMenu').addEventListener('focusout',e=>{if(!e.relatedTarget&&document.hasFocus())$('tv').classList.remove('neOtwarte')});
// ---------- pilot ----------
function tvLayoutFirst(){return nePola()[0]||$('tvWersja')}
function tvLayoutMove(d,e){if(document.querySelector('dialog[open]')||document.documentElement.classList.contains('pion'))return false;return neRuch(d,e)&&(e?.preventDefault(),true)}
const nePola=()=>[...$('tvTresc').querySelectorAll('button:not(:disabled),[tabindex="0"],input:not([type=hidden])')].filter(x=>x.offsetWidth&&x.offsetHeight&&!x.closest('[hidden]'));
const neWid=l=>l.filter(x=>x&&x.offsetWidth),neRzedy=()=>[[...$('neBaner').querySelectorAll('button')],[...$('neDalej').querySelectorAll('button')],[$('tvBibQ'),$('tvSortB'),...$('tvWid').children],[...$('tvKat').children]].map(neWid).filter(r=>r.length);
function neFok(x,e){if(x&&x.closest('#neBaner,#neDalej')){x.focus({preventScroll:true});$('tvBib').scrollTo({top:0,behavior:e&&e.repeat?'auto':'smooth'})}else if(x)tvFok(x,e)}
function neTresc(e){const b=tvStr=='wish'?$('tvScan'):tvStr=='kino'?(tvKw?tvFiPocz():tvKwB()):tvStr=='biblioteka'?$('tvBib').scrollTop>300&&tvBibF()||neRzedy()[0]?.[0]:tvStr=='pulpit'?$('tvPulpit').querySelector('.tvT>button,.tvP'):tvLayoutFirst();neFok(b||tvLayoutFirst(),e)}
// Sasiedni przycisk z pominieciem ukrytych (profil ograniczony nie widzi wszystkich).
function neObok(a,w){do a=w>0?a.nextElementSibling:a.previousElementSibling;while(a&&!a.offsetWidth);return a}
function neRuch(d,e){const a=document.activeElement,w=d=='ArrowDown'||d=='ArrowRight'?1:-1,pion=d=='ArrowUp'||d=='ArrowDown',gora=()=>$('tvTryb').lastElementChild.focus();if(!a||!$('tv').contains(a))return false;
if(a.closest('#tvMenu')){if(pion)(neObok(a,w)||w>0&&$('tvWersja')||a).focus();else if(w>0)neTresc(e);return true}
if(a.closest('#tvTryb')){if(d=='ArrowDown')neTresc(e);else if(!pion)(neObok(a,w)||w<0&&tvMenuB()||a).focus();return true}
if(a.id=='tvWersja'){if(d=='ArrowLeft'){tvMenuB().focus();return true}if(d=='ArrowUp'&&tvStr=='biblioteka'){neFok(tvBibF()||neRzedy()[0]?.[0],e);return true}return false}
if(!a.closest('#tvTresc'))return false;
if(a.closest('#tvBib')){const kat=()=>$('tvKat').querySelector('[aria-pressed=true]')||$('tvKat').firstElementChild;
if(a.closest('#tvBibS')){tvBibO=a.dataset.tv;const l=[...$('tvBibS').children],n=tvBibU.wid=='lista'?1:4,i=l.indexOf(a),k=i+w*(pion?n:1);if(!pion){if(w<0&&i%n==0)tvMenuB().focus();else if(!(w>0&&i%n==n-1)&&l[k])tvFok(l[k],e)}else if(k<0)tvFok(kat(),e);else tvFok(l[k]||(Math.floor(i/n)<Math.floor((l.length-1)/n)?l[l.length-1]:$('tvWersja')),e);return true}
const R=neRzedy(),y=R.findIndex(r=>r.includes(a));if(y<0)return false;if(!pion){const b=R[y][R[y].indexOf(a)+w];if(b)neFok(b,e);else if(w<0)tvMenuB().focus();return true}
const r=R[y+w];if(!r){w<0?gora():tvFok(tvBibF()||$('tvWersja'),e);return true}const A=a.getBoundingClientRect(),od=b=>{const B=b.getBoundingClientRect();return Math.abs(B.left-A.left)};neFok(r[0].closest('#tvKat')?kat():r.reduce((p,b)=>od(b)<od(p)?b:p),e);return true}
// Pozostale zakladki maja wlasne przejscia; tu tylko wyjscie do menu z lewej i do przyciskow u gory.
if(d=='ArrowLeft'||d=='ArrowUp'){const A=a.getBoundingClientRect();if(!nePola().some(x=>{if(x==a)return false;const B=x.getBoundingClientRect();return pion?B.bottom<=A.top+3:B.right<=A.left+3})){pion?gora():tvMenuB().focus();return true}}
return false}
neWlacz();
