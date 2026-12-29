// ---------- drogi filmow: kto zobaczy film z danego folderu ----------
let ftDostep=null;const ftDorosly=f=>/dorosl|dorośl|adult|18\+/i.test(f);
const ftBiblioteka=cel=>{const c=cel.trim().replace(/^\/+|\/+$/g,'');return ftDostep&&c?ftDostep.biblioteki.find(b=>c==b.folder||c.startsWith(b.folder+'/')):null};
function ftKto(widza){return el('span',{className:'ftKto'},...ftDostep.konta.map(k=>{const t=widza.some(w=>w.login==k.login),i=el('i',{className:t?'tak':'nie',textContent:k.login});i.title=t?'Widzi te filmy':'Nie widzi tych filmów';return i}))}
// Uzupelnia karte o biblioteke, konta i ostrzezenia. Pol do wpisywania nie rusza, wiec mozna ja wolac w trakcie edycji.
function ftOpisz(w){const t=w.czytaj(),b=ftBiblioteka(t.cel),[hot,,bib,kto]=w.querySelector('.ftDroga').children,u=w.querySelector('.ftOstrz'),nic=x=>el('span',{textContent:x});
hot.lastChild.replaceWith(t.hotfolder?el('b',{textContent:t.tag?'torrenty/'+t.tag:'—'}):nic('wyłączony, tag nadajesz ręcznie'));
bib.lastChild.replaceWith(!ftDostep?nic('Sprawdzam…'):ftDostep.blad?nic('—'):b?el('b',{textContent:b.tytul}):nic('brak'));
kto.lastChild.replaceWith(!ftDostep?nic('Sprawdzam…'):ftDostep.blad?nic('—'):b?b.konta.length?ftKto(b.konta):nic('nikt'):nic('nikt'));
const obce=b?b.konta.filter(k=>!k.pelny).map(k=>k.login):[],o=!ftDostep||ftDostep.blad||!t.cel.trim()?'':!b?'Tego folderu nie ma w żadnej bibliotece Jellyfina, więc filmów z niego nikt tam nie zobaczy.':ftDorosly(t.cel)&&obce.length?'Uwaga: to folder dla dorosłych, a widzi go konto: '+obce.join(', ')+'. Zmień to w Jellyfin: Kokpit → Użytkownicy → konto → Dostęp.':!b.konta.length?'Żadne konto nie widzi tej biblioteki. Zmień to w Jellyfin: Kokpit → Użytkownicy → konto → Dostęp.':'';
u.textContent=o;u.hidden=!o;w.classList.toggle('zle',!!o)}
function ftOdswiez(){[...$('tagi').children].forEach(ftOpisz);$('ftBlad').hidden=!(ftDostep&&ftDostep.blad);$('ftBlad').textContent=ftDostep&&ftDostep.blad?'Nie udało się sprawdzić, kto widzi filmy. '+ftDostep.blad:''}
async function drogi(){ftPlan();ftDostep=await api('dostep');ftOdswiez()}
// ---------- kreator: folder, hotfolder i tag za jednym razem ----------
function ftDane(){const f=$('ftNowa').elements,n=f.nazwa.value.trim().replace(/\s+/g,'_'),d=f.kto.value=='dorosli',c=n&&d&&!ftDorosly(n)?n+'_Dorosli':n;return{nazwa:c,dorosli:d,tag:'Jellyfin-'+c,cel:'Jellyfin/'+c,film:f.co.value=='film'}}
function ftPlan(){const d=ftDane(),n=d.nazwa;$('ftPlan').replaceChildren(el('strong',{textContent:'Powstanie:'}),...[['Folder na filmy: ',n?d.cel:'…'],['Hotfolder na pliki .torrent: ',n?'torrenty/'+d.tag:'…'],['Tag: ',n?d.tag:'…']].map(([a,b])=>el('span',{},a,el('b',{textContent:b}))))}
$('ftNowa').oninput=()=>{$('ftUwaga').textContent='';ftPlan()};
$('ftNowa').onsubmit=e=>{e.preventDefault();const d=ftDane(),blad=t=>{$('ftUwaga').textContent=t};if(!/^[\p{L}\p{N}_][\p{L}\p{N}_-]*$/u.test(d.nazwa))return blad('Nazwa może mieć litery, cyfry, spacje, - i _.');
if(!$('zapisz').disabled)return blad('Masz niezapisane zmiany w kartach powyżej. Najpierw je zapisz albo cofnij.');
if(dane.tagi.some(t=>t.tag.toLowerCase()==d.tag.toLowerCase()||t.cel.toLowerCase()==d.cel.toLowerCase()))return blad('Taka droga już jest. Wybierz inną nazwę.');
akcja($('ftUtworz'),async()=>{try{await api('tagi',{tagi:[...dane.tagi,{tag:d.tag,cel:d.cel,nazwy:d.film,hotfolder:true}]})}catch(x){return blad(x.message)}
dane=await api('stan');rysujReszte();rysujTagi();$('ftNowa').reset();ftPlan();const k=ftDostep?ftDostep.konta.filter(x=>x.pelny||!d.dorosli).map(x=>x.login).join(', '):'',ma=ftBiblioteka(d.cel),j=el('a',{href:'http://'+location.hostname+':8096/web/#/dashboard/libraries',target:'_blank',rel:'noopener',textContent:'Otwórz biblioteki w Jellyfin'});
$('ftWynik').replaceChildren(el('strong',{textContent:'Gotowe. Folder, hotfolder i tag już działają.'}),...(ma?[]:[el('p',{textContent:'Zostało pokazać folder w Jellyfin. Robi się to raz:'}),el('ol',{},el('li',{},'Dodaj bibliotekę typu ',el('b',{textContent:d.film?'Filmy':'Seriale'}),' z folderem ',el('b',{textContent:'/media/'+d.cel}),'.'),el('li',{},'W Kokpit → Użytkownicy → konto → Dostęp zaznacz ją tylko dla: ',el('b',{textContent:k||'—'}),'.')),j]));$('ftWynik').hidden=false;await drogi()})};
