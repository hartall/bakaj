function releaseHeader(f,prefs,tv){
 const box=$(tv?'tvEx'+f.id:'watchEx'+f.id),line=box?.firstElementChild;if(!line)return;
 box.prefs=prefs;
 const [n,t]=prefs?.fresh?.[f.id]||[0,0],time=box.scanTime;
 const status=line.classList.contains('releaseStatus')?line.dataset.status:line.textContent.replace(/^Ex-Torrenty · /,'').split(' · ')[0];
 const key=JSON.stringify([status,n,t,time]);if(line.dataset.render===key)return;
 line.dataset.render=key;line.dataset.status=status;line.className='releaseStatus';
 line.replaceChildren(el('strong',{textContent:tv?'Ex-Torrenty':['Zgodny tytuł i rok','Zgodny tytuł serialu','Możliwe dopasowanie'].includes(status)?'Znaleziono na Ex-Torrenty.org':'Ex-Torrenty.org'}));
 if(n)line.append(el('mark',{textContent:n===1?'1 nowy torrent':n+' nowych torrentów'}));
 const ok=status.startsWith('Zgodny');
 line.append(el('span',{className:ok?'matchOk':'',textContent:(ok?'✓ ':'')+status}));
 if(n){
 const b=el('button',{type:'button',textContent:'Oznacz jako przeczytane'});
 b.dataset.tv='lz'+f.id+'-read';b.dataset.a='read';
 b.onclick=async()=>{if(b.busy)return;b.busy=true;try{
 const p=(await api('notify-settings',{read:f.id,until:t})).ok;
 if(!tv)ntFilm(f,p);releaseHeader(f,p,tv);
 if(tv)(box.querySelector('button')||$('tvScan')).focus({preventScroll:true})
 }catch(e){powiedz(e.message,true)}finally{b.busy=false}};
 line.append(b)
 }
 if(time)line.append(el('time',{textContent:'Skan '+tekstDaty(time*1000).slice(11,16)}))
}
