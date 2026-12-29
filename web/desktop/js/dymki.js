// ---------- dymki ----------
const OPISY={
nazwy:'Zmienia nazwę pobranego filmu na polski tytuł z rokiem.\nPrzykład: „Goat 2026” → „Wielka mała koza (2026)”.\n\nPo co: Plex i Jellyfin łatwiej rozpoznają film, a na liście widać polskie tytuły. Działa od razu przy kopiowaniu i raz dziennie dla nowych folderów.\n\nWyłącz dla folderów, w których nie ma filmów, np. dla seriali. Jeśli tytuł jest niepewny, nazwa zostaje bez zmian.',
hotfolder:'Hotfolder to folder na serwerze, którego pilnuje qBittorrent. Wrzucony tam plik .torrent sam zaczyna się pobierać i dostaje ten tag.\n\nPo co: tylko tagi z hotfolderem można wybrać przy wysyłaniu torrentu z pulpitu. Folder widać też w udziale SMB „torrenty”.\n\nWyłącz, jeśli tag nadajesz tylko ręcznie w qBittorrencie. Film i tak zostanie skopiowany do folderu tagu.',
cel:'Folder na dysku z filmami, do którego trafi kopia gotowego pobrania, np. Plex/Filmy. Nowy folder powstanie przy zapisywaniu.\n\nOryginał zostaje w folderze „pobrane”, żeby qBittorrent mógł go dalej udostępniać.',
tag:'Tag to etykieta torrentu. Decyduje, do którego folderu trafi gotowy film.',
usunTag:'Usuwa tylko tag i jego hotfolder. Pobrane filmy i foldery zostają na dysku.',
tTag:'Wybierz, co to jest. Tag decyduje, do którego hotfolderu trafi plik .torrent i do jakiego folderu zostanie skopiowany gotowy film.\n\nNa liście są tylko tagi z włączonym hotfolderem. Ustawisz je na stronie „Foldery i tagi”.',
seedy:'Osoby, które mają cały plik i go wysyłają. Im więcej, tym szybciej się pobierze.\n\nPierwsza liczba: połączeni teraz. W nawiasie: wszyscy znani.',
peery:'Osoby, które też jeszcze pobierają ten plik i wymieniają się częściami.\n\nPierwsza liczba: połączeni teraz. W nawiasie: wszyscy znani.',
predkosc:'↓ pobieranie na serwer\n↑ wysyłanie do innych',
dostep:'Tylko odczyt: może oglądać i kopiować pliki do siebie, ale niczego nie zmieni.\n\nOdczyt i zapis: może też dodawać, zmieniać i usuwać pliki.',
tryb:'DHCP: adres przydziela router i może się on kiedyś zmienić.\n\nRęczne IP: adres jest stały. Przydatne dla serwera, bo skróty i aplikacje zawsze go znajdą. Wybierz adres, którego router nie rozdaje innym urządzeniom.',
maska:'Adres serwera i rozmiar sieci. W domowej sieci prawie zawsze /24, np. 192.168.0.35/24.',
brama:'Adres routera, przez który serwer wychodzi do internetu.',
dns:'Serwery, które zamieniają nazwy stron na adresy IP. Możesz wpisać adres routera. Kilka adresów oddziel przecinkami.',
obciazenie:'Średnia liczba zadań czekających na procesor w ostatniej minucie. Do 4 jest w porządku, bo procesor ma 4 rdzenie.'},
STALE={'#nZostaw':'Film zniknie z tej listy i kolejne skany też go nie ruszą. Przydatne np. dla kolekcji kilku filmów.','#tTag':'tTag','#dodaj':'tag',
'#speedStart':'Mierzy prędkość internetu przez wybraną kartę. W tym czasie inne pobierania mogą zwolnić i zaniżyć wynik.','#speedKarta':'LAN to kabel, Wi-Fi to sieć bezprzewodowa. Porównaj oba, żeby zobaczyć, które jest szybsze.',
'#teraz':'Sprawdza teraz foldery, które nie mają nazwy „Tytuł (rok)”, i zmienia ją na polską. Nazwy wybrane ręcznie i foldery z kilkoma filmami zostają bez zmian.','#puste':'Szuka folderów, w których nie ma żadnego pliku wideo, np. po nieudanym pobraniu. Tylko pokazuje listę, niczego nie usuwa.',
'label:has(#swieze)':'Zwykle foldery młodsze niż godzina są pomijane, bo mogą się jeszcze kopiować. Zaznacz, gdy wiesz, że kopiowanie jest skończone.',
'#smbSzukaj':'Szuka w sieci urządzeń, które udostępniają foldery, i pokazuje te widoczne bez logowania.'};
const dym=(e,k)=>{e.dataset.dymek=OPISY[k]||k;return e};
{let cel=null;const d=$('dymek'),chowaj=()=>{if(cel){cel.removeAttribute('aria-describedby');cel=null}if(d.matches(':popover-open'))d.hidePopover()},pokaz=e=>{const c=e.target.closest&&e.target.closest('[data-dymek]');if(c==cel)return;chowaj();if(!c)return;cel=c;c.setAttribute('aria-describedby','dymek');d.textContent=c.dataset.dymek;d.showPopover();
const r=c.getBoundingClientRect(),w=d.offsetWidth,h=d.offsetHeight;d.style.left=Math.max(8,Math.min(innerWidth-w-8,r.left+r.width/2-w/2))+'px';d.style.top=(r.bottom+8+h<innerHeight?r.bottom+8:Math.max(8,r.top-h-8))+'px'};
addEventListener('mouseover',pokaz);addEventListener('focusin',e=>{if(e.target.matches(':focus-visible'))pokaz(e)});addEventListener('focusout',chowaj);addEventListener('scroll',chowaj,true);addEventListener('hashchange',chowaj);addEventListener('keydown',e=>{if(e.key=='Escape')chowaj()});document.documentElement.addEventListener('mouseleave',chowaj)}
for(const s in STALE)document.querySelectorAll(s).forEach(e=>dym(e,STALE[s]));
function brudne(b){$('zapisz').disabled=$('cofnij').disabled=!b}

