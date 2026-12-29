// Biblioteka filmow i seriali (serwer: biblioteka.py, jf.py): jedna lista, wyszukiwanie, kolejnosc i akcje dla wszystkich ekranow. Bez wygladu.
// dane: odpowiedz serwera albo null; moje: identyfikatory ulubionych i zaczetych tytulow z Jellyfina.
const bibliotekaM=magazyn({dane:null,moje:{ulubione:[],trwa:[]}}),bibl=()=>bibliotekaM.stan.dane;
async function bibliotekaWczytaj(){bibliotekaM.ustaw({dane:await api('biblioteka')})}
const bibliotekaGotowa=async()=>{if(!bibl())await bibliotekaWczytaj()};
async function bibliotekaMoje(){try{bibliotekaM.ustaw({moje:(await api('jf-moje',{})).ok})}catch{}}
const bibliotekaSkanuj=async()=>(await api('biblioteka',{})).ok,duplikatUkryj=async(g,ukryj)=>(await api('duplikat',{kopie:g.kopie,ukryj})).ok;
// Usuwanie jest dwustopniowe: najpierw opis tego, co zniknie, potem potwierdzenie (tak albo zeton z opisu).
const kopiaOpis=async nr=>(await api('duplikat-usun',{nr})).ok,kopiaUsun=async nr=>(await api('duplikat-usun',{nr,tak:true})).ok;
const filmOpis=async({nr,folder,nazwa})=>(await api('biblioteka-film-usun',{nr,folder,nazwa})).ok;
async function filmUsun({nr,folder,nazwa},token){if(!(await api('biblioteka-film-usun',{nr,folder,nazwa,token})).ok.removed)throw Error('Nie potwierdzono usunięcia.');bibliotekaM.ustaw({dane:null})}
const bFilmy=()=>bibl()?.filmy||[],bSeriale=()=>bibl()?.seriale||[],bWszystko=()=>[...bFilmy(),...bSeriale()],bPoId=id=>id&&bWszystko().find(f=>f.id==id)||null;
const bOdc=f=>(f.sezon!=null?'Sezon '+f.sezon+' · ':'')+'odcinki: '+f.odcinki,bRozmiar=l=>l.reduce((s,f)=>s+f.rozmiar,0);
const film=nr=>bFilmy().find(f=>f.nr==nr),kopie=g=>g.kopie.map(film).filter(Boolean).sort((a,b)=>b.w-a.w||b.rozmiar-a.rozmiar);
const grupaFilmu=f=>bibl()&&!f.serial&&bibl().duplikaty.find(g=>kopie(g).some(k=>f.nr?k.nr==f.nr:k.folder==f.folder&&k.nazwa==f.nazwa));
// Kolejnosci dla wszystkich ekranow; ekran sam wybiera, ktore pokazuje i jak je nazywa.
const B_TYTUL=(a,b)=>a.tytul.localeCompare(b.tytul,'pl',{numeric:true}),bMalejaco=k=>(a,b)=>(b[k]??-1)-(a[k]??-1)||B_TYTUL(a,b);
const B_KOLEJ={tytul:B_TYTUL,rok:bMalejaco('rok'),stare:(a,b)=>(a.rok||9999)-(b.rok||9999)||B_TYTUL(a,b),dodane:(a,b)=>b.od.localeCompare(a.od)||B_TYTUL(a,b),rozmiar:(a,b)=>b.rozmiar-a.rozmiar,widzowie:bMalejaco('ocena'),krytycy:bMalejaco('krytycy')};
// Dzialy: '' filmy, 's' seriale, 'w' zaczete, 'u' ulubione, 'g'+nazwa gatunek, '*' wszystko.
const B_DZIALY={'':bFilmy,s:bSeriale,'*':bWszystko,w:()=>bZListy('trwa'),u:()=>bZListy('ulubione')},bZListy=k=>bWszystko().filter(f=>bibliotekaM.stan.moje[k].includes(f.id));
const bDzial=d=>B_DZIALY[d]?.()||bFilmy().filter(f=>(f.gatunki||[]).includes(d.slice(1)));
// Jedyne wyszukiwanie w bibliotece. tekst: tytul, plik i gatunek; tytul: sam tytul bez polskich znakow, od najlepiej pasujacych.
function bibliotekaLista({dzial='*',tekst='',tytul='',od=0,do:d=9999,folder='',kolej='tytul'}){const q=tekst.trim().toLowerCase(),t=uprosc(tytul),T=f=>uprosc(f.tytul),poczatek=f=>T(f).startsWith(t);
const l=bDzial(dzial).filter(f=>(!q||[f.tytul,f.oryginal,f.nazwa,f.plik,...f.gatunki].join(' ').toLowerCase().includes(q))&&(!t||(T(f)+'|'+uprosc(f.oryginal||'')).includes(t))&&((!od&&d==9999)||(f.rok&&f.rok>=od&&f.rok<=d))&&(!folder||f.folder==folder)).sort(B_KOLEJ[kolej]||B_TYTUL);
return t?l.sort((a,b)=>poczatek(b)-poczatek(a)):l}
// Gatunki z liczba filmow: najpierw stale, potem reszta od najliczniejszych.
const B_GATUNKI='Akcja|Komedia|Dramat|Thriller|Horror|Sci-Fi|Animacja|Familijny'.split('|');
function bibliotekaGatunki(){const ile=new Map();for(const f of bFilmy())for(const g of f.gatunki||[])ile.set(g,(ile.get(g)||0)+1);
return[...B_GATUNKI.filter(g=>ile.has(g)).map(g=>({g,ile:ile.get(g),staly:true})),...[...ile.keys()].filter(g=>!B_GATUNKI.includes(g)).sort((a,b)=>ile.get(b)-ile.get(a)||a.localeCompare(b,'pl')).map(g=>({g,ile:ile.get(g)}))]}
const bLata=()=>[...new Set(bWszystko().map(f=>f.rok).filter(Boolean))].sort((a,b)=>b-a),bFoldery=()=>bibl().foldery||[...new Set(bWszystko().map(f=>f.folder))];
// Opis pliku: [nazwa cechy, wartosc].
const KANALY={1:'mono',2:'stereo',6:'5.1',8:'7.1'};
const nazwaJezyka=(()=>{let n;try{n=new Intl.DisplayNames(['pl'],{type:'language'})}catch{}return k=>{if(!k)return'nieznany język';try{return n.of(k)}catch{return k}}})();
const CECHY=[['Jakość',f=>f.jakosc||'nieznana'],['Rozdzielczość',f=>f.w?f.w+' × '+f.h:'nieznana'],['Kolory',f=>f.obraz||'nieznane'],['Polska ścieżka dźwiękowa',f=>({'':'brak',tak:'tak (plik nie podaje, czy dubbing, czy lektor)'})[f.polski]??f.polski],['Polskie napisy',f=>f.napisy||'brak'],['Dźwięk',f=>[...new Set(f.dzwiek.map(d=>nazwaJezyka(d.jezyk)+(KANALY[d.kanaly]?' '+KANALY[d.kanaly]:'')))].join(', ')||'nieznany'],['Rozmiar',f=>ROZM(f.rozmiar)],['Czas trwania',f=>f.minuty?(f.serial?'odcinek: ':'')+Math.floor(f.minuty/60)+' godz. '+f.minuty%60+' min':'nieznany'],['Kodek obrazu',f=>f.kodek||'nieznany'],['Data pliku',f=>f.od]];
