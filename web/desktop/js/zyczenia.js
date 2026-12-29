// ---------- Lista zyczen: zakladki Szukaj filmow i Szukaj seriali, jedno pole szukania ----------
let zyZak='filmy',zyDane=null,zyNr=0,zyPowiad={fresh:{}},zyNowe=new Set(),kiWKino='miesiace';
const zyLogo=()=>el('img',{className:'exLogo',src:'assets/ex-torrenty-logo.webp',alt:'Ex-Torrenty',width:832,height:132});
const zyWyn={filmy:null,seriale:null}; // wyniki szukania {q, l}; null: pokaz liste
const zyId=f=>(f.id<0)==(zyZak=='seriale'),zyMoje=()=>(zyDane?zyDane.filmy:[]).filter(f=>f.stan=='chce'),zyZnajdz=id=>zyMoje().find(f=>f.id==id);
async function zyczenia(){const z=location.hash.split('/')[1]=='seriale'||location.hash=='#seriale'?'seriale':'filmy',nowa=z!=zyZak;if(kiW!='chce')kiWKino=kiW;kiW='chce';kiNr++;
if(nowa){srNr++;srWidok(null)}zyZak=z;const s=z=='seriale',i=$('srQ');document.querySelectorAll('#zyZak a').forEach((a,n)=>n==s?a.setAttribute('aria-current','page'):a.removeAttribute('aria-current'));
i.placeholder=s?'Wpisz tytuł serialu…':'Wpisz tytuł filmu…';i.setAttribute('aria-label',s?'Tytuł serialu':'Tytuł filmu');torrentTagi($('srTag'));zyUklad();
const q=i.value.trim();if(q&&zyWyn[z]?.q!=q)zySzukaj(q);else if(!q)zyWyn[z]=null;
await zyRysuj()}
function zyUklad(){const w=!!zyWyn[zyZak],s=zyZak=='seriale';$('zyZamknij').hidden=!w;$('srSerial').hidden=!srFilm;$('zySzukaj').hidden=!!srFilm;$('srLista').hidden=!!srFilm||!s&&!w;$('zyFilmy').hidden=s||w}
async function zyRysuj(){const nr=++zyNr,[d,p]=await Promise.all([api('kino-moje',{widziane:false}),api('notify-settings',{}).catch(()=>null)]);if(nr!=zyNr||kiW!='chce')return;zyDane=d.ok;if(p)zyPowiad=p.ok;kiPlat=zyDane.platformy;kiLiczby(zyDane);
for(const f of zyMoje())if(f.nowe&&f.id<0)zyNowe.add(f.id);zyLiczniki();
zyKafle();if(srFilm)srZyczenie();if(zyZak=='filmy'&&!zyWyn.filmy)await kiMojeRysuj()}
function zyLiczniki(){const l=zyMoje(),ile=s=>l.filter(f=>f.id<0==s);
for(const [k,s] of [['F',false],['S',true]]){const m=ile(s),n=m.filter(f=>s?zyNowe.has(f.id)||zyPowiad.fresh[f.id]?.[0]:f.nowe||zyPowiad.fresh[f.id]?.[0]).length;$('zyIle'+k).textContent='Na liście: '+m.length;$('zyNowe'+k).textContent='nowe: '+n;$('zyNowe'+k).hidden=!n}}
function zyKafle(){zyUklad();const s=zyZak=='seriale',w=zyWyn[zyZak],l=w?w.l:s?zyMoje().filter(zyId):[];if(w&&!w.l)return $('srLista').replaceChildren();
$('srLista').replaceChildren(...l.map(f=>zyKafel(f,!!w)));
$('srInfo').textContent=w?w.info||(l.length?s?'Kliknij plakat, aby zobaczyć sezony i torrenty, albo dodaj serial do listy.':'Dodaj film do listy, a panel od razu poszuka go na Ex-Torrenty.':s?'Nie ma takiego serialu. Sprawdź tytuł.':'Nie ma takiego filmu. Sprawdź tytuł.')
:s?l.length?'Kliknij plakat, aby zobaczyć torrenty według sezonów i odcinków.':'Lista jest pusta. Wpisz tytuł serialu i dodaj go do listy.':'Wpisz tytuł, aby dodać film do listy.'}
function zyKafel(f,wynik){const m=zyZnajdz(f.id),x=m||f,{mine,free}=myOffers(x.gdzie),n=zyPowiad.fresh[f.id]?.[0]||0,z=[];
if(wynik&&m)z.push(odz('✓ Na liście','z'));if(x.mam)z.push(odz('✓ W bibliotece','z'));if(m&&n)z.push(odz(n==1?'1 nowy torrent':'Nowe torrenty: '+n,'p'));for(const k of new Set([...mine,...free]))z.push(odz('✓ '+k,'z'));
const b=el('button',{type:'button',className:'plakat',title:f.opis||f.tytul},kiPlakat(f),el('span',{className:'nazwa',textContent:f.tytul}),el('small',{textContent:[(f.data||'').slice(0,4),f.oryginal!=f.tytul&&f.oryginal].filter(Boolean).join(' · ')}));b.onclick=()=>f.id<0?srOtworz(f):kiOtworz(x);
return el('div',{className:'kiKarta zyKafel'},b,el('div',{className:'zyZn'},...z),zyGuzik(f))}
function zyGuzik(f){const m=zyZnajdz(f.id),b=el('button',{type:'button',className:m?'zyUsun':'',textContent:m?'Usuń':'Dodaj do listy życzeń'});b.setAttribute('aria-label',(m?'Usuń z listy życzeń: ':'Dodaj do listy życzeń: ')+f.tytul);
b.onclick=()=>akcja(b,async()=>{await kiOznacz(m||f,m?'':'chce');if(!m&&f.id>0)api('kino-ex',{start:true,scope:'watch',watch:[f.id]}).catch(()=>{})});return b}
// Po usunieciu: pasek z cofnieciem, razem z wlaczonym powiadomieniem.
function zyCofnij(f,powiadom){const b=el('button',{type:'button',textContent:'Cofnij'}),x=$('zyCofnij');b.onclick=()=>akcja(b,async()=>{await kiOznacz(f,'chce');if(powiadom)await api('notify-settings',{key:'notify:'+f.id,value:true});x.hidden=true;await zyRysuj()});
x.replaceChildren(el('span',{},'Usunięto z listy życzeń: ',el('b',{textContent:f.tytul})),b);x.hidden=false;clearTimeout(zyCofnij.t);zyCofnij.t=setTimeout(()=>x.hidden=true,20000)}
async function zySzukaj(q){const z=zyZak,w=zyWyn[z]={q,l:null,info:'Szukam w TMDB…'};zyKafle();$('srInfo').textContent=w.info;
try{w.l=z=='seriale'?await serialeSzukaj(q):(await api('kino-szukaj',{q,type:'movie',page:1,size:20})).ok.results;w.info=''}catch(e){w.l=[];w.info=e.message}if(zyWyn[z]==w&&z==zyZak)zyKafle()}
$('srForm').onsubmit=e=>{e.preventDefault();const q=$('srQ').value.trim();if(q)zySzukaj(q)};
$('srQ').oninput=()=>{if(!$('srQ').value&&zyWyn[zyZak])$('zyZamknij').click()};
$('zyZamknij').onclick=()=>{$('srQ').value='';zyWyn.filmy=zyWyn.seriale=null;zyKafle();zyRysuj().catch(e=>powiedz(e.message,true))};
// ---------- filtry wydan: jakosc i jezyk z nazwy torrenta ----------
// Napisy tlumaczy jezyk.py, wiec porownujemy je z zyTyp, a w filtrze i w pamieci przegladarki sa kody.
const zyTyp={lek:'Lektor PL',nap:'Napisy PL',dub:'Dubbing PL',aud:'Audio PL',nn:'PL · typ nieznany',prod:'Polska produkcja'},zyJezyki=[['','Wszystkie'],['pl','Dowolna polska wersja'],['lek',zyTyp.lek],['nap',zyTyp.nap],['dub',zyTyp.dub]];
function zyWersja(n){const j=exLang(n),nn=j=='Język nieznany';return(nn||j==zyTyp.nn)&&/(serial|film)\W+(polski|pl)\b/i.test(n)?zyTyp.prod:nn?'':j}
function zyJezykOk(n,j){if(!j)return true;const w=zyWersja(n).split(' + ');return j=='pl'?Object.values(zyTyp).some(x=>w.includes(x)):w.includes(zyTyp[j])}
function zyJakoscOk(q,j){return!j||(/2160|4K|UHD/i.test(q)?'4K':/1080/.test(q)?'1080p':/720/.test(q)?'720p':/576|480|DVD/i.test(q)?'SD':'')==j}
const zyWydanie=r=>zyJakoscOk(r.quality||'',$('zyJakosc').value)&&zyJezykOk(r.name,$('zyJezyk').value);
for(const [id,k] of [['zyJakosc','jakosc'],['zyJezyk','jezyk'],['srJakosc','jakosc'],['srJezyk','jezyk']]){const s=$(id);if(k=='jezyk')s.append(...zyJezyki.map(([v,t])=>new Option(t,v)));try{s.value=localStorage.getItem('wydania-'+k)||''}catch{}if(s.selectedIndex<0)s.value='';
s.onchange=()=>{try{localStorage.setItem('wydania-'+k,s.value)}catch{}$((id[0]=='z'?'sr':'zy')+id.slice(2)).value=s.value;if(id[0]=='z')zyFiltruj();else if(srDane)srRysuj()}}
function zyFiltruj(){if(watchWynik)for(const f of watchFilms){const b=$('watchEx'+f.id);if(!b)continue;watchDraw(f,watchWynik.results[f.id],watchWynik.enabled);releaseHeader(f,b.prefs,false)}zyFiltrStan()}
function zyFiltrStan(){const w=watchFilms.flatMap(f=>watchWynik?.results[f.id]?.[2]||[]),n=w.filter(zyWydanie).length;$('zyFiltrInfo').textContent=w.length?'Pasuje '+n+' z '+w.length+' wydań':''}
