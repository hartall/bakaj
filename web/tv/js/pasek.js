// ---------- pasek u gory telewizora: widgety i trzy pary walut (wybor w Ustawieniach, zapamietany w przegladarce telewizora) ----------
const PASEK_W=[['zegar','Data i godzina'],['slonce','Wschód i zachód słońca'],['waluty','Kursy walut'],['pogoda','Pogoda']];
const pasekM=magazyn({zegar:true,slonce:true,waluty:true,pogoda:true,pary:['GBP-PLN','USD-PLN','EUR-PLN']});
const pasekPary=s=>s.waluty?s.pary.filter(Boolean):[];
pasekM.sledz(s=>walutyWybierz(pasekPary(s)));
{let z={};try{z=JSON.parse(localStorage.getItem('tvPasek'))||{}}catch{}const s={};for(const[k]of PASEK_W)if(typeof z[k]=='boolean')s[k]=z[k];if(Array.isArray(z.pary)&&z.pary.length==3)s.pary=z.pary.map((p,i)=>paraJest(p)&&z.pary.indexOf(p)==i?p:'');pasekM.ustaw(s)}
function pasekZmien(z){pasekM.ustaw(z);try{localStorage.setItem('tvPasek',JSON.stringify(pasekM.stan))}catch{}walutyOdswiez()}
const paraNapis=p=>p?p.replace('-',' / '):'Wyłączona';
// Para wybrana juz na innej pozycji zamienia sie z nia miejscem, wiec ta sama nie pokaze sie dwa razy.
function pasekPara(i,p){const l=[...pasekM.stan.pary],j=p?l.indexOf(p):-1;if(j>=0)l[j]=l[i];l[i]=p;pasekZmien({pary:l})}
function pasekOkno(i){const o=$('tvPara'),ma=pasekM.stan.pary[i],wyb=(p,...t)=>{const b=el('button',{type:'button'},...t);b.setAttribute('aria-pressed',p==ma);b.onclick=()=>{pasekPara(i,p);o.close()};return b};
$('tvParaT').textContent='Waluta '+(i+1);$('tvParaL').replaceChildren(...PARY.map(([n,na,k])=>el('div',{},el('h3',{textContent:n}),...k.map(x=>wyb(x+'-'+na,el('b',{textContent:x}),el('span',{textContent:WALUTY[x][1]}))))));
$('tvParaD').replaceChildren(wyb('',el('span',{textContent:'Nie pokazuj'})));o.showModal();(o.querySelector('[aria-pressed=true]')||o.querySelector('button')).focus()}
for(const[k,n]of PASEK_W){const b=el('button',{type:'button',className:'setupZazn'},el('i',{}),el('span',{textContent:n}));b.dataset.w=k;b.onclick=()=>pasekZmien({[k]:!pasekM.stan[k]});$('setupWidgety').append(b)}
for(const i of[0,1,2]){const b=el('button',{type:'button'},el('span',{textContent:'Waluta '+(i+1)}),el('b',{}));b.onclick=()=>pasekOkno(i);$('setupPary').append(b)}
$('tvParaZ').onclick=()=>$('tvPara').close();
function pasekUstawienia(s){for(const b of $('setupWidgety').children)b.setAttribute('aria-pressed',s[b.dataset.w]);[...$('setupPary').children].forEach((b,i)=>{b.disabled=!s.waluty;b.lastChild.textContent=paraNapis(s.pary[i])})}
widok('tv',pasekM,pasekUstawienia);pasekUstawienia(pasekM.stan);
