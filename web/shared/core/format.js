// Zamiana liczb i dat na tekst.
const GB=b=>b>=1e12?(b/1e12).toLocaleString('pl',{maximumFractionDigits:2})+' TB':(b/1e9).toLocaleString('pl',{maximumFractionDigits:b<1e10?1:0})+' GB';
const predkosc=b=>b>=1e6?(b/1e6).toLocaleString('pl',{maximumFractionDigits:1})+' MB/s':Math.round(b/1e3)+' kB/s';
function zostalo(s){return s>=8640000?'':s<60?'poniżej minuty':s<3600?Math.round(s/60)+' min':s<86400?Math.floor(s/3600)+' godz. '+Math.round(s%3600/60)+' min':Math.floor(s/86400)+' dni'}
const rozm=b=>b>=1e9?(b/1e9).toLocaleString('pl',{maximumFractionDigits:2})+' GB':b>=1e6?(b/1e6).toLocaleString('pl',{maximumFractionDigits:1})+' MB':b>=1e3?Math.round(b/1e3)+' kB':b+' B';
function temuPl(m){return m==null?'nigdy':m<1?'teraz':m<60?m+' min temu':m<2880?m/60+' godz. temu':m/1440+' dni temu'}
const liczbaPl=x=>x==null?'brak':x.toLocaleString('pl',{maximumFractionDigits:1}),kiedy=(t,dluga)=>new Date(t*1000).toLocaleString('pl',dluga?{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'}:{hour:'2-digit',minute:'2-digit'});
const kiedyPl=t=>t?kiedy(t,true):'nigdy',liczbaStala=(x,m)=>x.toLocaleString('pl',{minimumFractionDigits:m,maximumFractionDigits:m});
const ROZM=b=>(b/1e9).toLocaleString('pl',{maximumFractionDigits:1,minimumFractionDigits:1})+' GB';
// Tekst do porownywania: male litery bez polskich znakow i znakow przestankowych.
const uprosc=t=>t.toLowerCase().replace(/ł/g,'l').normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/[^a-z0-9]+/g,' ').trim();
