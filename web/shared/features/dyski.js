// Zapelnienie dyskow Raspberry Pi (serwer: narzedzia.dyski). Partycja startowa sie nie liczy; po bledzie zostaja ostatnie dane.
const dyskiM=magazyn({dyski:[],brakFilmow:false});
const dyskiOdswiez=okresowo(async()=>{try{const l=(await api('pulpit')).dyski.filter(d=>d.gdzie&&!d.gdzie.startsWith('/boot')&&d.razem>0&&d.wolne!=null).map(d=>({gdzie:d.gdzie,system:d.gdzie=='/',procent:Math.round(100*(d.razem-d.wolne)/d.razem)})).sort((a,b)=>a.system-b.system);
dyskiM.ustaw({dyski:l,brakFilmow:l.every(d=>d.system)});return true}catch{return false}},60000,10000);
