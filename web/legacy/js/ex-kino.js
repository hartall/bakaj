let exData={},exTimer,exSeq=0,exOn=false;
function exBadge(f){
 if(!exOn||f.data>kiDane.dzis)return [];
 const [v,t]=exData[f.id]||[-1,0];
 return [el('span',{className:'kiDost '+(v===2?'bez':v===1?'sklep':''),
 textContent:'Ex · '+(['Brak dopasowania','Możliwe','Zgodny tytuł i rok'][v]||'Nie sprawdzono')+(t&&Date.now()-t*1000>43200000?' · archiwalne':''),
 title:t?'Sprawdzono '+tekstDaty(t*1000):''})]
}
async function exLoad(start){
 clearTimeout(exTimer);
 const seq=++exSeq,b=$('exScan'),info=$('exInfo');
 b.disabled=true;
 try{
  const ids=start&&kiDane?kiDane.groups.flatMap(g=>g.filmy.filter(f=>f.stan!=='ignoruj'&&matchGenre(f,genreSel.value)&&kiPasuje(f)&&f.data<=kiDane.dzis).map(f=>f.id)):[];
  const x=(await api('kino-ex',{start,scope:'cinema',ids})).ok;
  if(seq!==exSeq)return;
  const changed=exOn!==x.enabled||JSON.stringify(exData)!==JSON.stringify(x.results);
  exData=x.results;exOn=x.enabled;
  info.textContent=[x.message,x.last?'Ostatni pełny skan '+tekstDaty(x.last*1000):'',!x.busy&&x.wait?'Kolejny skan za min. '+x.wait+' s':''].filter(Boolean).join(' · ');
  b.disabled=!x.enabled||x.busy||!!x.wait;
  if(changed&&kiDane&&kiW==='miesiace')kiRysuj();
  exTimer=setTimeout(()=>{if(!$('kiMiesiace').closest('[hidden]'))exLoad(false)},x.busy||x.wait?5000:60000)
 }catch(e){if(seq===exSeq){info.textContent=e.message;b.disabled=false}}
}
$('exScan').onclick=()=>exLoad(true);


