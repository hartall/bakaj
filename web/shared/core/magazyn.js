// Wspolny stan jednej funkcji: features zapisuja przez ustaw, widoki dowiaduja sie przez sledz. Bez HTML i bez pytania, ktory to ekran.
function magazyn(stan){const widzowie=new Set();let pelny=false;
return{get stan(){return stan},get pelny(){return pelny},
ustaw(z){stan={...stan,...z};pelny=true;for(const f of widzowie)try{f(stan)}catch(e){console.error(e)}},
sledz(f){widzowie.add(f);return()=>widzowie.delete(f)}}}
// Pobiera najwyzej raz na dany czas; po nieudanej probie (pobierz zwraca false) szybciej niz po udanej.
function okresowo(pobierz,poUdanej,poNieudanej){let nast=0;return async()=>{if(Date.now()<nast)return;nast=Date.now()+poNieudanej;if(await pobierz())nast=Date.now()+poUdanej}}
