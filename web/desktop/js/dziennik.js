// ---------- dziennik ----------
let filtr='',wpisy=[];const ZRODLA={torrenty:'Torrenty',nazwy:'Biblioteka',smb:'SMB'};
function rysujDziennik(){const q=$('szukaj').value.trim().toLowerCase();document.querySelectorAll('#filtry button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.f==filtr));
const od=dGodziny>=720?'':tekstDaty(Date.now()-dGodziny*36e5),w=wpisy.filter(x=>x.czas>=od&&(!filtr||x.zrodlo==filtr)&&(!$('tylkoZle').checked||x.zle)&&(!q||(x.tekst+' '+x.czas).toLowerCase().includes(q)));
$('wpisy').replaceChildren(tabela(['Kiedy','Źródło','Zdarzenie'],w.slice(0,1500).map(x=>[x.czas,ZRODLA[x.zrodlo],x.zle?el('span',{className:'uwaga',textContent:'⚠ '+x.tekst}):x.tekst]),filtr=='smb'&&smbStan&&!smbStan.gotowe?'Dziennik logowań nie jest jeszcze włączony. Instrukcja jest na stronie „SMB Manager”.':'Brak wpisów.'))}
async function dziennik(){wpisy=(await api('dziennik')).wpisy;rysujDziennik()}
document.querySelectorAll('#filtry button').forEach(b=>b.onclick=()=>{filtr=b.dataset.f;rysujDziennik()});$('szukaj').oninput=$('tylkoZle').onchange=rysujDziennik;
$('odswiez').onclick=e=>akcja(e.target,dziennik);

