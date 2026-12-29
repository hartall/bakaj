// ---------- zakres czasu ----------
const ZAKRESY=[[24,'24 godziny'],[72,'72 godziny'],[168,'7 dni'],[336,'14 dni'],[720,'30 dni']];
function tekstDaty(t){const d=new Date(t),z=x=>String(x).padStart(2,'0');return d.getFullYear()+'-'+z(d.getMonth()+1)+'-'+z(d.getDate())+' '+z(d.getHours())+':'+z(d.getMinutes())+':'+z(d.getSeconds())}
function zakresy(id,start,f){const w=$(id);w.setAttribute('role','group');w.setAttribute('aria-label','Zakres czasu');w.append(...ZAKRESY.map(([g,n])=>{const b=el('button',{type:'button',textContent:n});b.setAttribute('aria-pressed',g==start);b.onclick=()=>{[...w.children].forEach(x=>x.setAttribute('aria-pressed',x==b));f(g)};return b}))}
let dGodziny=720,aGodziny=720,wGodziny=.5,wUstaw;
zakresy('dZakres',720,g=>{dGodziny=g;rysujDziennik()});zakresy('aZakres',720,g=>{aGodziny=g;rysujAlerty()});
{const w=$('wZakres'),s=el('select',{},el('option',{value:'',textContent:'Dłuższy okres…'}),...ZAKRESY.slice(1).map(([g,n])=>el('option',{value:g,textContent:n})));s.setAttribute('aria-label','Dłuższy okres');
const ustaw=wUstaw=g=>{wGodziny=g;w.querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.g==g));const d=g>24;s.value=d?g:'';s.className=d?'wybrany':'';return wykresy().catch(e=>powiedz(e.message,true))};
w.append(...[[.5,'30 min'],[2,'2 godziny'],[8,'8 godzin'],[24,'1 dzień']].map(([g,n])=>{const b=el('button',{type:'button',textContent:n});b.dataset.g=g;b.setAttribute('aria-pressed',g==wGodziny);b.onclick=()=>ustaw(g);return b}),s);s.onchange=()=>ustaw(+s.value||.5)}

