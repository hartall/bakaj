$('versionId').textContent=$('tvWersja').textContent='v'+panelReleases[0][0];
$('panelVersion').onclick=()=>{
 const root=$('versionRows');root.replaceChildren();let old=false;
 panelReleases.forEach(([num,label,items],i)=>{
  if(!num&&!old){old=true;root.append(el('h3',{textContent:'Przed wersją 1.0.0'}),el('small',{textContent:'Aktualizacje bez numerów, od najnowszej.'}))}
  const title=num?'v'+num+' · '+label:label;
  const list=el('ul',{},...items.map(textContent=>el('li',{textContent})));
  root.append(i===0?el('div',{},el('h3',{className:'current',textContent:title+' · Aktualna'}),list):el('details',{},el('summary',{textContent:title}),list))
 });
 $('versionLog').showModal();$('versionLog').scrollTop=0
};
$('wyloguj').onclick=()=>api('wyloguj',{}).then(()=>location.reload(),e=>powiedz(e.message,true));
$('logowanie').onsubmit=async e=>{e.preventDefault();const f=e.target;try{await api('login',{login:f.login.value,haslo:f.haslo.value,pamietaj:f.pamietaj.checked});f.haslo.value='';$('komunikat').hidden=true;await wczytaj()}catch(x){powiedz(x.message,true)}};
wczytaj().then(sledz).catch(e=>{if($('logowanie').hidden)powiedz(e.message,true)});

