// ---------- ustawienia: siec i wykrywanie ----------
let usDane=null;const kosz=(w,n)=>{const b=atr(el('button',{type:'button',className:'kwadrat maly',title:'Usuń'},ikona('kosz')),{'aria-label':n});b.onclick=()=>w.remove();return b},IKONY_N={dom:'Dom',siec:'Sieć',wifi:'Wi-Fi',lan:'Kabel',karta:'Karta',dyski:'Dyski',cpu:'Procesor',glob:'Internet',film:'Film',udzial:'Udział',skan:'Skaner',ustaw:'Ustawienia'};
function vWiersz(v){const w=el('div',{className:'edyt'});w.append(atr(el('input',{type:'number',min:1,max:4094,value:v.nr||'',name:'nr',placeholder:'Nr'}),{'aria-label':'Numer VLAN'}),atr(el('input',{type:'text',value:v.nazwa||'',name:'nazwa',maxLength:40,placeholder:'Nazwa, np. Smart home'}),{'aria-label':'Nazwa'}),atr(el('input',{type:'text',value:v.siec||'',name:'siec',placeholder:'Sieć, np. 192.168.20.0/24'}),{'aria-label':'Adres sieci'}),kosz(w,'Usuń VLAN'));return w}
function ktWiersz(k){const w=el('div',{className:'edyt'}),i=el('select',{name:'ikona'},...usDane.ikony.map(x=>el('option',{value:x,textContent:IKONY_N[x]})));i.value=k.ikona;w.dataset.id=k.id||'';w.append(atr(el('input',{type:'color',name:'kolor',value:k.kolor}),{'aria-label':'Kolor'}),atr(el('input',{type:'text',name:'nazwa',value:k.nazwa,maxLength:40}),{'aria-label':'Nazwa kategorii'}),atr(i,{'aria-label':'Ikona'}),kosz(w,'Usuń kategorię'));return w}
const NAZWY_U={dns:['DNS','Nazwy z routera lub serwera DNS.'],netbios:['NetBIOS','Nazwy komputerów z Windows i części dysków NAS.'],mdns:['mDNS','Urządzenia Apple, Chromecasty, drukarki i Linux.'],upnp:['UPnP','Telewizory, routery i głośniki. Podaje też model.'],producent:['Producent','Rozpoznany po adresie MAC z bazy w systemie.']};
async function redirectControl(data){
 const b=$('redirectToggle'),s=$('redirectStatus');
 b.disabled=true;s.textContent='Proszę czekać…';
 try{
 b.checked=(await api('https-redirect',data)).ok;
 s.textContent=b.checked?'Włączone':'Wyłączone';b.disabled=false
 }catch(e){s.textContent=e.message;if('enabled' in data)await redirectControl({})}
}
$('redirectToggle').onchange=e=>redirectControl({enabled:e.target.checked});
async function siecUst(){redirectControl({});usDane=await api('siec-ustawienia');$('vLista').replaceChildren(...usDane.vlany.map(vWiersz));$('ktLista').replaceChildren(...usDane.kategorie.map(ktWiersz));$('nzLista').replaceChildren(...Object.entries(NAZWY_U).map(([k,[n,o]])=>el('label',{className:'sw'},el('b',{textContent:n}),el('span',{className:'pole'},el('input',{type:'checkbox',name:k,checked:usDane.nazwy[k]}),'Używaj'),el('small',{textContent:o}))));}
const zbierz=(id,pola)=>[...$(id).children].map(w=>Object.fromEntries([['id',w.dataset.id],...pola.map(p=>[p,w.querySelector('[name='+p+']').value])]));
$('vDodaj').onclick=()=>{const w=vWiersz({});$('vLista').append(w);w.firstChild.focus()};$('vZapisz').onclick=e=>akcja(e.target,async()=>{powiedz((await api('vlany',{vlany:zbierz('vLista',['nr','nazwa','siec'])})).ok);mDane=null;await siecUst()});
$('ktDodaj').onclick=()=>{const w=ktWiersz({nazwa:'',kolor:'#58a6ff',ikona:'karta'});$('ktLista').append(w);w.children[1].focus()};$('ktZapisz').onclick=e=>akcja(e.target,async()=>{powiedz((await api('kategorie',{kategorie:zbierz('ktLista',['nazwa','kolor','ikona'])})).ok);mDane=null;await siecUst()});
$('nzZapisz').onclick=e=>akcja(e.target,async()=>powiedz((await api('wykrywanie',Object.fromEntries([...$('nzLista').querySelectorAll('input')].map(i=>[i.name,i.checked])))).ok));

