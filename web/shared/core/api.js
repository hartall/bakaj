// Jedyne wejscie do serwera. Po utracie sesji wysyla zdarzenie bakaj-wylogowano, a strona pokazuje logowanie.
async function api(p,d,sygnal){let r,j;try{r=await fetch('/api/'+p,d?{method:'POST',headers:{'X-Panel':'1','Content-Type':'application/json'},body:JSON.stringify(d),signal:sygnal}:{});j=await r.json()}catch(e){throw Error('Panel nie odpowiada. Sprawdź, czy Raspberry Pi działa.')}
if(r.status==401)dispatchEvent(new Event('bakaj-wylogowano'));if(!r.ok)throw Error(j.blad);return j}
