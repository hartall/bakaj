// ---------- wykresy ----------
let wDane=null,wAlerty=null,wKursor=null;const WYK=[['cpu','Procesor','cpu','fiolet','%'],['ram','Pamięć RAM','ram','blekit','%'],['temp','Temperatura','temp','zielen','°C']];
async function wykresy(){const g=wGodziny,[d,a]=await Promise.all([api('wykres/'+g),api('alerty')]);if(g!=wGodziny)return;wDane=d;wAlerty=a.konfig;rysujWykresy()}
const PROGRAMY={'qbittorrent-nox':'qBittorrent (torrenty)',qbittorrent:'qBittorrent (torrenty)',jellyfin:'Jellyfin',ffmpeg:'ffmpeg (przetwarzanie filmu)',ffprobe:'ffprobe (sprawdzanie filmów)','Plex Media Serv':'Plex','Plex Transcoder':'Plex (przetwarzanie filmu)','Plex Media Scan':'Plex (skan biblioteki)','panel.py':'ten panel','codziennie.py':'codzienny skan filmów',smbd:'udziały SMB',nmbd:'udziały SMB',dockerd:'Docker',containerd:'Docker','rpi-connectd':'Raspberry Pi Connect',apt:'aktualizacje systemu','apt-get':'aktualizacje systemu',dpkg:'aktualizacje systemu','unattended-upgr':'aktualizacje systemu','unattended-upgrade':'aktualizacje systemu',systemd:'usługi systemu','systemd-journal':'dziennik systemu','jądro systemu':'system (dyski i sieć)'};
const progPl=n=>PROGRAMY[n]||n;
function opisSkoku(z,d){const dl=d.godziny>24||new Date(z.od*1000).toDateString()!=new Date(d['do']*1000).toDateString(),kon=z['do']+60,min=Math.round((kon-z.od)/60),g=t=>kiedy(t,dl),w=[],j=z.co=='temp'?'°C':'%';
const tyt=(z.co=='cpu'?'Skok procesora do ':z.co=='ram'?'Skok pamięci RAM do ':'Wzrost temperatury do ')+liczbaPl(z.max)+j;
w.push(min<=1?'Trwał najwyżej minutę.':'Trwał około '+trwalo2(min*60)+', do '+kiedy(kon)+'.');
if(z.co!='ram'&&z.ram){const r=z.ram.max-z.ram.przed;w.push(r>=2?(r>=5?'Razem z nim wyraźnie wzrosła pamięć RAM: z ':'Pamięć RAM wzrosła trochę: z ')+liczbaPl(z.ram.przed)+'% do '+liczbaPl(z.ram.max)+'%.':'Pamięć RAM prawie się nie zmieniła ('+liczbaPl(z.ram.max)+'%).')}
if(z.co!='temp'&&z.temp){const r=z.temp.max-z.temp.przed;w.push(z.temp.max>=80?'Temperatura doszła do '+liczbaPl(z.temp.max)+'°C, więc Raspberry Pi zwalniało.':r>=4?'Temperatura wzrosła z '+liczbaPl(z.temp.przed)+'°C do '+liczbaPl(z.temp.max)+'°C, to bezpieczny poziom.':'Temperatura została w normie ('+liczbaPl(z.temp.max)+'°C).')}
else if(z.co=='temp')w.push(z.max>=80?'Od 80°C Raspberry Pi zwalnia, sprawdź chłodzenie.':'Procesor nie miał wtedy skoku.');
const p=z.programy;let kto;if(p===0)kto='Nie wiadomo, który program to był, bo panel nie zapisywał jeszcze wtedy nazw programów.';
else if(!p||!p.length)kto=z.co=='ram'?'Żaden pojedynczy program nie zajął wyraźnie więcej pamięci.':'Żaden pojedynczy program się nie wyróżniał.';
else if(z.co=='ram')kto='Najwięcej pamięci przybyło programom: '+p.map(x=>progPl(x.nazwa)+' (+'+rozmiarPl(x.ram)+')').join(', ')+'.';
else{const s=p.reduce((a,x)=>a+x.max,0);kto=(z.co=='cpu'&&s<z.max/2?'Część obciążenia zrobiły programy, które działały za krótko, żeby je złapać. Z pozostałych najwięcej używały: ':'Najwięcej procesora używał'+(p.length>1?'y':'')+': ')+p.map(x=>progPl(x.nazwa)+' (do '+liczbaPl(x.max)+'%)').join(', ')+'.'}
return el('li',{},el('b',{textContent:g(z.od)+' · '+tyt}),el('p',{textContent:w.join(' ')}),el('p',{textContent:kto}))}
function podsumowanie(d){const o=d.opis,s=el('section',{className:'wopis'},el('h2',{},ikona('dziennik'),'Podsumowanie'));if(!o)return s;const n=o.najwiecej,t=o.typowe,zle=o.skoki.some(z=>z.max>=(z.co=='temp'?80:90)||z.temp&&z.temp.max>=80||z.ram&&z.ram.max>=90);
s.append(el('p',{className:'wstep'},el('strong',{className:zle?'uwaga':'',textContent:!o.ile?'Spokojnie, bez skoków. ':(zle?'⚠ ':'')+'Skoki w tym okresie: '+o.ile+'. '}),'Zwykle procesor pracuje na '+liczbaPl(t.cpu)+'%, pamięć RAM jest zajęta w '+liczbaPl(t.ram)+'%'+(t.temp==null?'':', a temperatura to '+liczbaPl(t.temp)+'°C')+'.'));
if(!o.ile&&n)s.append(el('p',{textContent:'Najwięcej procesor pracował '+kiedy(n.t,true)+': '+liczbaPl(n.cpu)+'%.'+(n.programy&&n.programy.length?' Używały go wtedy: '+n.programy.map(x=>progPl(x.nazwa)+' (do '+liczbaPl(x.max)+'%)').join(', ')+'.':'')}));
if(o.ile>o.skoki.length)s.append(el('p',{textContent:'Poniżej '+o.skoki.length+' największych, od najnowszego.'}));
if(o.ile)s.append(el('ul',{},...o.skoki.map(z=>opisSkoku(z,d))));
if(o.procesy_od==null||o.procesy_od>d.od+120)s.append(el('small',{textContent:o.procesy_od==null?'Nazwy programów pojawią się po pierwszej minucie zapisu.':'Nazwy programów są zapisywane od '+kiedy(o.procesy_od,true)+'.'}));
s.append(el('small',{textContent:'Skok to wynik wyraźnie wyższy niż zwykle: procesor o 15 punktów, pamięć o 5, temperatura o 6°C.'}));return s}
function percentTop(peak){return Math.min(100,Math.max(10,Math.ceil(peak*1.1/10)*10))}
function chartScale(points,i,temp){
 let low=Infinity,high=-Infinity;
 for(const p of points){
  if(p[i]==null)continue;
  low=Math.min(low,p[i]);high=Math.max(high,p[i],p[i+1]??p[i])
 }
 if(!temp)return [0,percentTop(high)];
 if(!Number.isFinite(low))return [30,90];
 const bottom=Math.floor((low-2)/5)*5;
 return [bottom,Math.max(bottom+10,Math.ceil((high+2)/5)*5)]
}
function rysujWykresy(){const d=wDane;if(!d||$('panel').hidden||ktora()!='wykresy')return;wKursor=null;
if(d.punkty.length<2){$('wykresy').replaceChildren(el('section',{},el('p',{textContent:d.opis?'Pomiarów jest jeszcze za mało na wykres z tak długiego okresu. Wybierz krótszy.':'Za mało danych z tego okresu. Pomiary zapisują się co minutę, zajrzyj za kilka minut.'})),...d.opis?[podsumowanie(d)]:[]);return}
const W=Math.max(280,$('wykresy').clientWidth-34),H=150,L=44,D=20,rys=[];
$('wykresy').replaceChildren(...WYK.map(([k,nazwa,ik,kolor,j],n)=>{const c='var(--'+kolor+')',i=1+2*n,sz=d.szczyty[k],prog=wAlerty[k].wl?wAlerty[k].prog:null,[dol,gora]=chartScale(d.punkty,i,k==='temp');
const x=t=>L+(W-L-6)*(t-d.od)/(d.do-d.od),y=v=>8+(H-8-D)*(1-(Math.max(dol,Math.min(gora,v))-dol)/(gora-dol));
const czesci=[];let cz=null,pop=0;for(const p of d.punkty){if(p[i]==null){cz=null;continue}if(!cz||p[0]-pop>2.5*d.krok){cz=[];czesci.push(cz)}cz.push(p);pop=p[0]}
const X=p=>x(Math.max(d.od,p[0])).toFixed(1),linia=(c,o)=>'M'+c.map(p=>X(p)+' '+y(p[o]).toFixed(1)).join('L');
const s=svg('svg',{width:W,height:H,viewBox:'0 0 '+W+' '+H,tabindex:0,role:'img','aria-label':nazwa+(sz?': średnio '+liczbaPl(sz.srednia)+j+', najwyżej '+liczbaPl(sz.max)+j+', '+kiedy(sz.t,true):'')+'. Strzałki w lewo i w prawo pokazują kolejne punkty.'});
for(const v of Array.from({length:((gora-dol)%4===0?5:3)},(_,idx)=>dol+idx*(gora-dol)/((gora-dol)%4===0?4:2)))s.append(svg('path',{d:'M'+L+' '+y(v)+'H'+(W-6),class:'siatka'}),svg('text',{x:L-7,y:y(v)+4,'text-anchor':'end'},v+j));
const ile=Math.max(2,Math.min(8,Math.floor(W/130)));for(let m=0;m<=ile;m++){const t=d.od+(d.do-d.od)*m/ile;s.append(svg('text',{x:x(t),y:H-4,'text-anchor':m==0?'start':m==ile?'end':'middle'},d.godziny>24?new Date(t*1000).toLocaleString('pl',{day:'numeric',month:'numeric',hour:'2-digit',minute:'2-digit'}):kiedy(t)))}
for(const c1 of czesci)s.append(svg('path',{d:linia(c1,i+1)+'L'+X(c1.at(-1))+' '+y(dol)+'L'+X(c1[0])+' '+y(dol)+'Z',style:'fill:'+c,'fill-opacity':.28}),svg('path',{d:linia(c1,i),fill:'none',style:'stroke:'+c,'stroke-width':2,'stroke-linejoin':'round','stroke-linecap':'round'}));
if(prog!=null&&prog>=dol&&prog<=gora)s.append(svg('path',{d:'M'+L+' '+y(prog)+'H'+(W-6),class:'prog'}));
const kr=svg('path',{class:'kursor'}),dy=el('div',{className:'wdymek',hidden:true}),pl=el('div',{className:'wpole'},s,dy);s.append(kr);
rys.push(p=>{if(!p){dy.hidden=true;kr.setAttribute('d','');return}const px=+X(p);kr.setAttribute('d','M'+px+' 8V'+(H-D));dy.hidden=false;dy.replaceChildren(el('small',{textContent:kiedy(p[0],true)}),el('div',{textContent:'Najwyżej '+liczbaPl(p[i+1])+(p[i+1]==null?'':j)}),el('div',{textContent:'Średnio '+liczbaPl(p[i])+(p[i]==null?'':j)}));dy.style.left=(px>W/2?px-dy.offsetWidth-10:px+10)+'px'});
const pokaz=n=>{wKursor=n;rys.forEach(f=>f(n==null?null:d.punkty[n]))};
s.onpointermove=e=>{const t=d.od+(d.do-d.od)*(e.clientX-s.getBoundingClientRect().left-L)/(W-L-6);let b=0;d.punkty.forEach((p,n)=>{if(Math.abs(p[0]-t)<Math.abs(d.punkty[b][0]-t))b=n});pokaz(b)};s.onpointerleave=()=>pokaz(null);s.onblur=()=>pokaz(null);
s.onkeydown=e=>{const r={ArrowLeft:-1,ArrowRight:1}[e.key];if(!r)return;e.preventDefault();pokaz(Math.max(0,Math.min(d.punkty.length-1,(wKursor==null?d.punkty.length-(r<0?0:1):wKursor)+r)))};
const leg=el('div',{className:'legenda'},el('span',{},el('i',{style:'height:2px;background:'+c}),'średnio'),el('span',{},el('i',{style:'height:10px;opacity:.4;background:'+c}),'najwyżej'));if(prog!=null)leg.append(el('span',{},prog>=dol&&prog<=gora?el('i',{className:'lprog'}):'','próg alertu '+prog+j+(prog>gora||prog<dol?' (poza skalą)':'')));
return el('section',{},el('div',{className:'wglowa'},el('h2',{},ikona(ik),nazwa),el('span',{},sz?'Najwyżej ':'',el('strong',{textContent:sz?liczbaPl(sz.max)+j:'Brak danych'}),sz?' ('+kiedy(sz.t,true)+') · średnio '+liczbaPl(sz.srednia)+j:''),leg),pl)}),podsumowanie(d))}
{let z;addEventListener('resize',()=>{clearTimeout(z);z=setTimeout(rysujWykresy,150)})}
