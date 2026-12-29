// ---------- siec: wspolne ----------
const atr=(e,a)=>{for(const k in a)e.setAttribute(k,a[k]);return e},odz=(t,k)=>el('span',{className:'odz '+(k||''),textContent:t}),guzik=(t,f,k)=>{const b=el('button',{type:'button',textContent:t,className:k||''});b.onclick=f;return b};
const zle=e=>powiedz(e.message,true),spij=ms=>new Promise(r=>setTimeout(r,ms));
function naPewno(b,pytanie,f){const t=b.textContent;b.onclick=()=>{if(!b.pewny){b.pewny=true;b.textContent=pytanie;setTimeout(()=>{b.pewny=false;if(!b.disabled)b.textContent=t},5000);return}b.pewny=false;akcja(b,f)};return b}
function pobierzCsv(nazwa,wiersze){const k=x=>{x=String(x??'');if(/^[=+\-@\t]/.test(x))x="'"+x;return'"'+x.replace(/"/g,'""')+'"'},u=URL.createObjectURL(new Blob(['\ufeff'+wiersze.map(w=>w.map(k).join(';')).join('\r\n')],{type:'text/csv'})),a=el('a',{href:u,download:nazwa});document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),5000)}
function wOknie(okno,f){const o=$(okno),b=o.querySelector('.blad'),p=[...o.querySelectorAll('button')].filter(x=>!x.disabled);b.textContent='';p.forEach(x=>x.disabled=true);return f().catch(e=>{b.textContent=e.message}).finally(()=>p.forEach(x=>x.disabled=false))}
document.querySelectorAll('dialog .zamknij').forEach(b=>b.onclick=()=>b.closest('dialog').close());
const pasuje=(q,...p)=>!q||p.join(' ').toLowerCase().includes(q.trim().toLowerCase());
