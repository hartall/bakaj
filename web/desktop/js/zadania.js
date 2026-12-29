// ---------- zadania: speed test, skaner ----------
const RYSUJ={speed(z,s){const o=s.wyniki[0];$("speedHistoria").hidden=!o;$("speedOstatni").textContent=o?"Ostatnio ("+o.typ+"): \u2193 "+o.pobieranie.toLocaleString("pl")+" \u00b7 \u2191 "+o.wysylanie.toLocaleString("pl")+" Mb/s":"";$('speedWyniki').replaceChildren(tabela(['Kiedy','Karta','Pobieranie','Wysyłanie','Ping'],s.wyniki.map(w=>[w.czas,w.typ,w.pobieranie.toLocaleString('pl')+' Mb/s',w.wysylanie.toLocaleString('pl')+' Mb/s',w.ping.toLocaleString('pl')+' ms']),'Nie było jeszcze żadnego testu.'))},
smbsiec(z){const w=z&&z.wynik;if(!w)return;$('smbsiecWynik').replaceChildren(tabela(['Serwer','Nazwa','Udziały'],w.serwery.map(s=>[el('code',{textContent:'\\\\'+s.ip}),s.nazwa||'Nieznana',s.zamkniete?'Lista dostępna po zalogowaniu':s.udzialy.join(', ')||'Brak widocznych']),'Nie znaleziono serwerów SMB.'))}};
let sledziZad=false;
const PRZYCISKI={speed:['speedStart'],smbsiec:['smbSzukaj']},trwalo={};
async function zadania(){if(sledziZad)return;sledziZad=true;try{for(;;){const s=await api('zadania');let trwa=false;
for(const n in RYSUJ){const z=s.zadania[n];RYSUJ[n](z,s);if(!z)continue;trwa=trwa||z.trwa;const e=$(n+'Etap');e.textContent=z.trwa?z.etap+'…':z.blad;e.className=!z.trwa&&z.blad?'uwaga':'';$(n+'Pasek').hidden=!z.trwa;$(n+'Pasek').value=z.postep;
if(z.trwa||trwalo[n]){PRZYCISKI[n].forEach(b=>$(b).disabled=z.trwa);}trwalo[n]=z.trwa}
if(!trwa)break;await new Promise(r=>setTimeout(r,700))}}catch(e){powiedz(e.message,true)}finally{sledziZad=false}}
const uruchomZad=(p,d)=>async e=>{e.preventDefault();try{await api(p,d());while(sledziZad)await new Promise(r=>setTimeout(r,100));await zadania()}catch(x){powiedz(x.message,true)}};
$('speedStart').onclick=uruchomZad('speed',()=>({karta:$('speedKarta').value}));
$('smbSzukaj').onclick=uruchomZad('smbsiec',()=>({karta:$('smbKarta').value}));

