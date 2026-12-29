// ---------- jakosc interfejsu: Full HD albo 4K (panel/ekran.py). Tylko na telewizorze; strone do nowego rozmiaru dopasowuje trybSkala ----------
function tvEkranStan(s){$('setupEkran').hidden=!s.dostepne;document.querySelectorAll('[data-ekran]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.ekran==s.jakosc))}
async function tvEkran(){if(KIOSK)try{tvEkranStan((await api('tv-ekran',{})).ok)}catch{}}
let tvEkranB=false,tvEkranT;
document.querySelectorAll('[data-ekran]').forEach(b=>b.onclick=async()=>{if(tvEkranB)return;tvEkranB=true;$('setupEkranS').textContent='';try{tvEkranStan((await api('tv-ekran',{jakosc:b.dataset.ekran})).ok)}catch(e){$('setupEkranS').textContent=e.message}tvEkranB=false});
// telewizor po ponownym wlaczeniu potrafi sam wrocic do 4K
if(KIOSK)addEventListener('resize',()=>{clearTimeout(tvEkranT);tvEkranT=setTimeout(tvEkran,3000)});
