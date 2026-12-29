// ---------- wpisywanie tytulu pilotem ----------
let tvSzNr=0,tvSzZ,tvSzBib=false,tvSzK=null,tvSzCz=false; // tvSzBib: szukanie tylko we wlasnej bibliotece
// Enter chowa klawiature i zostawia same wyniki; Wyjdz i Wstecz zamykaja szukanie.
const tvSzWyn=z=>$('tvSz').classList.toggle('wyn',z);
function tvSzDaj(...d){tvWstaw('tvSzW',...d);if(!tvSzCz)return;tvSzCz=false;const b=$('tvSzW').querySelector('.tvP');if(b&&document.activeElement==$('tvSzZm'))b.focus()}
function tvSzMoje(q){if(!q)return $('tvSzW').replaceChildren(el('p',{textContent:TEL?'Pokażę filmy i seriale z Twojej biblioteki.':'Wybieraj litery strzałkami i OK. Pokażę filmy i seriale z Twojej biblioteki.'}));
const l=bibliotekaLista({tytul:q});
tvSzDaj(...(l.length?l.map(f=>{const b=tvKafel('q'+f.folder+'/'+f.nazwa,f.id?'/api/plakat/'+f.id:'',f.tytul,[f.rok,f.serial?bOdc(f):f.jakosc].filter(Boolean).join(' · '));b.onclick=()=>tvPokazFilm(f);return b}):[el('p',{textContent:'Brak pasujących filmów.'})]));$('tvSzW').scrollTop=0}
function tvPages(page,pages,load){
 document.querySelectorAll('#tvSzG .nrPage').forEach(b=>b.remove());
 if(pages<2)return;
 const first=Math.max(1,Math.min(page-2,pages-4));
 for(let n=first;n<=Math.min(first+4,pages);n++){
 const b=el('button',{type:'button',className:'nrPage',textContent:String(n),onclick:()=>{if(n===page){$('tvSzW').querySelector('.tvP')?.focus();return}load(n)}});
 b.dataset.tv='page'+n;b.setAttribute('aria-label','Strona '+n+' z '+pages);if(n===page)b.setAttribute('aria-current','page');$('tvSzZm').before(b)
 }
}
function tvSzukaj(bib){tvSzBib=bib===true;tvTytul='';tvSzCz=false;tvSzWyn(false);const r=(od,page=1)=>{if(page===1)tvPages(1,1);$('tvSzT').textContent=tvTytul;clearTimeout(tvSzZ);const nr=++tvSzNr,q=tvTytul.trim();if(tvSzBib)return tvSzMoje(uprosc(q));if(q.length<2)return $('tvSzW').replaceChildren(el('p',{textContent:TEL?'Filmy pojawią się tutaj.':'Wybieraj litery strzałkami i OK. Filmy pojawią się tutaj.'}));tvSzZ=setTimeout(async()=>{try{const result=(await api('kino-szukaj',{q,type:tvKw=='vod'&&tvF.typ=='tv'?'tv':'movie',page,size:100})).ok,l=result.results;kiPlat=result.platformy||kiPlat;if(nr==tvSzNr){
tvPages(page,result.pages,n=>{$('tvSzZm').focus();tvSzCz=true;tvSzDaj(el('p',{textContent:'Wczytuję stronę '+n+'…'}));tvSzCz=true;r(true,n)});
$('tvSzW').scrollTop=0;tvSzDaj(...(l.length?l.map(f=>tvKinoKafel('s',f)):[el('p',{textContent:'Brak pasujących filmów.'})]));tvKrytycy(l,$('tvSzW'));tvOferty(l,$('tvSzW'))}}catch(e){if(nr==tvSzNr)tvSzDaj(el('p',{textContent:e.message}))}},od?0:600)},
ent=()=>{const q=tvTytul.trim();if(tvSzBib?!uprosc(q):q.length<2)return $('tvSzW').replaceChildren(el('p',{textContent:'Najpierw wpisz co najmniej 2 litery tytułu, potem wybierz Enter.'}));$('tvSzN').textContent='„'+q+'”';tvSzWyn(true);tvSzCz=true;$('tvSzZm').focus();$('tvSzW').replaceChildren(el('p',{textContent:'Szukam…'}));r(true)};
$('tvSzZm').onclick=()=>{tvSzCz=false;tvSzWyn(false);(tvSzK||$('tvKl').firstChild).focus()};$('tvSzX').onclick=()=>$('tvSz').close();
$('tvKl').replaceChildren(...[...'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'].map(z=>[z,()=>tvTytul+=z]).concat([['Spacja',()=>tvTytul+=' '],['Usuń znak',()=>tvTytul=tvTytul.slice(0,-1)],['Wyczyść',()=>tvTytul='']]).map(([n,f])=>{const b=el('button',{type:'button',textContent:n,className:n.length>1?'sz':''});b.onclick=()=>{if(tvTytul.length<60||n.length>1)f();r()};return b}),...[['Wyjdź','ak',()=>$('tvSz').close()],['Enter','ak ent',ent]].map(([n,c,f])=>{const b=el('button',{type:'button',textContent:n,className:c});b.onclick=f;return b}));tvSzK=null;
r();$('tvSz').showModal();if(TEL)telSzukaj(r);else $('tvKl').firstChild.focus()}
