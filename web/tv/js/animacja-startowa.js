// Animacja startowa, tylko na telewizorze: raz na uruchomienie przegladarki i po filmie. Osobny skrypt, zeby dzialal przed reszta strony.
(()=>{if(location.hostname!='127.0.0.1')return;const d=document.createElement('div');d.id='intro';d.popover='manual';document.body.append(d);let plik=null,nr=0,gra=false;
const pobierz=()=>plik||(plik=fetch('/assets/bakaj-intro-v2.mp4').then(r=>{if(!r.ok)throw 0;return r.blob()}).then(b=>URL.createObjectURL(b)).catch(()=>plik=null));
const czarny=()=>{nr++;d.classList.remove('znika');if(!d.matches(':popover-open'))d.showPopover()};
const schowaj=()=>{const t=++nr;gra=false;d.classList.add('znika');setTimeout(()=>{if(t!=nr)return;if(d.matches(':popover-open'))d.hidePopover();d.replaceChildren()},550)};
const gotowe=()=>{const w=i=>{const e=document.getElementById(i);return e&&!e.hidden};return document.readyState=='complete'&&(w('panel')||w('logowanie'))};
const graj=async start=>{czarny();gra=true;const t=nr,moje=()=>t==nr;setTimeout(()=>moje()&&schowaj(),20000);const u=await pobierz();if(!moje())return;if(!u)return schowaj();
// Ladowanie aplikacji zabiera klatki, dlatego przy starcie czeka na czarnym tle (najwyzej ok. 4 s).
if(start){const p=ms=>new Promise(r=>setTimeout(r,ms));for(let i=0;i<20&&!gotowe();i++)await p(150);await p(900);if(!moje())return}
const v=document.createElement('video');v.playsInline=true;v.src=u;v.onerror=()=>moje()&&schowaj();
v.onended=()=>{const q=v.getVideoPlaybackQuality();window.bakajIntro.wynik={klatki:q.totalVideoFrames,zgubione:q.droppedVideoFrames};const k=()=>{if(moje())gotowe()?schowaj():setTimeout(k,150)};k()};
d.replaceChildren(v);// Gdy przegladarka nie pozwoli na dzwiek (zgode daje --autoplay-policy w kiosk/jam-kiosk), animacja gra bez niego.
v.play().catch(()=>{if(!moje())return;v.muted=true;v.play().catch(()=>moje()&&schowaj())})};
addEventListener('keydown',e=>{if(!gra)return;e.preventDefault();e.stopImmediatePropagation();if(!e.repeat&&['Enter','Escape','BrowserBack','GoBack'].includes(e.key))schowaj()},true);
window.bakajIntro={graj,czarny,schowaj,wynik:null};
let bylo=false;try{bylo=sessionStorage.getItem('intro');sessionStorage.setItem('intro','1')}catch{}if(!bylo)graj(true)})();
