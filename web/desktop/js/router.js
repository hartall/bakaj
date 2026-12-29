// ---------- menu ----------
const STRONY={pulpit:async()=>{torrenty()},tagiStr:drogi,pliki:menedzer,biblioteka:biblioteka,kino:kino,wish:zyczenia,smb:async()=>{await smb();await zadania()},siec:siec,dyski:dyskManager,monitoring:monitoring,monitor:monitor,wykresy:()=>wUstaw(.5),alerty:()=>alerty(false),ustawienia:()=>Promise.all([alerty(),logi(),urzadzenia(),LADUJ[uZakl]&&LADUJ[uZakl]()]),dziennik:async()=>{if(!smbStan)await smb().catch(()=>{});await dziennik()}};
function ktora(){if(profilDziecko())return'biblioteka';let h=location.hash.slice(1).split('/')[0];if(h=='skaner')h='monitoring';if(h=='seriale')h='wish';if(h=='setup')return TV&&!TEL?'setup':'pulpit';return h in STRONY?h:'pulpit'}
function strona(){if($('panel').hidden)return;if(TV)return tvStrona();const s=ktora();igStan().catch(()=>{});document.querySelectorAll('[data-str]').forEach(d=>d.hidden=d.dataset.str!=s);document.querySelectorAll('nav a').forEach(a=>a.hash=='#'+s?a.setAttribute('aria-current','page'):a.removeAttribute('aria-current'));mStan(s);scrollTo(0,0);{const z=location.hash.split('/')[1];if(s=='ustawienia'&&/^[a-z]+$/.test(z||''))zakladka(z)}
$('bok').hidden=profilDziecko();if(STRONY[s])STRONY[s]().catch(e=>powiedz(e.message,true));bokWczytaj().catch(()=>{})}
addEventListener('hashchange',()=>{$('komunikat').hidden=true;strona()});
setInterval(()=>{if(!$('panel').hidden&&!document.hidden&&(TV?ktora()=='pulpit'&&!TEL:!profilDziecko()))pulpit().catch(()=>{})},5000);
odpytuj(2500,()=>ktora()=='pulpit',torrenty);
setInterval(()=>{if(!$('panel').hidden&&!document.hidden&&ktora()=='monitor')monitor().catch(()=>{})},5000);
setInterval(()=>{if($('panel').hidden||document.hidden)return;const s=ktora();if(s=='wykresy'&&wKursor==null)wykresy().catch(()=>{});else if(s=='alerty')alerty(false).catch(()=>{});},60000);
