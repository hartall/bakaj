// Udawany serwer do tools/symulacja.py. Podmienia tylko fetch; ekran, okna i maszyna stanow sa prawdziwe (web/desktop/js/aktualizacja-panelu.js).
const SYM={sukces:'GitHub: udana aktualizacja',brak:'GitHub: brak aktualizacji',siec:'GitHub: błąd sieci',cofnieto:'GitHub: nowa wersja nie rusza',plik:'Plik z komputera',zly:'Uszkodzony plik',cofanie:'Poprzednia wersja'};
let symS='sukces',symPraca=null,symKiedy=Date.now()/1000-7200,symBlad=null,symEtap='',symAnuluj=false;
const symWersja='1.78.1',symWydanie={wersja:'1.79.0',data:'2026-12-29',rozmiar:8296000,opis:'- Nowy ekran aktualizacji z oknami krok po kroku.\n- Wgrywanie pliku przez przeciągnięcie.\n- Powrót do wybranej wersji z listy.'};
const symSpij=ms=>new Promise(r=>setTimeout(r,ms)),symOdp=(d,kod=200)=>new Response(JSON.stringify(d),{status:kod}),symZle=t=>symOdp({blad:t},400);
function symStan(){return{wersja:symWersja,kopie:[{id:'20261229-195845',wersja:'1.78.0'},{id:'20261228-232058',wersja:'1.77.0'},{id:'20261227-101500',wersja:'1.76.2'}],wynik:symPraca||{},
github:{repo:'hartall/bakaj',kiedy:symKiedy,wydanie:symS=='brak'?{...symWydanie,wersja:symWersja}:symWydanie,nowsza:symS!='brak',etap:symEtap,blad:symBlad}}}
function symPisz(tekst,w){symPraca={...symPraca,tekst,...w,log:[...symPraca.log,{t:Date.now()/1000,tekst}]}}
async function symInstaluj(zrodlo,na){const nr=String(Date.now());symAnuluj=false;symPraca={stan:'trwa',nr,zrodlo,z:symWersja,na,krok:'',ulamek:null,log:[],kiedy:Date.now()/1000,tekst:''};
(async()=>{if(zrodlo=='github'){const razem=symWydanie.rozmiar;symPisz('Pobieram paczkę z GitHuba…',{krok:'pobieranie',razem,pobrano:0,ulamek:0,anuluj:true});for(let i=1;i<=20;i++){await symSpij(170);if(symAnuluj){symPraca=null;return}symPraca={...symPraca,pobrano:razem*i/20,ulamek:i/20}}
symPisz('Rozpakowuję i sprawdzam pliki…',{krok:'rozpakowanie',ulamek:null});await symSpij(700);if(symAnuluj){symPraca=null;return}}
symPisz('Uruchamiam nową wersję na próbę…',{krok:'weryfikacja',ulamek:null,anuluj:false});await symSpij(1500);symPisz('Zapisuję kopię obecnej wersji…',{krok:'kopia'});await symSpij(900);
symPisz('Podmieniam pliki…',{krok:'wgrywanie'});for(let i=1;i<=5;i++){await symSpij(250);symPraca={...symPraca,ulamek:i/5}}
symPisz('Uruchamiam panel ponownie…',{krok:'restart',ulamek:null});await symSpij(2500);
if(symS=='cofnieto'){symPisz('Nowa wersja nie uruchomiła się prawidłowo. Wracam do poprzedniej wersji…',{});await symSpij(1500);symPisz('Nowa wersja nie uruchomiła się prawidłowo. Panel sam wrócił do poprzedniej wersji.',{stan:'cofnieto'})}
else symPisz('Panel został zaktualizowany i działa.',{stan:'ok'})})();return symOdp({ok:{nr}})}
window.fetch=async(adres,o={})=>{const n=String(adres).replace('/api/',''),d=o.body?JSON.parse(o.body):{};await symSpij(60);
if(n=='aktualizacja')return symPraca&&symPraca.krok=='restart'&&symPraca.stan=='trwa'?Promise.reject(Error('restart')):symOdp(symStan());
if(n=='zajety')return symOdp({powod:'',przerwij:''});
if(n=='aktualizacja-github'){symBlad=null;for(const e of['laczenie','pobieranie','wersja']){symEtap=e;await symSpij(700);if(o.signal&&o.signal.aborted)throw Error('anulowano');if(symS=='siec'){symEtap='';const tekst='Nie udało się połączyć z GitHubem. Sprawdź internet i spróbuj jeszcze raz.';symBlad={tekst,kiedy:Date.now()/1000};return symZle(tekst)}}symEtap='';symKiedy=Date.now()/1000;return symOdp({ok:symStan()})}
if(n=='aktualizacja-sprawdz'){await symSpij(900);return symS=='zly'?symZle('Nie udało się otworzyć paczki. Wgraj plik .tar.gz albo .zip bez hasła.'):symOdp({ok:{id:'a1',wersja:'1.79.0',obecna:symWersja,starsza:false,zmienione:['panel.py','panel.html','jezyk.py'],dodane:['bakaj/services/nowy.py'],usuniete:[],admin:[],plikow:171}})}
if(n=='aktualizacja-anuluj'){symAnuluj=true;return symOdp({ok:'Anulowano. Nic nie zmieniono.'})}
if(n=='aktualizacja-start'||n=='aktualizacja-wgraj'){if(d.haslo=='zle')return symZle('Hasło do panelu jest nieprawidłowe.');return d.kopia?symInstaluj('kopia',symStan().kopie.find(k=>k.id==d.kopia).wersja):symInstaluj(n.endsWith('start')?'github':'plik','1.79.0')}
return symZle('Symulacja nie zna adresu '+n)};
// Cala sciezka jednym kliknieciem. Haslo jest zmyslone i nigdzie nie wychodzi.
async function symulacjaAktualizacji(co){if(paStan)return;symS=co;symPraca=symBlad=null;paRysuj(symStan());const czekaj=async s=>{while(paStan!=s){if(!paStan&&s!='')await symSpij(50);await symSpij(80)}},wpisz=async()=>{await symSpij(1800);$('paHaslo').value='symulacja';$('paOkF').requestSubmit()};
if(co=='plik'||co=='zly'){paWybrany(new File(['x'.repeat(8000)],'bakaj-1.79.0.tar.gz'));await symSpij(900);$('paZPliku').click();if(co=='plik'){await czekaj('plik');await wpisz()}}
else if(co=='cofanie'){paCofnij();await wpisz()}
else{paSprawdz();if(co=='sukces'||co=='cofnieto'){await czekaj('nowa');await wpisz()}}}
$('symGuziki').append(...Object.entries(SYM).map(([k,t])=>{const b=el('button',{type:'button',textContent:t});b.dataset.s=k;b.onclick=()=>symulacjaAktualizacji(k);return b}));
paRysuj(symStan());
