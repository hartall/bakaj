// ---------- pulpit: publiczny adres, karty i fala ----------
let ispDane=null;
// panel dziala po http, gdzie navigator.clipboard nie jest dostepny
function kopiuj(t){const p=el('textarea',{value:t}),f=document.activeElement;p.style.position='fixed';p.style.opacity=0;document.body.append(p);p.select();const ok=document.execCommand('copy');p.remove();if(f)f.focus();powiedz(ok?'Skopiowano '+t:'Nie udało się skopiować. Zaznacz adres ręcznie.',!ok)}
function rysujInternet(){const i=ispDane&&(ispDane.find(x=>x.karta==$('speedKarta').value)||{}),czeka='Sprawdzam…';
$('internet').replaceChildren(el('div',{},el('span',{textContent:'Publiczny adres IP'}),el('strong',{textContent:i?i.ip||'Brak internetu':czeka})),el('div',{},el('span',{},'Wykryty ISP',i&&i.isp?ikona('ok'):''),el('strong',{textContent:i?i.isp||'Nieznany':czeka})))}
async function lacza(){$('lacza').replaceChildren(...wszystkieKarty.map(k=>{const ip=k.adresy.map(a=>a.split('/')[0]).join(', '),w=el('div',{className:'lacze'},el('span',{className:'kropka'+(ip?'':' nie'),role:'img',ariaLabel:ip?'Połączenie aktywne':'Niepołączona',title:ip?'Połączenie aktywne':'Niepołączona'}),ikona(k.typ=='Wi-Fi'?'wifi':'lan'),el('span',{textContent:k.typ+' ('+k.karta+')'}),el('code',{textContent:ip||'Niepołączona'}));
if(ip){const b=el('button',{type:'button',className:'kwadrat maly',title:'Kopiuj adres'},ikona('kopiuj'));b.setAttribute('aria-label','Kopiuj adres '+ip);b.onclick=()=>kopiuj(ip);w.append(b)}return w}));
rysujInternet();ispDane=(await api('isp')).lacza;rysujInternet()}
$('speedKarta').onchange=rysujInternet;
$('odswiezPulpit').onclick=async e=>{const b=e.currentTarget;b.disabled=true;try{await STRONY.pulpit()}catch(x){powiedz(x.message,true)}finally{b.disabled=false}};
{const f=$('fala');f.append(svg('defs',{},svg('linearGradient',{id:'falaK',gradientUnits:'userSpaceOnUse',x1:0,y1:0,x2:900,y2:0},...[[0,'#2f81f7',0],[.2,'#2f81f7',.7],[.55,'#2f81f7',.9],[.8,'#22b8e6',.9],[1,'#22b8e6',0]].map(([o,c,a])=>svg('stop',{offset:o,'stop-color':c,'stop-opacity':a})))));
for(let n=0;n<20;n++){const t=n/19;let d='';for(let x=0;x<=900;x+=15){const a=x/900,s=Math.max(0,Math.sin(a*Math.PI))**.6;d+=(x?'L':'M')+x+' '+(60+s*(43*Math.sin(a*8.2-2.4+t*.9)*(1-1.35*t)+14*Math.sin(a*4+t*2.2))).toFixed(1)}f.append(svg('path',{d,fill:'none',stroke:'url(#falaK)','stroke-width':.8,'vector-effect':'non-scaling-stroke'}))}}
