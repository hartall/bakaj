// Ktory interfejs jest wlaczony. Widok rysuje tylko na swoim ekranie, a po przelaczeniu trybu dostaje ostatni stan (widokiRysuj).
// Telefon ma wlasny naglowek i menu (mobile/js/telefon.js), a listy rysuje tak jak telewizor: widok(['tv','telefon'],...).
let TEL=false; // ustawia trybSkala
// Filmy z biblioteki odtwarza tylko telewizor podlaczony do Raspberry Pi; serwer pilnuje tego samego (trasy.TYLKO_TELEWIZOR).
const ODTWARZA=KIOSK;
const ekran=()=>!TV?'komputer':TEL?'telefon':'tv',widoczna=()=>!$('panel').hidden&&!document.hidden,widoki=[];
function widok(gdzie,m,rysuj){const w=()=>{if(m.pelny&&[].concat(gdzie).includes(ekran()))rysuj(m.stan)};m.sledz(w);widoki.push(w)}
function widokiRysuj(){for(const w of widoki)try{w()}catch(e){console.error(e)}}
function odpytuj(ms,kiedy,pobierz){setInterval(()=>{if(widoczna()&&kiedy())pobierz()},ms)}
