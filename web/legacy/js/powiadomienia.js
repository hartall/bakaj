const ntFields={ntMode:'mode',ntHours:'hours',ntStream:'stream',ntFinish:'finish',ntAlerts:'alerts'};
function ntInterval(h){return h===0?'Tylko ręcznie':h===1?'Co godzinę':h===168?'Co tydzień':h===48?'Co 2 dni':h===24?'Codziennie':'Co '+h+(h<5?' godziny':' godzin')}
for(const id of ['ntHours','ntStream'])for(const h of [0,1,2,3,6,12,24,48,168])$(id).append(new Option(ntInterval(h),h));
async function ntSave(b,key,value){
 b.disabled=true;
 try{const p=(await api('notify-settings',{key,value})).ok;
 if(key.startsWith('notify:')&&value&&(!p.mail||p.mode==='off'))powiedz('Aby otrzymywać wiadomości, włącz wysyłkę i tryb powiadomień w Ustawienia → E-mail.');
 else powiedz('Zapisano ustawienie.');
 }catch(e){if(b.type==='checkbox')b.checked=!value;else ntLoad().catch(()=>{});powiedz(e.message,true)}
 finally{b.disabled=false}
}
async function ntLoad(){
 const p=(await api('notify-settings',{})).ok;
 for(const [id,k] of Object.entries(ntFields)){
 const b=$(id);b.disabled=false;
 if(b.type==='checkbox')b.checked=p[k];else b.value=p[k];
 b.onchange=()=>ntSave(b,k,b.type==='checkbox'?b.checked:k==='mode'?b.value:+b.value)
 }}
function ntCheck(key,label,checked){
 const b=el('input',{type:'checkbox',checked:!!checked});b.onchange=()=>ntSave(b,key,b.checked);
 return el('label',{style:'display:flex;align-items:center;font-size:12px;gap:6px;margin:6px 0'},b,label)
}
function ntFilm(f,p){
 const box=$('notice'+f.id);if(!box)return;
 const [n,t]=p.fresh[f.id]||[0,0],key='notify:'+f.id,mark=[n,t,p[key]].join('/');
 if(box.dataset.mark===mark||box.querySelector('input:disabled'))return;
 box.dataset.mark=mark;box.replaceChildren(ntCheck(key,'Powiadom mnie o nowych torrentach',p[key]));
 if(n&&!box.closest('.filmRef')){const clear=el('button',{type:'button',textContent:'Oznacz jako przeczytane',style:'font-size:11px;padding:3px 7px'});
 clear.onclick=()=>akcja(clear,async()=>ntFilm(f,(await api('notify-settings',{read:f.id,until:t})).ok));
 box.append(el('span',{className:'znacznik',style:'color:#72ffb5;margin-right:8px',textContent:n===1?'Dostępny nowy torrent':'Dostępne nowe torrenty ('+n+')'}),clear)}
}
