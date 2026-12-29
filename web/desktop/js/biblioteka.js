// ---------- biblioteka ----------
let bWidok='filmy';
function obraz(f){const brak=()=>el('span',{className:'obraz'},ikona('film'));if(!f.id)return brak();const i=el('img',{className:'obraz',loading:'lazy',alt:'',src:'/api/plakat/'+f.id});i.onerror=()=>i.replaceWith(brak());return i}
function cechy(l){const wiersz=(n,w)=>{const t=el('th',{textContent:n,scope:'row'});return el('tr',{className:l.length<2||/^(Folder|Plik)$/.test(n)?'':new Set(w).size>1?'inne':'same'},t,...w.map(x=>el('td',{textContent:x})))};
const naj=Math.max(...l.map(f=>f.w)),jeden=l.length>1&&l.filter(f=>f.w==naj).length==1;
return el('div',{className:'tab'},el('table',{className:'cechy'},l.length<2?'':el('thead',{},el('tr',{},el('th',{}),...l.map((f,i)=>el('th',{scope:'col'},'Kopia '+(i+1),jeden&&f.w==naj?el('span',{className:'lepszy',textContent:'lepszy obraz'}):'')))),el('tbody',{},...CECHY.map(([n,f])=>wiersz(n,l.map(f))),wiersz('Folder',l.map(f=>f.folder+(f.nazwa==f.plik?'':'/'+f.nazwa))),wiersz('Plik',l.map(f=>f.plik)))))}
