// ---------- karty sieciowe ----------
// Adres IP w czterech okienkach, jak w Windows: kropka albo trzy cyfry przenosza dalej, Backspace w pustym okienku wraca, wkleic mozna caly adres.
function poleIP(nazwa,v){const o=[0,1,2,3].map(n=>atr(el('input',{type:'text',maxLength:3,autocomplete:'off'}),{inputmode:'numeric','aria-label':nazwa+' '+(n+1)+'/4'})),idz=n=>{if(o[n]){o[n].focus();o[n].select()}},wpisz=x=>o.forEach((e,n)=>e.value=(x||'').split('.')[n]||'');wpisz(v);
o.forEach((e,n)=>{e.oninput=()=>{const kropka=/[.,]/.test(e.value);e.value=e.value.replace(/\D/g,'');if(e.value&&(kropka||e.value.length==3)&&document.activeElement==e)idz(n+1)};
e.onkeydown=z=>{if(z.key=='Backspace'&&!e.value&&n){z.preventDefault();o[n-1].focus()}else if(z.key=='ArrowLeft'&&!e.selectionEnd&&n){z.preventDefault();idz(n-1)}else if(z.key=='ArrowRight'&&e.selectionStart==e.value.length&&n<3){z.preventDefault();idz(n+1)}};
e.onpaste=z=>{const x=z.clipboardData.getData('text').trim().split('/')[0];if(/^\d{1,3}(\.\d{1,3}){3}$/.test(x)){z.preventDefault();wpisz(x);idz(3)}}});
const w=atr(el('div',{className:'ksPole'},el('span',{textContent:nazwa}),el('span',{className:'ksIP'},...o.flatMap((e,n)=>n?[el('i',{textContent:'.'}),e]:[e]))),{role:'group','aria-label':nazwa});
return{w,puste:()=>o.every(e=>!e.value),wez:()=>{const x=o.map(e=>e.value);if(x.some(y=>!y||+y>255)){(o.find(e=>!e.value||+e.value>255)).focus();throw Error(nazwa+': wpisz cztery liczby od 0 do 255.')}return x.map(Number).join('.')}}}
const maskaZ=n=>[0,1,2,3].map(i=>256-2**(8-Math.max(0,Math.min(8,n-8*i)))).join('.'),dlugoscMaski=m=>{const b=m.split('.').map(x=>(+x).toString(2).padStart(8,'0')).join('');if(!/^1+0+$/.test(b))throw Error('Maska podsieci jest nieprawidłowa. W domu to prawie zawsze 255.255.255.0.');return b.indexOf('0')};
function kartaSieci(k,blok){const[ip,dl]=(k.adresy[0]||'').split('/'),jest=!!k.uuid,recznie=k.tryb=='reczne';
const w=el('div',{className:'ksKarta'},el('div',{className:'ksGora'},ikona(k.typ=='Wi-Fi'?'wifi':'karta'),el('div',{},el('div',{className:'nazwa',textContent:k.typ+' ('+k.karta+')'}),el('small',{textContent:'MAC '+k.mac})),odz(jest?'Połączona':'Niepołączona',jest?'z':'s')),
el('div',{className:'ksAdres'},el('small',{textContent:'Adres IP'}),el('strong',{textContent:ip||'Brak adresu'}),jest?el('small',{textContent:recznie?'ustawiony ręcznie':'z DHCP'}):''));
if(!jest){w.append(el('p',{textContent:'Podłącz kabel albo połącz się z Wi-Fi, żeby zmienić ustawienia tej karty.'}));return w}
const s=atr(el('button',{type:'button',className:'ksSuwak',disabled:blok},el('i',{})),{role:'switch','aria-label':'Ręczny adres IP karty '+k.karta}),dh=el('span',{textContent:'DHCP (automatycznie)'}),re=el('span',{textContent:'Ręcznie'});
const a=poleIP('Adres IP',ip),m=poleIP('Maska podsieci',maskaZ(+dl||24)),b=poleIP('Brama domyślna',k.brama),d1=poleIP('Preferowany serwer DNS',k.dns[0]),d2=poleIP('Alternatywny serwer DNS',k.dns[1]);
const pola=el('div',{className:'ksPola'},el('div',{},a.w,m.w,b.w),el('div',{},d1.w,d2.w,el('small',{textContent:'Alternatywny serwer DNS może zostać pusty.'}))),z=el('button',{type:'button',className:'glowny',textContent:'Zastosuj',disabled:blok}),opis=el('small',{});z.setAttribute('aria-label','Zastosuj ustawienia karty '+k.karta);const dol=el('div',{className:'rzad'},z,opis);
let r=recznie;const pokaz=()=>{s.setAttribute('aria-checked',r);dh.className=r?'':'tu';re.className=r?'tu':'';pola.hidden=!r;dol.hidden=!r&&!recznie;opis.textContent=r?'Wybierz adres, którego router nie rozdaje innym urządzeniom.':'Adres przydzieli router, więc może być inny niż teraz.'};pokaz();s.onclick=()=>{r=!r;pokaz()};
z.onclick=()=>akcja(z,async()=>{const d={karta:k.karta,tryb:r?'reczne':'dhcp'};if(r){d.adres=a.wez()+'/'+dlugoscMaski(m.wez());d.brama=b.wez();d.dns=[d1.wez(),...(d2.puste()?[]:[d2.wez()]),...k.dns.slice(2,3)].join(',')}const o=await api('siec',d);powiedz(o.ok);setTimeout(sledzSiec,3000)});
w.append(el('div',{className:'ksTryb'},dh,s,re),pola,dol);return w}
let bylaZmiana=false,sledziSiec=false,polaczone=[],wszystkieKarty=[];
async function siec(){const s=await api('siec'),c=s.czeka&&s.czeka.karta?s.czeka:null;$('siecCzeka').hidden=!c;
if(c){const o=$('siecOpis');o.textContent='Zmiana na '+c.karta+' czeka na potwierdzenie. Zostało '+c.zostalo+' s. ';if(c.adres&&c.adres!=location.hostname){const u='http://'+c.adres+':'+location.port;o.append('Sprawdź, czy działa nowy adres: ',el('a',{href:u,textContent:u}))}}
if(!c||!bylaZmiana)$('karty').replaceChildren(...s.karty.map(k=>kartaSieci(k,!!c)));
wszystkieKarty=s.karty;polaczone=s.karty.filter(k=>k.adresy.length);for(const w of document.querySelectorAll('[data-karty]')){const v=w.value;w.replaceChildren(...polaczone.map(k=>el('option',{value:k.karta,textContent:k.typ+' ('+k.adresy[0].split('/')[0]+')'})));if(polaczone.some(k=>k.karta==v))w.value=v}
if(bylaZmiana&&!c&&s.ostatnio)powiedz(s.ostatnio);bylaZmiana=!!c;if(c)sledzSiec();return c}
async function sledzSiec(){if(sledziSiec)return;sledziSiec=true;const koniec=Date.now()+300000;try{while(Date.now()<koniec){try{if(!await siec())break}catch(e){if(!$('logowanie').hidden)break;$('siecOpis').textContent='Ten adres teraz nie odpowiada. Jeśli zmienił się adres serwera, otwórz panel pod nowym. Bez potwierdzenia poprzedni wróci sam.';$('siecCzeka').hidden=false}await new Promise(r=>setTimeout(r,3000))}}finally{sledziSiec=false}}
$('siecTak').onclick=e=>akcja(e.target,async()=>{const r=await api('siec-potwierdz',{});bylaZmiana=false;await siec();powiedz(r.ok)});
$('siecNie').onclick=e=>akcja(e.target,async()=>{const r=await api('siec-cofnij',{});bylaZmiana=false;await siec();powiedz(r.ok)});

