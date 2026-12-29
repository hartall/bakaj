// ---------- panel boczny: stan Raspberry Pi na kazdej zakladce komputera ----------
// Pomiary odswieza router.js co 5 sekund. Karty sieciowe, adres publiczny i speed test wystarcza raz na 5 minut.
let bokKiedy=0;
async function bokWczytaj(od_nowa){if(profilDziecko())return;await pulpit();if(!od_nowa&&Date.now()-bokKiedy<300000)return;bokKiedy=Date.now();
// Na stronie kart sieciowych nie wolno rysowac ich drugi raz, bo zniknelyby wpisywane ustawienia.
try{if(ktora()!='siec'||!wszystkieKarty.length)await siec();await lacza();await zadania()}catch(e){bokKiedy=0;throw e}}
$('odswiezPulpit').onclick=async e=>{const b=e.currentTarget;b.disabled=true;try{await bokWczytaj(true)}catch(x){powiedz(x.message,true)}finally{b.disabled=false}};
