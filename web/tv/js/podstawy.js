// ---------- telewizor ----------
// Osobny, prosty ekran sterowany pilotem: strzalki, OK i Wstecz. Na Raspberry Pi (127.0.0.1) wlacza sie zawsze sam, gdzie indziej przyciskiem u gory.
let tvOst='',tvStr='pulpit',tvSeria=0,tvTytul='',tvLicz=0;const tvUzyte={};
function tvNazwa(n){let s=n.replace(/^\s*\[[^\]]*\]\s*(?=\S)/,'');if(!/\s/.test(s))s=s.replace(/[._]+/g,' ');const r=s.match(/[(\[ ]((?:19|20)\d\d)(?=[)\] ]|$)/),z=s.match(/[ .(\[](?:s(\d{1,2})(?:e\d+)?|sezon (\d+))(?=\W|$)/i),j=s.search(/[ .(\[](?:2160p|1080p|720p|480p|bdrip|brrip|web|dvdrip|bluray|hdtv|pl|multi)(?=\W|$)|\[/i);
const m=r&&r.index>0?r:z&&z.index>0?z:null,k=m?m.index:j>0?j:s.length,t=s.slice(0,k).replace(/[\s\-(\[]+$/,'')||n,rest=m?s.slice(k+m[0].length).replace(/^[)\]\s]+/,''):s.slice(k);
return{t,rok:r?+r[1]:0,sezon:z?+(z[1]||z[2]):null,reszta:rest.trim()}}
function tvObraz(src){const brak=()=>el('span',{className:'obraz'},ikona('film'));if(!src)return brak();const i=el('img',{className:'obraz',loading:'lazy',alt:'',src});i.onerror=()=>i.replaceWith(brak());return i}
const tvTmdb=p=>/^[A-Za-z0-9]+\.jpg$/.test(p||'')?'/api/plakat/tmdb-'+p:'';
function tvWstaw(id,...d){const e=$(id),a=document.activeElement,k=a&&e.contains(a)?a.dataset.tv:'',x=e.scrollLeft,y=e.scrollTop;e.replaceChildren(...d);e.scrollLeft=x;e.scrollTop=y;if(k){const b=e.querySelector('[data-tv="'+CSS.escape(k)+'"]');b?b.focus({preventScroll:true}):tvWroc()}}
