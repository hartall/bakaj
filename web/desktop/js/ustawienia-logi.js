// ---------- ustawienia: logi ----------
const LOGI={
roje:['Seedy i peery','Statystyki dostępności torrentów','Znikną pomiary i czasy ostatniej aktywności. Panel zacznie je zbierać od nowa.'],
pobrania:['Historia pobrań','Ostatnio pobrane i informacje o kopiach','Zniknie historia pobrań i informacje o sprawdzonych kopiach. Ostrzeżenia o duplikatach mogą być mniej dokładne. Pozycje z qBittorrenta mogą wrócić. Pliki pozostaną na dysku.'],
wynikiEx:['Ex-Torrenty · wyniki','Ostatnie dopasowania w kinie i na liście życzeń','Znikną dopasowania do czasu kolejnego skanu. Historia wykrytych wydań zostanie.'],
plakaty:['Miniatury plakatów','Kopie z TMDB i Jellyfin','Panel ponownie pobierze lub wygeneruje potrzebne miniatury. Starsze plakaty mogą być już niedostępne.'],
repertuar:['Repertuar kin','Pobrane listy premier','Otwórz Kino ponownie, aby pobrać repertuar. Obserwowane tytuły zostaną.'],
oferty:['Dostępność w kinie','Zapisane wyniki sprawdzania platform','Panel pobierze dostępność na nowo.'],
apiCache:['Dane filmowe z API','Pamięć podręczna dodatkowych źródeł','Ponowne pobranie danych zużyje część limitu API. Klucze zostaną.'],
indeks:['Indeks biblioteki','Lista filmów i wykrytych duplikatów','Panel odbuduje indeks po otwarciu biblioteki. Filmy i ustawienia pozostaną.'],
plugi:['Smart plugi','Dziennik zdarzeń wtyczek','Zniknie dziennik zdarzeń. Liczniki energii pozostaną.'],
speed:['Testy internetu','Ostatnie wyniki pomiarów prędkości','Znikną wyniki testów prędkości.'],
logowania:['Logowania do panelu','Historia prób logowania','Zniknie dziennik udanych i nieudanych logowań do panelu. Sesje pozostaną.'],
wydania:['Ex-Torrenty · historia skanów','Baza SQLite','Usuniesz zapamiętane wydania, oznaczenia nowości i oczekujące wiadomości o nowych wydaniach. Następny skan utworzy historię od nowa bez powiadomień. Obserwowane tytuły, bieżące wyniki, ustawienia i pobrania pozostaną.'],pomiary:['Wykresy','Procesor, pamięć, temperatura i najaktywniejsze programy co minutę','Znikną wszystkie wykresy.'],alerty:['Alerty','Historia zgłoszonych alertów','Znikną zakończone alerty. Te, które trwają, zostaną.'],torrenty:['Torrenty','Kopiowanie gotowych pobrań do biblioteki','Zniknie dziennik kopiowania. Lista ostatnio pobranych na pulpicie zostanie.'],nazwy:['Biblioteka filmów','Skany, zmiany nazw i duplikaty','Zniknie historia skanów. Nazwy filmów zostaną bez zmian.'],siec:['Sieć','Historia pingów i zapisane skany sieci','Zniknie historia pingów i wszystkie zapisane skany, więc następny skan potraktuje sieć jak nową. Lista urządzeń i ustawienia zostaną.'],smb:['Logowania SMB','Kto i skąd łączył się z udziałami','Zniknie historia logowań. Konta i hasła zostaną bez zmian.']};
const rozmiarPl=b=>b>=1e6?(b/1e6).toLocaleString('pl',{maximumFractionDigits:1})+' MB':b>=1e3?Math.round(b/1e3)+' kB':b+' B';
let lCo='';
function pytajLogi(co){lCo=co;$('lTytul').textContent=co=='wszystkie'?'Wyczyścić podstawowe logi?':'Wyczyścić log „'+LOGI[co][0]+'”?';$('lOpis').textContent=(co=='wszystkie'?'Znikną wykresy, zakończone alerty, dzienniki kopiowania i biblioteki, pomiary sieci, skany sieci i dostępne logi SMB. Historia Ex-Torrenty i lista ostatnio pobranych filmów zostaną.':LOGI[co][2])+' Tego nie da się cofnąć.';$('lOkno').showModal()}
async function logi(){const s=await api('logi');$('lTabela').replaceChildren(tabela(['Log','Co zawiera','Od kiedy','Rozmiar',''],[...s.logi.map(l=>{const b=el('button',{type:'button',textContent:'Wyczyść',disabled:!l.mozna});b.setAttribute('aria-label','Wyczyść log '+LOGI[l.id][0]);b.onclick=()=>pytajLogi(l.id);return[el('span',{className:'nazwa',textContent:LOGI[l.id][0]}),l.id==='wydania'?'Tytuły: '+l.tytuly+' · wydania: '+l.wydania:LOGI[l.id][1],l.od||'',rozmiarPl(l.rozmiar),b]})]));$('lRazem').textContent='Razem '+rozmiarPl(s.logi.reduce((a,l)=>a+l.rozmiar,0));$('lInst').hidden=!s.instalator;adBlok('lPolecenie','smb',s.instalator,async()=>{await logi()})}
$('lWszystkie').onclick=()=>pytajLogi('wszystkie');$('lNie').onclick=()=>$('lOkno').close();
$('lTak').onclick=e=>akcja(e.target,async()=>{try{powiedz((await api('logi',{co:lCo})).ok)}finally{$('lOkno').close();await logi();wczytaj(true)}});

