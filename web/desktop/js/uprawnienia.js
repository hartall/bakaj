// ---------- zgoda administratora: jedno klikniecie i haslo zamiast polecenia w Terminalu ----------
// Serwer (uprawnienia.py) zna tylko te nazwy zmian i sam wybiera skrypt.
const ADZMIANY={jellyfin:['Pokaż Jellyfinowi nowy dysk','Jellyfin uruchomi się ponownie, więc oglądany w nim film się zatrzyma.','Jellyfin widzi już nowe dyski.'],
aktualizacje:['Włącz instalowanie aktualizacji','Panel dostanie zgodę na instalowanie aktualizacji systemu, Jellyfina i qBittorrenta.','Instalowanie aktualizacji jest włączone.'],
dyski:['Włącz Disk Managera','Panel dostanie zgodę na zmiany na dyskach i doinstaluje brakujące programy. Żaden dysk się teraz nie zmieni.','Disk Manager jest włączony.'],
szyfr:['Włącz obsługę zaszyfrowanych dysków','Panel dostanie zgodę na odczyt zaszyfrowanych dysków i doinstaluje brakujące programy. Żaden dysk się teraz nie zmieni.','Obsługa zaszyfrowanych dysków jest włączona.'],
smb:['Włącz SMB Managera','Panel dostanie zgodę na zmianę udziałów i kont. Obecne udziały będą działać dalej.','SMB Manager jest włączony.'],
siec:['Włącz zapis poleceń','Polecenia z terminali otwartych od teraz będą widoczne w panelu.','Zapis poleceń jest włączony.']};
let adPraca=null;
// Wstawia przycisk, a polecenie do Terminala chowa pod nim. po() odswieza strone po udanej zmianie i moze zwrocic nastepny przycisk.
function adBlok(id,co,polecenie,po){const w=$(id),b=el('button',{type:'button',className:'glowny',textContent:'Zrób to teraz'});if(w.dataset.polecenie==polecenie)return;w.dataset.polecenie=polecenie;w.className='adBlok';b.onclick=()=>adPytaj(co,po);if(!polecenie)return w.replaceChildren();
const k=el('button',{type:'button',textContent:'Kopiuj'});k.onclick=()=>kopiuj(polecenie);w.replaceChildren(b,el('details',{},el('summary',{textContent:'Wolę zrobić to w Terminalu'}),el('p',{},el('code',{textContent:polecenie}),' ',k)))}
function adWidok(praca){for(const i of ['adPole','adRada','adTak'])$(i).hidden=praca;$('adStan').hidden=!praca;if(!praca)$('adSzcz').hidden=true;$('adHaslo').value='';$('adBlad').textContent=''}
async function adPytaj(co,po){const o=$('adOkno');if(adPraca){if(!o.open)o.showModal();return}
adWidok(false);$('adTytul').textContent=ADZMIANY[co][0];$('adOpis').hidden=false;$('adOpis').textContent=ADZMIANY[co][1];$('adEtykieta').textContent='Hasło do Raspberry Pi';$('adTak').textContent='Uruchom';$('adNie').textContent='Anuluj';adGuzikDalej(null);o.showModal();$('adHaslo').focus();
$('adF').onsubmit=e=>{e.preventDefault();if($('adTak').hidden||$('adTak').disabled)return;adStart(co,po)};
try{const p=await api('admin-postep');if(p.konto&&!adPraca)$('adEtykieta').textContent='Hasło do Raspberry Pi, konto '+p.konto;if(p.trwa&&!adPraca)adSledz(p.co,p,p.co==co?po:null)}catch(e){}}
async function adStart(co,po){const haslo=$('adHaslo').value;$('adHaslo').value='';$('adBlad').textContent='';if(!haslo){$('adBlad').textContent='Wpisz hasło do Raspberry Pi.';return $('adHaslo').focus()}
$('adTak').disabled=true;$('adTak').textContent='Sprawdzam hasło…';let p;try{p=(await api('admin-uruchom',{co,haslo})).ok}catch(e){$('adBlad').textContent=e.message;return $('adHaslo').focus()}finally{$('adTak').disabled=false;$('adTak').textContent='Uruchom'}await adSledz(co,p,po)}
function adGuzikDalej(d){$('adDalej')&&$('adDalej').remove();if(!d)return;const b=el('button',{type:'button',id:'adDalej',className:'glowny',textContent:d.tekst});b.onclick=()=>{$('adOkno').close();d.zrob()};$('adGuziki').append(b)}
function adPokaz(tekst,klasa){$('adStan').className=klasa;$('adStan').textContent=tekst}
async function adSledz(co,p,po){if(adPraca)return;adPraca=co;adWidok(true);$('adOpis').hidden=true;$('adTytul').textContent=ADZMIANY[co][0];$('adNie').textContent='Ukryj okno';adPokaz('Pracuję. To może potrwać kilka minut.','trwa');let zle=0;const nr=p.nr;
try{for(;;){$('adLog').textContent=p.linie.join('\n');$('adSzcz').hidden=!p.linie.length;if(!p.trwa||p.nr!=nr)break;await new Promise(r=>setTimeout(r,1000));try{p=await api('admin-postep');zle=0}catch(e){if(++zle>10)throw e}}
if(p.nr!=nr)throw Error('Panel uruchomił się ponownie. Odśwież stronę i sprawdź, czy zmiana się udała.');
if(!p.ok)throw Error('Nie udało się dokończyć. '+(p.linie.at(-1)||''));let d=null;if(po){adPokaz('Sprawdzam wynik…','trwa');d=await po()}
adPokaz(ADZMIANY[co][2],'ok');adGuzikDalej(d);if(!$('adOkno').open)powiedz(ADZMIANY[co][2])}
catch(e){$('adStan').hidden=true;$('adBlad').textContent=e.message;if(!$('adOkno').open)powiedz(e.message,true)}finally{adPraca=null;$('adNie').textContent='Zamknij'}}
$('adNie').onclick=()=>$('adOkno').close();$('adOkno').onclose=()=>{$('adHaslo').value=''};
