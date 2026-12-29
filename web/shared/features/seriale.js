// Szukaj seriali (serwer: bakaj/services/seriale.py): zapytania i ukladanie torrentow wedlug odcinkow, bez wygladu.
const serialeSzukaj=async q=>(await api('kino-szukaj',{q,type:'tv',page:1,size:20})).ok.results;
const serialDane=async d=>(await api('serial',d)).ok;
// Dodaje torrent; pytaj(r) decyduje o duplikacie. Pusty wynik: uzytkownik zrezygnowal.
async function serialDodaj(id,torrent,tag,pytaj){const d={id,torrent,tag};let r=(await api('serial-dodaj',d)).ok;if(r.duplikat){if(!await pytaj(r))return'';r=(await api('serial-dodaj',{...d,mimo:true})).ok}return r}
// {sezon, kilka, inne: torrenty; odcinki: [{nr, tytul, data, mam, torrenty}]}. Paczka kilku odcinkow jest przy kazdym z nich, za pojedynczymi.
function serialUklad(d,pasuje=()=>true){const t=d.torrenty.filter(pasuje),r=n=>t.filter(x=>x.rodzaj==n);
return{sezon:r('sezon'),kilka:r('kilka'),inne:r('inne'),odcinki:d.odcinki.map(o=>({...o,torrenty:r('odcinki').filter(x=>x.odcinki.includes(o.nr))}))}}
// [1,2,3,7] -> "1–3, 7"
function serialNumery(l){const g=[];for(const n of l)g.length&&g[g.length-1][1]==n-1?g[g.length-1][1]=n:g.push([n,n]);return g.map(([a,b])=>a==b?a:a+'–'+b).join(', ')}
