function tvStrona(){tvBackgroundLoad();
 const s=['biblioteka','kino','wish','setup'].includes(ktora())?ktora():'pulpit',a=document.activeElement,nowa=s!=tvStr;
 tvStr=s;
 for(const[n,i]of[['pulpit','tvPulpit'],['biblioteka','tvBib'],['setup','tvSetup']])$(i).hidden=n!=s;
 tvKwPokaz(s=='wish'?'moje':nowa?'':tvKw);
 tvMenuSync();$('tvTresc').scrollTop=0;
 if(!a||a==document.body||!$('tv').contains(a))tvMenuB().focus();
 if(s=='pulpit'){if(nowa)$('tvPulpit').scrollTop=0;torrenty();historia().catch(()=>{});pulpit().catch(()=>{})}
 else if(s=='biblioteka')tvBiblioteka();
 else if(s=='setup')tvSetupEnter();
 else{
  let p=null;try{p=nowa&&JSON.parse(sessionStorage.getItem('tvPowrot'));sessionStorage.removeItem('tvPowrot')}catch{}
  if(s=='wish'){if(p&&p[0]=='moje')return tvLzOtworz(p[1]);return tvLzRysuj()}
  if(p&&p[0]){pulpit().catch(()=>{});if(p[0]=='moje')return tvIdz('wish');tvKwO=p[0];tvKwOtworz(p[0])}
 }
}
const tvMenuB=()=>document.querySelector('#tvMenu [aria-current]')||$('tvMenu').firstElementChild;
function tvWideMenu(){return !!document.querySelector('.tv:not(.pion) #tvMenu')}
function tvMenuSync(){const s=TEL&&tvStr=='wish'?'kino':tvStr;for(const b of $('tvMenu').children)b.dataset.tv=='m-'+s?b.setAttribute('aria-current','page'):b.removeAttribute('aria-current')}
function tvIdz(s){if(s==tvStr)return;history.replaceState(null,'','#'+s);strona()}
function tvWroc(){const o=[...document.querySelectorAll('dialog[open]')].pop(),e=tvOst&&(o||$('tv')).querySelector('[data-tv="'+CSS.escape(tvOst)+'"]');(e&&e.offsetWidth?e:o?o.querySelector('button')||o:tvMenuB()).focus()}
let tvTorO='',tvPobO='';const tvBibF=()=>tvBibO&&$('tvBibS').querySelector('[data-tv="'+CSS.escape(tvBibO)+'"]')||$('tvBibS').firstElementChild;
function tvRuch(d,e){if(tvLayoutMove(d,e))return;if(tvStr==='setup'&&!document.querySelector('dialog[open]')&&tvSetupMove(d,e))return;const ex=document.querySelector('.exDialog[open]');if(ex){const b=[...ex.querySelectorAll('button')];b[b.indexOf(document.activeElement)+(['ArrowDown','ArrowRight'].includes(d)?1:-1)]?.focus();return}const o=[...document.querySelectorAll('dialog[open]')].pop(),r=o||($('panel').hidden?$('logowanie'):$('tv')),a=document.activeElement;if(!r.contains(a)||a==r)return $('panel').hidden?r.querySelector('input').focus():tvWroc();
if(!o&&a.closest('#tvTryb')){if(d=='ArrowDown')tvMenuB().focus();else{const b=d=='ArrowLeft'?a.previousElementSibling:d=='ArrowRight'?a.nextElementSibling:null;if(b)b.focus()}return}
const menu=!o&&a.closest('#tvMenu'),pion=d=='ArrowUp'||d=='ArrowDown',w=d=='ArrowDown'||d=='ArrowRight'?1:-1,A=a.getBoundingClientRect();
if(menu){if(!pion){const b=w>0?a.nextElementSibling:a.previousElementSibling;if(b){b.focus();tvIdz(b.dataset.tv.slice(2))}}else if(w>0){const b=tvStr=='wish'?$('tvScan'):tvStr=='kino'?(tvKw?tvFiPocz():tvKwB()):tvStr=='biblioteka'?tvBibF()||$('tvBibQ'):$('tvTresc').querySelector(':scope>:not([hidden]) :is(.tvT>button,.tvP)')||$('tvWersja');if(b)tvFok(b,e)}else $('tvTryb').lastElementChild.focus();return}
// Pulpit: przejscia sekcja po sekcji, niezalezne od trwajacego przewijania.
if(!o){const T=a.closest('.tvT'),P=a.closest('#tvPob'),pam=(e,k,s)=>k&&e.querySelector('[data-tv="'+CSS.escape(k)+'"]')||e.querySelector(s);
if(a.closest('#tvFi'))return tvFiRuch(a,d,w,pion,e);if(a.id=='tvWersja'&&d=='ArrowUp'&&tvStr=='kino'&&tvKw&&tvKw!='moje')return tvFok(tvFiKarta()||tvFiPocz(),e);
if(a.closest('#tvLz'))return tvLzRuch(a,d,w,pion,e);
if(a.closest('#tvKw')){tvKwO=a.dataset.kw;if(pion)return(w<0?tvMenuB():$('tvWersja')).focus();const b=w>0?a.nextElementSibling:a.previousElementSibling;return b&&b.focus()}
if(a.id=='tvWersja'&&d=='ArrowUp'&&tvStr=='kino'&&!tvKw)return tvKwB().focus();
if(a.closest('#tvBib')){const p=w>0?a.nextElementSibling:a.previousElementSibling,akt=()=>$('tvKat').querySelector('[aria-pressed=true]')||$('tvKat').firstElementChild,id=(b,x)=>b?tvFok(b,e):x&&x.focus();
if(a.closest('#tvKat'))return pion?id(p,w<0&&tvMenuB()):w>0?id(tvBibF()):0;
if(a.closest('#tvBibS')){tvBibO=a.dataset.tv;const l=[...$('tvBibS').children],n=tvBibU.wid=='lista'?1:4,i=l.indexOf(a),k=i+w*(pion?n:1);if(!pion)return w<0&&i%n==0?id(akt()):w>0&&i%n==n-1?0:id(l[k]);if(k<0)return $('tvSortB').focus();return id(l[k]||(Math.floor(i/n)<Math.floor((l.length-1)/n)?l[l.length-1]:null))}
if(pion)return w<0?tvMenuB().focus():id(tvBibF());const l=[$('tvBibQ'),$('tvSortB'),...$('tvWid').children],b=l[l.indexOf(a)+w];return b?b.focus():w<0?id(akt()):0}
if(T){tvTorO=a.dataset.tv;if(!pion){const b=w>0?T.lastElementChild:T.firstElementChild;if(b!=a)tvFok(b,e);return}const s=w>0?T.nextElementSibling:T.previousElementSibling;if(s)return tvFok(s.children[a==T.lastElementChild?1:0],e);if(w<0)return tvMenuB().focus();return tvFok(pam($('tvPob'),tvPobO,'.tvP')||$('tvWersja'),e)}
if(P){tvPobO=a.dataset.tv;if(!document.querySelector('.tv.pion')){
const cells=[...P.querySelectorAll('.tvP')],i=cells.indexOf(a),j=i+(pion?5:1)*w;
if(!pion&&Math.floor(i/5)!=Math.floor(j/5))return;
if(cells[j])return tvFok(cells[j],e);
if(pion&&w>0&&Math.floor(i/5)<Math.floor((cells.length-1)/5))return tvFok(cells.at(-1),e)
}if(!pion){const b=w>0?a.nextElementSibling:a.previousElementSibling;if(b)tvFok(b,e);return}if(w>0)return tvFok($('tvWersja'),e);const b=pam($('tvTor'),tvTorO,'.tvW');return b?tvFok(b,e):tvMenuB().focus()}
if(a.id=='tvWersja'&&d=='ArrowUp'&&tvStr=='pulpit'){const b=pam($('tvPob'),tvPobO,'.tvP');if(b)return tvFok(b,e)}}
// Szukanie: klawiatura zawija sie w pionie i w lewo, w prawo przechodzi do wynikow.
// Wersja: gora i dol przewijaja historie zmian, lewo i prawo wybieraja przycisk.
if(o&&o.id=='tvInfo'){if(pion)return $('tvHist').scrollBy({top:w*260,behavior:e.repeat?'auto':'smooth'});const B=[...o.querySelectorAll('button')],b=B[B.indexOf(a)+w];return b&&b.focus()}
if(o&&o.id=='tvSz'){const W=[...$('tvSzW').querySelectorAll('.tvP')],wyn=o.classList.contains('wyn');
if(a.closest('#tvKl')){tvSzK=a;const K=[...$('tvKl').children],rz=[...new Set(K.map(b=>b.offsetTop))],R=K.filter(b=>b.offsetTop==a.offsetTop);
if(pion){const y=rz[(rz.indexOf(a.offsetTop)+w+rz.length)%rz.length],s=a.offsetLeft+a.offsetWidth/2+2,od=b=>Math.abs(b.offsetLeft+b.offsetWidth/2-s);return K.filter(b=>b.offsetTop==y).reduce((p,b)=>od(b)<od(p)?b:p).focus()}
const b=R[R.indexOf(a)+w];if(b)b.focus();else if(w<0)R[R.length-1].focus();else if(W[0])tvFok(W[0],e);return}
if(a.closest('#tvSzG')){if(pion){if(w>0&&W[0])tvFok(W[0],e)}else{const b=w>0?a.nextElementSibling:a.previousElementSibling;if(b&&b.tagName=='BUTTON')b.focus()}return}
const i=W.indexOf(a),n=wyn?6:4,k=i+w*(pion?n:1);
if(wyn&&pion&&w>0&&i>=0&&Math.floor(i/n)===Math.floor((W.length-1)/n)){
 const cur=$('tvSzG').querySelector('[aria-current]');if(cur){const b=cur.nextElementSibling;b?.classList.contains('nrPage')?b.focus():cur.focus();return}
}if(i<0)return;if(!pion)return i%n==(w>0?n-1:0)?w<0&&!wyn&&(tvSzK||$('tvKl').firstChild).focus():W[k]&&tvFok(W[k],e);
if(k<0)return wyn&&($('tvSzG').querySelector('[aria-current]')||$('tvSzZm')).focus();const b=W[k]||(Math.floor(i/n)<Math.floor((W.length-1)/n)?W[W.length-1]:null);if(b)tvFok(b,e);return}
let naj=null,ile=1e9;for(const x of r.querySelectorAll('button,a[href],input,select,summary')){if(x==a||x.disabled||!x.offsetWidth||x.closest('#tvMenu,#tvStopa')||x.closest('details:not([open])')&&x.tagName!='SUMMARY')continue;const B=x.getBoundingClientRect(),
gl=pion?(w>0?B.top-A.bottom:A.top-B.bottom):(w>0?B.left-A.right:A.left-B.right),bok=pion?Math.max(0,B.left-A.right,A.left-B.right):Math.max(0,B.top-A.bottom+1,A.top-B.bottom+1),sr=pion?Math.abs(B.left+B.right-A.left-A.right)/2:Math.abs(B.top+B.bottom-A.top-A.bottom)/2;if(gl<-6||!pion&&bok)continue;const c=gl+bok*2+sr*.3;if(c<ile){ile=c;naj=x}}
if(naj&&o&&pion&&ile>o.clientHeight){o.scrollBy({top:w*220});if(o.scrollTop>0&&o.scrollTop+o.clientHeight<o.scrollHeight-2)return}if(!naj&&!o&&d=='ArrowDown'&&!$('panel').hidden&&a.id!='tvWersja')naj=$('tvWersja');if(naj)tvFok(naj,e);else if(o)o.scrollBy({top:pion?w*220:0,behavior:'smooth'});else if(pion&&w<0&&!$('panel').hidden){$('tvTresc').scrollTop=0;tvMenuB().focus()}}
function tvFok(x,e){x.focus({preventScroll:true});x.scrollIntoView({block:'center',inline:x.closest('#tvPob')?'nearest':'center',behavior:e&&e.repeat?'auto':'smooth'})}
// OK albo klikniecie na zakladce, ktora jest juz otwarta, wraca na jej poczatek.
let tvMenuP='';function tvPoczatek(){if(tvStr=='wish')return $('tvScan').focus();if(tvStr=='setup')return $('tvSetup').querySelector('button').focus();if(tvStr=='kino'&&tvKw)return tvKwWroc();if(tvStr=='biblioteka'&&tvKat){tvKat='';tvBibO='';tvBibRysuj();$('tvBibS').scrollTop=0}tvRuch(tvNeon()?'ArrowRight':'ArrowDown')}
// To samo na komputerze: menu wraca do pierwszej zakladki strony i na jej gore.
document.addEventListener('click',e=>{const a=!TV&&e.target.closest&&e.target.closest('nav a,#dolny a');if(!a||a.hash!='#'+ktora())return;if(a.hash=='#kino'&&(kiW!='miesiace'||!$('searchClear').hidden))document.querySelector('#kiWidoki [data-w=miesiace]').click();else if(a.hash=='#ustawienia')zakladka('alerty');scrollTo(0,0)});
// Komunikat musi byc widoczny takze nad otwartym oknem.
new MutationObserver(()=>{const k=$('komunikat');if((TV||pwOkno.open)&&!k.hidden&&document.querySelector('dialog[open]')){k.popover='manual';if(k.matches(':popover-open'))k.hidePopover();k.showPopover()}else if(k.hasAttribute('popover'))k.removeAttribute('popover')}).observe($('komunikat'),{attributes:true,attributeFilter:['hidden'],childList:true});
