// ---------- dolny pasek na telefonie ----------
const mNav=document.querySelector('nav'),mDol=[...$('dolny').children];
function mArkusz(g){mNav.classList.toggle('otwarte',!!g);$('mTlo').classList.toggle('widac',!!g);mNav.querySelectorAll('.mGr').forEach(d=>d.classList.toggle('wybrana',d.dataset.gr==g));mDol.forEach(b=>{if(b.tagName=='BUTTON')b.setAttribute('aria-expanded',b.dataset.gr==g)})}
function mStan(s){mArkusz('');const a=mNav.querySelector('.mGr a[href="#'+s+'"]'),g=a?a.closest('.mGr').dataset.gr:s;mDol.forEach(b=>{b.classList.toggle('tu',b.dataset.gr==g);if(b.tagName=='A')b.dataset.gr==g?b.setAttribute('aria-current','page'):b.removeAttribute('aria-current')})}
mDol.forEach(b=>{if(b.tagName=='BUTTON')b.onclick=()=>mArkusz(b.getAttribute('aria-expanded')=='true'?'':b.dataset.gr)});
$('mTlo').onclick=()=>mArkusz('');mNav.addEventListener('click',e=>{if(e.target.closest('a'))mArkusz('')});
addEventListener('keydown',e=>{if(e.key=='Escape'){mArkusz('');document.querySelectorAll('.fk details[open]').forEach(d=>d.open=false)}});
document.addEventListener('click',e=>document.querySelectorAll('.fk details[open]').forEach(d=>{if(!d.contains(e.target))d.open=false}));
function mLiczniki(){for(const g of['filmy','serwer']){const n=[...mNav.querySelectorAll('.mGr[data-gr='+g+'] .znacznik:not([hidden])')].reduce((a,x)=>a+(parseInt(x.textContent.replace(/\D/g,''))||0),0),b=mDol.find(x=>x.dataset.gr==g);b.querySelector('em')?.remove();if(n)b.append(el('em',{className:g=='serwer'?'zly':'',textContent:n>99?'99+':n,title:g=='serwer'?'Aktywne alerty':'Do sprawdzenia'}))}}
new MutationObserver(mLiczniki).observe(mNav,{subtree:true,childList:true,attributes:true,attributeFilter:['hidden']});mLiczniki();
$('tWersja').onclick=()=>$('panelVersion').click();$('tWyloguj').onclick=()=>$('wyloguj').click();
