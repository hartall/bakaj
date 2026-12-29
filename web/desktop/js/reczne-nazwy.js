// ---------- reczna zmiana nazw ----------
let nWybrany=null,nNr=0;
function rysujNazwy(){const l=dane.do_zmiany||[];const dup=dane.duplikaty||0;$('nIle').textContent=l.length;$('nIle').hidden=!l.length;$('bIleD').textContent=dup;$('bIleD').hidden=!dup;$('nMenu').textContent=l.length+dup;$('nMenu').hidden=!(l.length+dup);$('kiMenu').textContent='nowe: '+dane.kino;$('kiMenu').hidden=!dane.kino;
const plan=!dane.harmonogram?'':dane.harmonogram.wlaczony?'Skan działa codziennie o '+dane.harmonogram.godzina+'.':'Codzienny skan jest wyłączony.',osk=(dane.nazwy||[]).filter(x=>/ SKAN/.test(x)).pop();$('nPlan').textContent=plan;$('hOstatni').textContent=osk?'Ostatni skan: '+osk.slice(0,16)+'.':'';
$('bPlan').textContent=plan?plan+(bibl()?' Ostatnio sprawdzono: '+tekstDaty(bibl().czas*1000).slice(0,16)+'.':''):'';
$('nLista').replaceChildren(...(l.length?l.map(f=>{const g=grupaFilmu(f),d=g&&kopie(g).find(k=>k.folder!=f.folder||k.nazwa!=f.nazwa);if(d)f.powod='Duplikat. Masz już ten film w folderze „'+d.nazwa+'”.';const b=el('button',{type:'button',className:'film'},el('span',{className:'nazwa',textContent:f.nazwa}),el('small',{textContent:f.folder+' · '+f.powod}));b.onclick=()=>otworzNazwe(f);return b}):[el('p',{textContent:dane.dysk?'Wszystkie filmy mają poprawne nazwy.':'Dysk nie jest podłączony.'})]));
const h=(dane.nazwy||[]).map(x=>x.match(/^(\d{4}-\d\d-\d\d \d\d:\d\d)(?::\d\d)? (.*)$/)).filter(Boolean).reverse();
$('nHistoria').replaceChildren(tabela(['Kiedy','Co się stało'],h.map(m=>[m[1],/^SKAN/.test(m[2])?el('strong',{textContent:m[2]}):/BLAD|BŁĄD|^BEZ ZMIAN|^PRZERWANO/.test(m[2])?el('span',{className:'uwaga',textContent:m[2]}):m[2]]),'Nie było jeszcze żadnego skanu.'))}
async function podpowiedz(szukaj){const nr=++nNr;$('nBlad').textContent='';$('nFilmy').replaceChildren();$('nStan').textContent='Szukam w bazie filmów TMDB…';
try{const r=await api('nazwa-podpowiedzi',{folder:nWybrany.folder,nazwa:nWybrany.nazwa,szukaj});if(nr!=nNr)return;if(!szukaj&&!$('nNowa').value)$('nNowa').value=r.tytul;
$('nStan').textContent=r.filmy.length?'Kliknij właściwy film:':'Nic nie znaleziono. Wpisz inny tytuł albo samą nazwę.';
$('nFilmy').replaceChildren(...r.filmy.map(f=>{const b=el('button',{type:'button',className:'film'},el('span',{className:'nazwa',textContent:f.nazwa}),f.oryginal&&!f.nazwa.startsWith(f.oryginal+' (')?el('small',{textContent:f.oryginal}):'');b.onclick=()=>{$('nNowa').value=f.nazwa;$('nNowa').focus()};return b}))}
catch(e){if(nr==nNr){$('nStan').textContent='';$('nBlad').textContent=e.message}}}
function otworzNazwe(f){nWybrany=f;$('nStara').textContent=f.nazwa;$('nPowod').textContent=f.powod+(f.plik?' To pojedynczy plik, więc panel włoży go do folderu o nowej nazwie.':'');const g=grupaFilmu(f),inne=g&&kopie(g).filter(k=>k.folder!=f.folder||k.nazwa!=f.nazwa);$('nDup').hidden=!g;if(g)$('nDupOpis').textContent='Masz już ten film: '+inne.map(k=>'„'+k.nazwa+'” ('+k.folder+')').join(', ')+'. Dwa foldery w tym samym miejscu nie mogą mieć tej samej nazwy.';
$('nNowa').value='';$('nOkno').showModal();podpowiedz('')}
const zmienNazwe=(b,d)=>akcja(b,async()=>{$('nBlad').textContent='';let r;try{r=await api('nazwa-zmien',{folder:nWybrany.folder,nazwa:nWybrany.nazwa,...d})}catch(e){$('nBlad').textContent=e.message;return}$('nOkno').close();powiedz(r.ok);await wczytaj(true);await biblioteka()});
$('nForm').onsubmit=e=>{e.preventDefault();zmienNazwe(e.target.querySelector('.glowny'),{nowa:$('nNowa').value})};
$('nZostaw').onclick=e=>zmienNazwe(e.target,{zostaw:true});$('nAnuluj').onclick=()=>$('nOkno').close();$('nOkno').onclose=()=>nNr++;
$('nSzukaj').onclick=()=>{const t=$('nNowa').value.trim();if(t)podpowiedz(t);else $('nNowa').focus()};
$('nDziennik').onclick=()=>{filtr='nazwy';location.hash='dziennik'};
