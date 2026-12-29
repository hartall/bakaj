// ---------- pierwsze uruchomienie: okno, ktore prowadzi przez potrzebne integracje ----------
// Formularze sa te same co w Ustawieniach (integracje.js, ex-konfiguracja.js). Po udanym sprawdzeniu kreator sam idzie dalej.
const PW_PO_CO={jellyfin:'Bez niego telewizor nie odtworzy filmów.',tmdb:'Bez niego nie ma plakatów, opisów ani szukania filmów.',ex:'Bez niego panel nie znajdzie wydań filmów i seriali do pobrania.'};
const pwOkno=el('dialog',{id:'pwOkno',className:'szer'});document.body.append(pwOkno);pwOkno.setAttribute('aria-labelledby','pwTytul');
let pwKroki=[],pwNr=-1,pwPytano=false;
const pwDane=i=>igDane.integracje.find(x=>x.id==i);
// Formularz Ex-Torrenty jest na stronie tylko raz, wiec na czas kroku przechodzi do okna, a potem wraca na swoje miejsce.
const pwEx=$('exSettings'),pwMiejsce=document.createComment('exSettings');
function pwOddajEx(){if(pwMiejsce.parentNode)pwMiejsce.replaceWith(pwEx)}
function pwPokaz(tytul,tresc,...guziki){pwOddajEx();pwOkno.replaceChildren(el('h2',{id:'pwTytul',textContent:tytul}),...tresc,el('div',{className:'sstopa'},...guziki));pwOkno.scrollTop=0}
function pwGuzik(t,f,glowny){const b=el('button',{type:'button',textContent:t,className:glowny?'glowny':''});b.onclick=f;return b}
function pwPowitanie(){pwNr=-1;pwPokaz('Hej! BAKAJ jest prawie gotowy',[
el('p',{textContent:'Żeby wszystko działało tak, jak ma działać, skonfiguruj jeszcze te połączenia. Wymagają Twoich własnych kont, dlatego instalator nie mógł zrobić tego za Ciebie.'}),
el('ul',{className:'pwLista'},...pwKroki.map(i=>el('li',{},el('b',{textContent:igOpis(i)[1]}),' ',el('small',{textContent:PW_PO_CO[i]})))),
el('p',{},el('small',{textContent:'To zajmie kilka minut. Każdy krok można pominąć i wrócić do niego później w Ustawieniach.'}))],
pwGuzik('Anuluj',()=>pwOkno.close()),pwGuzik('Skonfiguruj teraz',()=>pwKrok(0),true))}
function pwKrok(n){pwNr=n;if(n>=pwKroki.length)return pwKoniec();const i=pwKroki[n],nazwa=igOpis(i)[1];
pwPokaz(nazwa,[el('p',{className:'pwPostep',textContent:'Krok '+(n+1)+' z '+pwKroki.length}),el('p',{},PW_PO_CO[i]+' ',igTekst(i)),
...(i=='ex'?[el('div',{id:'pwEx'})]:[igInstrukcja(i),i=='tmdb'?igTmdb():igJellyfin()])],pwGuzik('Zakończ później',()=>pwOkno.close()),pwGuzik('Pomiń ten krok',()=>pwKrok(n+1)));
if(i=='ex'){pwEx.replaceWith(pwMiejsce);$('pwEx').append(pwEx);exRefresh()}igRysuj()}
function pwKoniec(){pwPokaz('Gotowe',[el('ul',{className:'pwLista'},...pwKroki.map(i=>el('li',{},el('b',{textContent:igOpis(i)[1]}),' ',igZnacznik(i)))),
el('p',{textContent:'Stan połączeń widać zawsze na pasku u góry strony. Wszystko zmienisz w Ustawieniach, w zakładce Integracje (API).'})],pwGuzik('Zamknij',()=>pwOkno.close(),true));igRysuj()}
function pwOtworz(){pwKroki=['jellyfin','tmdb','ex'].filter(i=>pwDane(i).stan!='ok');if(!pwKroki.length)return powiedz('Wszystkie potrzebne połączenia już działają.');pwPowitanie();pwOkno.showModal()}
// Wola to igStan() po kazdym odczycie stanu: pokazuje okno przy pierwszym uruchomieniu i pilnuje postepu.
function pwSprawdz(){if(pwOkno.open){if(pwNr>=0&&pwNr<pwKroki.length&&pwDane(pwKroki[pwNr]).stan=='ok'){powiedz(igOpis(pwKroki[pwNr])[1]+': połączono.');pwKrok(pwNr+1)}return}
if(pwPytano||!igDane.powitanie||document.querySelector('dialog[open]'))return;const s=['tmdb','ex'].map(i=>pwDane(i).stan);if(s.includes('czeka')||!s.some(igBrak))return;pwPytano=true;pwOtworz()}
odpytuj(2500,()=>pwOkno.open&&pwNr>=0,()=>igStan().catch(()=>{}));
pwOkno.onclose=()=>{pwOddajEx();pwNr=-1;api('powitanie',{}).catch(()=>{})};
