let dkD=null;const dkIkony={jellyfin:'i-graj',qbittorrent:'i-pobierz'};
function dkLink(x,tekst){const a=el('a',{href:(x.adres.https?'https://':'http://')+location.hostname+':'+x.adres.port+'/',target:'_blank',rel:'noopener noreferrer',title:x.nazwa+', otwiera się w nowej karcie'});a.append(...tekst);return a}
function dkIkona(n){const s=document.createElementNS('http://www.w3.org/2000/svg','svg'),u=document.createElementNS('http://www.w3.org/2000/svg','use');s.setAttribute('class','i');u.setAttribute('href','#'+n);s.append(u);return s}
function dkRysuj(d){dkD=d;const l=d.menu?d.lista.filter(x=>x.adres&&!d.ukryte.includes(x.id)):[],jest=!!l.length;$('dkMenu').replaceChildren(...l.map(x=>dkLink(x,[dkIkona(dkIkony[x.id.toLowerCase()]||'i-docker'),el('span',{textContent:x.nazwa})])));
$('dkGr').hidden=$('dkDol').hidden=!jest;$('dolny').classList.toggle('szesc',jest);
$('dkWl').checked=d.menu;$('dkBlad').hidden=!d.blad;$('dkBlad').textContent=d.blad;$('dkInne').hidden=!d.inne;$('dkInne').textContent='Docker uruchamia też kontenery spoza tego pliku: '+d.inne+'. Panel nie może odczytać ich nazw bez praw administratora.';
$('dkLista').replaceChildren(tabela(['Program','Porty','Stan','W menu',''],d.lista.map(x=>{const c=el('input',{type:'checkbox',checked:!d.ukryte.includes(x.id),disabled:!x.adres});c.setAttribute('aria-label',x.nazwa+' w menu');c.onchange=()=>dkZapisz({ukryte:c.checked?dkD.ukryte.filter(i=>i!=x.id):[...dkD.ukryte,x.id]});
let o='';if(x.adres){o=dkLink(x,['Otwórz']);o.setAttribute('aria-label','Otwórz '+x.nazwa+' w nowej karcie')}
return[el('div',{},el('strong',{textContent:x.nazwa}),el('small',{textContent:x.obraz})),[...new Set(x.porty.map(p=>p.port+(p.typ=='tcp'?'':' '+p.typ.toUpperCase())))].join(', ')||'Brak',x.dziala==null?odz('Nieznany','s'):x.dziala?odz('Działa','z'):odz('Nie odpowiada','c'),el('label',{},c),o]}),d.blad?'':'W pliku compose.yaml nie ma żadnych programów.'))}
async function dkLaduj(){dkRysuj(await api('docker'))}
async function dkZapisz(z){const n={menu:dkD.menu,ukryte:dkD.ukryte,...z};try{const r=await api('docker',n);dkRysuj({...dkD,...n});powiedz(r.ok)}catch(e){dkRysuj(dkD);powiedz(e.message,true)}}
$('dkWl').onchange=()=>dkZapisz({menu:$('dkWl').checked});$('dkOdswiez').onclick=()=>akcja($('dkOdswiez'),dkLaduj);var LADUJ={docker:dkLaduj,system:systemUst,email:ntLoad,api:bazyUst,siec:siecUst,harmonogram:harmonogramy,wtyczki:wtyczki,aktywnosc:aktywnosc};

