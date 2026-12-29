const $=i=>document.getElementById(i);let dane,zegar;const KIOSK=location.hostname=='127.0.0.1';const TELEFON=!KIOSK&&matchMedia('(pointer:coarse)').matches&&Math.min(screen.width,screen.height)<=600;let TV=KIOSK||TELEFON;try{const t=localStorage.getItem('tryb')??sessionStorage.getItem('tryb');if(!KIOSK&&t!=null)TV=t=='tv'}catch{}
document.querySelectorAll('[data-jez]').forEach(b=>{b.setAttribute('aria-pressed',b.dataset.jez==document.documentElement.lang);b.onclick=()=>{if(b.dataset.jez==document.documentElement.lang)return;document.cookie='jezyk='+b.dataset.jez+';path=/;max-age=31536000;samesite=strict;secure';location.reload()}});
function zwarty(z){document.documentElement.classList.toggle('zwarty',z);$('gZwarty').setAttribute('aria-pressed',z)}
try{zwarty(localStorage.getItem('zwarty')=='1')}catch{}
$('gZwarty').onclick=()=>{const z=!document.documentElement.classList.contains('zwarty');zwarty(z);try{localStorage.setItem('zwarty',z?'1':'0')}catch{}dispatchEvent(new Event('resize'))};
function powiedz(t,zle){const k=$('komunikat');k.textContent=t;k.className=zle?'zle':'';k.hidden=false;clearTimeout(zegar);if(!zle)zegar=setTimeout(()=>k.hidden=true,7000)}
function el(n,w,...d){const e=Object.assign(document.createElement(n),w);e.append(...d);return e}
function tabela(naglowki,wiersze,pusto){if(!wiersze.length)return el('p',{textContent:pusto});
return el('table',{},el('thead',{},el('tr',{},...naglowki.map(n=>el('th',{textContent:n,scope:'col'})))),el('tbody',{},...wiersze.map(w=>el('tr',{},...w.map(k=>el('td',{},k??''))))))}
function miara(p){const i=el('i',{});i.style.width=Math.min(100,Math.max(0,p))+'%';const m=el('div',{className:'miara'},i);m.setAttribute('aria-hidden','true');return m}
const NS='http://www.w3.org/2000/svg';
function svg(n,w,...d){const e=document.createElementNS(NS,n);for(const k in w)e.setAttribute(k,w[k]);e.append(...d);return e}
function ikona(n,kolor){const s=svg('svg',{class:'i','aria-hidden':'true'},svg('use',{href:'#i-'+n}));if(kolor)s.style.color='var(--'+kolor+')';return s}
// Dysk podlaczony przez USB ma wlasna ikone, z opisem dla czytnikow ekranu.
function ikonaDysku(usb){const s=ikona(usb?'dysk-usb':'dysk');if(usb){s.classList.add('usb');s.removeAttribute('aria-hidden');s.setAttribute('role','img');s.setAttribute('aria-label','Dysk USB');s.append(svg('title',{},'Dysk USB'))}return s}
async function akcja(b,f){const t=b.textContent,z=[...document.querySelectorAll('button')].filter(x=>!x.disabled);z.forEach(x=>x.disabled=true);b.textContent='Chwileczkę…';
try{await f()}catch(e){powiedz(e.message,true)}finally{b.textContent=t;z.forEach(x=>{if(x.id!='zapisz'&&x.id!='cofnij')x.disabled=false});if(b.id=='zapisz'||z.some(x=>x.id=='zapisz'))brudne(!b.zapisane);b.zapisane=false}}
addEventListener('bakaj-wylogowano',()=>{$('panel').hidden=true;$('logowanie').hidden=false});
