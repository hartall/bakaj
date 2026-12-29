// ---------- Lista zyczen: spadajace znaki w tle paska skanowania ----------
// Rysuje tylko, gdy pasek widac, ok. 11 razy na sekunde. Bez znakow japonskich: na Raspberry Pi moze nie byc ich kroju.
{const pas=$('tvStrip'),pl=el('canvas',{className:'lzMatrix'}),Z='01BAKAJ<>+*=#',K=18;let kr=[],zeg=0;pl.setAttribute('aria-hidden','true');pas.prepend(pl);
const rysuj=()=>{if(document.hidden||document.querySelector('dialog[open]'))return;const w=pas.clientWidth,h=pas.clientHeight,c=pl.getContext('2d'),v=pas.dataset.running=='1'?1.5:.6;
if(pl.width!=w||pl.height!=h){pl.width=w;pl.height=h;kr=Array.from({length:Math.ceil(w/K)},()=>Math.random()*h/K)}
c.fillStyle='rgba(13,17,26,.2)';c.fillRect(0,0,w,h);c.font='16px monospace';kr.forEach((y,i)=>{c.fillStyle=i%5?'#00e5ff':'#ff2ea6';c.fillText(Z[Math.random()*Z.length|0],i*K,y*K);kr[i]=y*K>h&&Math.random()>.9?0:y+v})};
if(!matchMedia('(prefers-reduced-motion:reduce)').matches)new IntersectionObserver(l=>{clearInterval(zeg);if(l.at(-1).isIntersecting)zeg=setInterval(rysuj,90)}).observe(pas)}
