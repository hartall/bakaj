// ---------- profile z Jellyfina na telewizorze (serwer: profile_tv.py) ----------
// Profil ograniczony widzi tylko biblioteke. Pilnuje tego serwer; strona ukrywa reszte (klasa dziecko, wyglad: tv/css/profile.css).
const profilM=magazyn({czynny:null,ograniczony:false}),profilDziecko=()=>KIOSK&&profilM.stan.ograniczony;
async function profilWczytaj(){if(!KIOSK)return;profilM.ustaw((await api('tv-profil',{})).ok);document.documentElement.classList.toggle('dziecko',profilDziecko());profilPrzycisk()}
// Zdjecie konta z Jellyfina, a bez niego pierwsza litera nazwy.
function profilObraz(p){const s=el('span',{className:'prObraz',textContent:(p.nazwa||'?')[0].toUpperCase()});if(p.obraz){const i=el('img',{alt:'',src:'/api/jf-v/UserImage?userId='+p.id});i.onerror=()=>i.remove();s.append(i)}return s}
function profilPrzycisk(p=profilM.stan.czynny){let b=$('tvProfilB');if(!b){b=el('button',{type:'button',id:'tvProfilB'});b.dataset.tv='m-profil';b.onclick=profilOkno;$('tvMenu').append(b)}
b.replaceChildren(p?profilObraz(p):el('span',{className:'prObraz'},ikonaProfilu()),el('span',{textContent:p?p.nazwa:'Zmień profil'}));b.setAttribute('aria-label','Zmień profil'+(p?', teraz '+p.nazwa:''))}
const ikonaProfilu=()=>tvIk('M12 4a4 4 0 1 0 .01 0M4.500 20.500c0-4 3-6.500 7.500-6.500s7.500 2.500 7.500 6.500');
async function profilOkno(){const o=$('tvProfil');let d;o.replaceChildren(el('h2',{textContent:'Kto ogląda?'}),el('p',{textContent:'Wczytuję profile z Jellyfina…'}),profilZamknij());if(!o.open)o.showModal();o.querySelector('button').focus();
try{d=(await api('tv-profile',{})).ok}catch(e){if(o.open)o.querySelector('p').textContent=e.message;return}if(!o.open)return;
const l=d.profile.map(p=>{const b=el('button',{type:'button',className:'prKarta'},profilObraz(p),el('b',{textContent:p.nazwa}),el('small',{textContent:p.id==d.czynny?'Włączony':p.pelny?'Wszystkie opcje':'Tylko biblioteka'}));if(p.id==d.czynny)b.setAttribute('aria-current','true');b.onclick=()=>p.id==d.czynny?o.close():profilWybierz(p,d);return b});
o.replaceChildren(el('h2',{textContent:'Kto ogląda?'}),el('div',{className:'prLista'},...l),el('p',{role:'status'}),profilZamknij());(l.find(b=>!b.hasAttribute('aria-current'))||l[0]||o.querySelector('button')).focus()}
const profilZamknij=()=>el('div',{className:'rzad'},el('button',{type:'button',textContent:'Zamknij',onclick:()=>$('tvProfil').close()}));
async function profilWybierz(p,d){const wlacz=async pin=>{const s=(await api('tv-profil-wybierz',{id:p.id,pin})).ok;history.replaceState(null,'',s.ograniczony?'#biblioteka':'#pulpit');location.reload()};
if(d.ograniczony&&p.pelny)return profilPin('Wpisz PIN rodzica','',wlacz);
if(!p.pelny&&!d.pin)return profilNowyPin('Ten PIN będzie potrzebny, żeby wrócić z profilu '+p.nazwa+'.',()=>wlacz());
const s=$('tvProfil').querySelector('[role=status]');s.textContent='Przełączam profil…';try{await wlacz()}catch(e){s.textContent=e.message}}
// PIN wpisuje sie strzalkami i OK albo cyframi z pilota. gotowe(pin) moze odrzucic PIN bledem, wtedy pole sie czysci.
function profilPin(tytul,opis,gotowe){const o=$('tvProfil'),kropki=el('div',{className:'prKropki'}),s=el('p',{role:'status',textContent:opis});let pin='',czeka=false;
const rys=()=>kropki.replaceChildren(...[0,1,2,3].map(i=>el('i',{className:i<pin.length?'jest':''}))),dodaj=async c=>{if(czeka)return;if(pin.length<4)pin+=c;rys();if(pin.length<4)return;czeka=true;try{await gotowe(pin)}catch(e){s.textContent=e.message;pin='';rys()}czeka=false},cofnij=()=>{if(!czeka){pin=pin.slice(0,-1);rys()}};
o.replaceChildren(el('h2',{textContent:tytul}),s,kropki,el('div',{className:'prKlawisze'},...'123456789'.split('').map(c=>el('button',{type:'button',textContent:c,onclick:()=>dodaj(c)})),el('button',{type:'button',className:'prMaly',textContent:'Usuń',onclick:cofnij}),el('button',{type:'button',textContent:'0',onclick:()=>dodaj('0')}),el('button',{type:'button',className:'prMaly',textContent:'Anuluj',onclick:()=>o.close()})));
o.onkeydown=e=>{if(/^[0-9]$/.test(e.key)){e.preventDefault();dodaj(e.key)}else if(e.key=='Backspace'){e.preventDefault();cofnij()}};rys();if(!o.open)o.showModal();o.querySelector('.prKlawisze button').focus()}
function profilNowyPin(opis,potem){profilPin('Ustaw PIN rodzica',opis,pin=>profilPin('Powtórz PIN','',async drugi=>{if(drugi!=pin){profilNowyPin('PIN-y się różnią. Wpisz jeszcze raz.',potem);return}await api('tv-pin',{pin});await potem()}))}
$('tvProfil').addEventListener('close',()=>{const o=$('tvProfil');o.onkeydown=null;o.replaceChildren()});
$('setupPin').onclick=()=>profilNowyPin('Potrzebny przy przejściu z profilu dziecka na rodzica.',()=>{$('tvProfil').close();powiedz('PIN zapisany.')});
// Komputer: ten sam PIN w Ustawieniach, na stronie Urzadzenia.
$('pinForm').onsubmit=e=>{e.preventDefault();const f=e.target,a=f.pin.value;if(a!=f.pin2.value)return powiedz('PIN-y się różnią. Wpisz jeszcze raz.',true);akcja(f.querySelector('button'),async()=>{await api('tv-pin',{pin:a});f.reset();powiedz('PIN zapisany.')})};
// Po wlaczeniu Raspberry Pi BAKAJ bywa gotowy przed Jellyfinem, a dziecko nie ma innej strony, z ktorej mogloby wrocic.
odpytuj(5000,()=>profilDziecko()&&!bibl(),tvBiblioteka);
