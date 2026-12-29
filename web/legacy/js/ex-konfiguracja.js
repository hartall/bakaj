function exParseCurl(raw){
 const s=raw.replace(/(?:\\|\^|\x60)\r?\n/g,' ').replace(/\^"/g,'"').trim();
 if(!/^curl(?:\.exe)?\s/i.test(s)||!/(?:^|[\s'"])https:\/\/ex-torrenty\.org(?:[/?#\s'"]|$)/i.test(s))return null;
 const out={};
 for(const m of s.matchAll(/(?:^|\s)(-H|--header|-b|--cookie|-A|--user-agent)(?:\s+|=)(?:'([^']*)'|"([^"]*)"|(\S+))/g)){
  let val=(m[2]??m[3]??m[4]).trim();
  if(['-H','--header'].includes(m[1])){
   if(/^user-agent\s*:/i.test(val)){out.agent=val.slice(val.indexOf(':')+1).trim();continue}
   if(!/^cookie\s*:/i.test(val))continue;
   val=val.slice(val.indexOf(':')+1)
  }else if(['-A','--user-agent'].includes(m[1])){out.agent=val;continue}
  for(const part of val.split(';')){
   const pair=part.trim().match(/^(uid|pass|hashv)=([^;\s]+)$/);
   if(pair)out[pair[1]]=pair[2]
  }
 }
 return ['uid','pass','hashv','agent'].every(k=>out[k]&&out[k].length<=4096&&!/^(TWOJE_|USER_AGENT_Z_PRZEGLADARKI)|[\r\n]/i.test(out[k]))?out:null
}
function exConfigure(){
 const form=$('exConfig'),save=$('exSave'),note=$('exMessage');
 const inputs=['uid','pass','hashv','agent'].map((key,i)=>{
  const input=el('input',{type:'password',required:true,autocomplete:'new-password',maxLength:4096,style:'width:100%;box-sizing:border-box',spellcheck:false});
  if(i===3){input.type='text';input.defaultValue=navigator.userAgent}
  $('exFields').append(el('label',{className:'pole'},el('span',{textContent:['UID (uid)','pass (cookie)','hashv','User-Agent'][i]}),input));
  return [key,input]
 });
 const paste=$('exCurl'),result=$('exCurlResult');
 $('exImport').onclick=()=>{
  const vals=exParseCurl(paste.value);paste.value='';
  if(!vals){result.textContent='Brak kompletu danych. Skopiuj żądanie z ex-torrenty.org z nagłówkiem User-Agent i cookies uid, pass, hashv. Przykład z dokumentacji nie zawiera danych konta.';return}
  for(const [key,input] of inputs)input.value=vals[key];
  result.textContent='';$('exCurlBox').open=false;
  note.textContent='Uzupełniono cztery pola. Sprawdź dane i zatwierdź zapis.'
 };
 $('exCurlBox').ontoggle=()=>{if(!$('exCurlBox').open){paste.value='';result.textContent=''}};
 form.addEventListener('submit',()=>{paste.value='';result.textContent=''});
 $('exHelp').onclick=()=>$('exGuide').showModal();
 $('exClose').onclick=()=>$('exGuide').close();
 function show(x){
  $('exSaved').textContent=x.saved?'Sesja zapisana':'Nieskonfigurowana';
  form.hidden=save.hidden=!x.local;
  $('exHint').textContent=x.local?'Zaimportuj dane z cURL albo uzupełnij pola ręcznie.':'Otwórz panel przez HTTPS na porcie 8090.';
  save.textContent=x.saved?'Sprawdź i zaktualizuj':'Sprawdź i włącz'
 }
 form.onsubmit=async e=>{
  e.preventDefault();if(save.disabled||form.hidden)return;
  save.disabled=true;note.textContent='Sprawdzam sesję…';
  try{
   const payload=Object.fromEntries(inputs.map(([k,i])=>[k,i.value.trim()]));
   const x=(await api('kino-ex-session',{action:'save',...payload})).ok;
   form.reset();show(x);note.textContent='Połączono. Skanowanie w toku.';
  }catch(err){note.textContent=err.message}finally{save.disabled=false}
 };
 return async()=>{try{const cfg=(await api('kino-ex-session',{action:'status'})).ok;show(cfg);
 $('allowedEx').replaceChildren(...Object.entries(cfg.categories).map(([id,label])=>el('label',{},el('input',{type:'checkbox',value:id,checked:cfg.selected.includes(+id)}),' '+label)));
 const apply=$('applyEx');apply.disabled=!cfg.local;
 apply.onclick=()=>akcja(apply,async()=>{
 const ids=[...$('allowedEx').querySelectorAll('input:checked')].map(i=>+i.value);
 await api('kino-ex-session',{action:'categories',ids});
 $('filterExInfo').textContent=' Zapisano. Odśwież wyniki na liście życzeń.';
 })}catch(err){note.textContent=err.message}}
}
const exRefresh=exConfigure();
