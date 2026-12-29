// ---------- telefon: trzy przyciski, u gory tylko dyski ----------
// Uzywa widokow telewizora w pionie (klasa pion). Elementy tylko dla telefonu powstaja dopiero na telefonie, wiec telewizor i komputer ich nie maja.
const telDyskNazwa=d=>d.system?'System':d.gdzie=='/mnt/media'?'Filmy':d.gdzie.split('/').pop();
function telDysk(n,p,opis){const b=el('div',{className:p==null||p>90?'pelny':''},el('span',{textContent:n}),el('b',{textContent:opis}),miara(p||0));return b}
widok('telefon',dyskiM,({dyski:l,brakFilmow})=>$('telDyski').replaceChildren(...(brakFilmow?[telDysk('Filmy',null,'odłączony')]:[]),...l.map(d=>telDysk(telDyskNazwa(d),d.procent,d.procent+'%'))));
odpytuj(3000,()=>ekran()=='telefon',dyskiOdswiez);
function telBuduj(){if($('telDyski'))return;
const b=(id,znak,t,klik)=>{const x=el('button',{type:'button',id},tvIk(znak),el('span',{textContent:t}));x.dataset.tv=id;x.onclick=klik;return x},lupa='M10.500 3.500a7 7 0 1 0 .01 0M16 16l5.500 5.500',D=el('div',{id:'telDyski'});D.setAttribute('role','group');D.setAttribute('aria-label','Dyski');$('tvMenu').before(D);
$('tvTresc').prepend(b('telWroc','m15 5-7 7 7 7','Szukaj filmów',()=>tvStr=='wish'?tvIdz('kino'):tvKwWroc()));
// Lista zyczen nie ma na telefonie zakladki: wchodzi sie do niej stad, bo z niej pobiera sie filmy na dysk.
$('tvKw').before(b('telTytul',lupa,'Wpisz tytuł filmu',()=>tvSzukaj()));$('tvKw').after(b('telLista','M12 21 3 12C-3 5 6 -1 12 6 18 -1 27 5 21 12Z','Lista życzeń',()=>tvIdz('wish')));
$('tvInfoZ').before(b('telOdswiez','M20 4.500v5.500h-5.500M19.500 10a8 8 0 1 0 .4 4.500','Odśwież aplikację',()=>{$('tvInfo').close();document.querySelector('.odswiez').click()}),b('telPelny','M2.500 3.500h19v13h-19zM12 16.500v4M7.500 20.500h9','Tryb komputera',()=>{$('tvInfo').close();tryb(false)}));
// Dodawanie torrentow jak na komputerze. Bez accept: telefony nie znaja typu .torrent i wyszarzaja takie pliki, rozszerzenie sprawdza formularz.
const w=el('button',{type:'button',id:'telWybierz',textContent:'Dodaj plik torrent'}),pl=el('input',{type:'file',multiple:true}),n=el('span',{textContent:'Wybierz plik .torrent'}),tg=el('select',{id:'telTag',required:true}),d=el('form',{id:'telDodaj'},w,el('label',{className:'plik'},pl,n),tg,el('button',{className:'glowny',textContent:'Wyślij'}));
w.dataset.tv='telWybierz';tg.setAttribute('aria-label','Tag i folder docelowy');$('tvTor').before(d);torrentFormularz({form:d,wybierz:w,plik:pl,nazwa:n,tag:tg},'Wybierz plik .torrent');if(dane)torrentTagi(tg);
const f=el('form',{id:'telSzF'},el('input',{id:'telSz',type:'search',enterKeyHint:'search',autocomplete:'off',maxLength:60}),el('button',{type:'button',textContent:'Zamknij',onclick:()=>$('tvSz').close()}));f.firstChild.setAttribute('aria-label','Tytuł');$('tvSzT').before(f)}
// Zwykle pole z klawiatura telefonu zamiast liter wybieranych pilotem; wyniki i strony sa te same.
function telSzukaj(szukaj){const p=$('telSz');p.value='';p.oninput=()=>{tvTytul=p.value;szukaj()};$('telSzF').onsubmit=e=>{e.preventDefault();p.blur();szukaj(true)};p.focus()}
