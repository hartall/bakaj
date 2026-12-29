// Pogoda, miejsce oraz wschod i zachod slonca (serwer: pogoda.py). Po bledzie znika pogoda, a godziny slonca zostaja.
const pogodaM=magazyn({dane:null,slonce:null});
const pogodaOdswiez=okresowo(async()=>{try{const p=(await api('pogoda',{})).ok;pogodaM.ustaw({dane:p,slonce:p.slonce});return true}catch{pogodaM.ustaw({dane:null})}},600000,60000);
// [znak, opis] dla kodu WMO; ksztalt znaku nalezy do widoku.
const pogodaOpis=(k,dzien)=>k==0?[dzien?'sl':'no','bezchmurnie']:k<3?[dzien?'sl':'no','lekkie chmury']:k==3?['ch','pochmurno']:k<50?['mg','mgła']:k<60?['de','mżawka']:k<70?['de','deszcz']:k<80?['sn','śnieg']:k<83?['de','przelotny deszcz']:k<90?['sn','przelotny śnieg']:['bu','burza'];
