// ---------- Szukaj seriali: caly sezon na gorze, pod nim kazdy odcinek osobno ----------
let srFilm=null,srDane=null,srNr=0,srOtwarte=new Set(),srWyslane=new Set();
const srLiczba=n=>n==1?'1 torrent':n+' '+(n%10>1&&n%10<5&&(n%100<10||n%100>20)?'torrenty':'torrentów'),srDzien=d=>d?new Date(d+'T12:00').toLocaleDateString('pl',{day:'numeric',month:'short',year:'numeric'}):'';
function srWidok(f){srFilm=f;srDane=null;if(!f)zyUklad()}
$('srWroc').onclick=()=>{srNr++;srWidok(null);zyKafle();scrollTo(0,0)};
// Dodaj albo Usun oraz powiadomienia; otwarcie serialu odznacza jego nowe torrenty.
function srZyczenie(){const f=srFilm,m=zyZnajdz(f.id),k='notify:'+f.id,{mine,free}=myOffers(m?.gdzie);$('srZyczenie').replaceChildren(zyGuzik(f),...(m?[ntCheck(k,'Powiadom mnie o nowych torrentach',zyPowiad[k])]:[]),...[...new Set([...mine,...free])].map(n=>odz('✓ '+n,'z')));
const [n,t]=zyPowiad.fresh[f.id]||[0,0];zyNowe.delete(f.id);if(n){delete zyPowiad.fresh[f.id];api('notify-settings',{read:f.id,until:t}).catch(()=>{})}zyLiczniki()}
function srOtworz(f){srWidok(f);zyUklad();srZyczenie();srOtwarte=new Set();$('srPlakat').replaceChildren(kiPlakat(f));$('srTytul').textContent=f.tytul;$('srPod').textContent=[f.oryginal,(f.data||'').slice(0,4)].filter(Boolean).join(' · ');$('srSezon').replaceChildren();scrollTo(0,0);return srCzytaj({})}
async function srCzytaj(d){const nr=++srNr,f=srFilm;$('srStan').textContent='Przeszukuję Ex-Torrenty…';$('srOdswiez').disabled=true;if(!d.odcinek)$('srWyniki').replaceChildren();
try{const w=await serialDane({id:f.id,...d});if(nr!=srNr)return;srDane=w;
$('srSezon').replaceChildren(...w.sezony.map(s=>el('option',{value:s.nr,textContent:(s.nr?'Sezon '+s.nr:'Odcinki specjalne')+(s.data?' ('+s.data.slice(0,4)+')':'')})));$('srSezon').value=w.sezon;srRysuj()}
catch(x){if(nr==srNr)$('srStan').textContent=x.message}finally{if(nr==srNr)$('srOdswiez').disabled=false}}
$('srSezon').onchange=()=>{srOtwarte=new Set();srCzytaj({sezon:+$('srSezon').value})};$('srOdswiez').onclick=()=>srCzytaj({...(srDane?{sezon:srDane.sezon}:{}),swieze:true});
function srTorrent(t,naj){const zawiera=t.rodzaj=='kilka'?(t.sezony.length?'Sezony '+serialNumery(t.sezony):'Wszystkie sezony'):t.rodzaj=='odcinki'&&t.odcinki.length>1?'Odcinki '+serialNumery(t.odcinki):'',byl=srWyslane.has(t.id);
const b=el('button',{type:'button',className:naj?'glowny':'',textContent:byl?'✓ Dodano':'Pobierz'});b.setAttribute('aria-label','Pobierz: '+t.nazwa);b.onclick=()=>srPobierz(b,t);
return el('div',{className:'srT'+(naj?' naj':'')},el('div',{},el('div',{className:'srZn'},naj?odz('Najlepsze dopasowanie','z'):'',t.jakosc?odz(t.jakosc):'',zyWersja(t.nazwa)?odz(zyWersja(t.nazwa)):'',zawiera?odz(zawiera,'p'):'',t.pewne||t.rodzaj=='inne'?'':odz('Sprawdź tytuł','p')),el('span',{className:'srN',textContent:t.nazwa}),el('small',{textContent:[t.rozmiar?rozm(t.rozmiar):'',t.dodany?srDzien(new Date(t.dodany*1000).toISOString().slice(0,10)):''].filter(Boolean).join(' · ')})),
el('span',{className:'srS '+zrodla(t.seedy),title:'Seedy / peery'},el('b',{textContent:t.seedy}),' / '+t.peery),b)}
async function srPobierz(b,t){const tag=$('srTag').value;if(!tag){$('srTag').focus();return powiedz('Najpierw wybierz tag w polu „Dodaj do”.',true)}
let r='';await akcja(b,async()=>{r=await serialDodaj(srDane.id,t.id,tag,pytajDup)});if(!r)return;srWyslane.add(t.id);srRysuj();powiedz(r)}
function srRysuj(){const d=srDane,filtr=$('srJakosc').value||$('srJezyk').value,u=serialUklad(d,x=>(!$('srJakosc').value||x.jakosc==$('srJakosc').value)&&zyJezykOk(x.nazwa,$('srJezyk').value)),jest=u.odcinki.filter(o=>o.torrenty.length).length;
$('srStan').textContent=(d.torrenty.length?'Cały sezon: '+u.sezon.length+' · odcinki z torrentami: '+jest+' z '+u.odcinki.length:'Nie znalazłem torrentów tego sezonu na Ex-Torrenty.')+(filtr?' · włączone filtry':'')+' · sprawdzono '+kiedy(d.czas);
const grupa=(n,o,l,naj,otw)=>{if(!l.length&&!o)return'';const s=el('section',{},el('h2',{textContent:n}));if(!l.length)s.append(el('p',{textContent:o}));else if(otw)s.append(...l.map((t,i)=>srTorrent(t,naj&&!i&&t.pewne)));else s.append(el('details',{},el('summary',{textContent:srLiczba(l.length)}),...l.map(t=>srTorrent(t))));return s};
const odc=el('section',{},el('h2',{textContent:'Pojedyncze odcinki'}),...u.odcinki.map(o=>{const n=o.torrenty.length,przed=o.data>d.dzis,g=[el('b',{textContent:o.nr}),el('span',{className:'srO'},o.tytul||'Odcinek '+o.nr,o.data?el('small',{textContent:(przed?'Premiera ':'')+srDzien(o.data)}):''),o.mam?odz('✓ W bibliotece','z'):'',el('small',{textContent:n?srLiczba(n):przed?'jeszcze nie wyszedł':'brak torrentu'})];
if(!n){const w=el('div',{className:'srOdc pusty'},...g);if(d.niepelne&&!przed){const b=guzik('Szukaj tego odcinka',()=>srCzytaj({sezon:d.sezon,odcinek:o.nr}));w.append(b)}return w}
const x=el('details',{className:'srOdc',open:srOtwarte.has(o.nr)},el('summary',{},...g),...o.torrenty.map((t,i)=>srTorrent(t,!i&&t.pewne)));x.ontoggle=()=>x.open?srOtwarte.add(o.nr):srOtwarte.delete(o.nr);return x}));
$('srWyniki').replaceChildren(...[grupa('Cały sezon',filtr?'Nie ma torrenta z całym sezonem dla wybranych filtrów.':'Nie ma torrenta z całym sezonem.',u.sezon,true,true),grupa('Kilka sezonów naraz','',u.kilka,false,u.kilka.length<4),u.odcinki.length?odc:'',grupa('Bez numeru sezonu lub odcinka','',u.inne,false,false)].filter(Boolean))}
