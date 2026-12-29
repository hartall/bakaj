// ---------- tagi, nazwy ----------
function wiersz(t,nowy){const w=el('div',{className:'ftKarta'});
const n=nowy?el('input',{type:'text',placeholder:'Nazwa tagu, np. Plex-Bajki',maxLength:40}):el('span',{className:'nazwa',textContent:t.tag});if(nowy)n.setAttribute('aria-label','Nazwa tagu');
const c=el('input',{type:'text',value:t.cel,placeholder:'Folder na dysku, np. Plex/Bajki'});c.setAttribute('list','foldery');c.setAttribute('aria-label','Folder docelowy');dym(c,'cel');
const p=el('input',{type:'checkbox',checked:t.nazwy}),h=el('input',{type:'checkbox',checked:t.hotfolder});
const u=el('button',{type:'button',textContent:'Usuń'});if(!nowy)u.setAttribute('aria-label','Usuń tag '+t.tag);
u.onclick=()=>{w.remove();brudne(true);if(!nowy)powiedz('Tag „'+t.tag+'” zniknie po zapisaniu. Pobrane filmy i foldery zostaną na dysku.')};
w.oninput=()=>{brudne(true);ftOpisz(w)};w.czytaj=()=>({tag:nowy?n.value:t.tag,cel:c.value,nazwy:p.checked,hotfolder:h.checked});
const st=(t,...x)=>el('div',{},el('small',{textContent:t}),...x),pusto=()=>el('span',{});w.append(el('div',{className:'ftGora'},dym(n,'tag'),dym(el('label',{className:'pole'},p,el('span',{textContent:'Polskie nazwy'})),'nazwy'),dym(el('label',{className:'pole'},h,el('span',{textContent:'Hotfolder'})),'hotfolder'),dym(u,'usunTag')),
el('div',{className:'ftDroga'},st('Tu wrzucasz plik .torrent',pusto()),st('Tu trafia gotowy film',c),st('Biblioteka w Jellyfin',pusto()),st('Kto to widzi',pusto())),el('p',{className:'uwaga ftOstrz',hidden:true}));ftOpisz(w);return w}
function rysujTagi(){$('tagi').replaceChildren(...dane.tagi.filter(t=>!ftStandard(t)).map(t=>wiersz(t)));brudne(false);
torrentTagi($('tTag'));if($('telTag'))torrentTagi($('telTag'))}
