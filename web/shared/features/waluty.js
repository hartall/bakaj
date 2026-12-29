// Kursy walut i kryptowalut ze zmiana z 7 dni (serwer: waluty.py, te same listy par).
const walutyM=magazyn({kursy:{}});
const WALUTY={EUR:['€','euro'],USD:['$','dolar'],GBP:['£','funt'],CHF:['CHF','frank szwajcarski'],CZK:['CZK','korona czeska'],NOK:['NOK','korona norweska'],JPY:['¥','jen'],CAD:['CAD','dolar kanadyjski'],AUD:['AUD','dolar australijski'],BTC:['BTC','Bitcoin'],ETH:['ETH','Ethereum'],BNB:['BNB','BNB'],SOL:['SOL','Solana'],XRP:['XRP','XRP'],DOGE:['DOGE','Dogecoin']};
const KRYPTO=['BTC','ETH','BNB','SOL','XRP','DOGE'],PARY=[['Waluty w złotych','PLN',['EUR','USD','GBP','CHF','CZK','NOK']],['Kryptowaluty w złotych','PLN',KRYPTO],['Kryptowaluty w dolarach','USD',KRYPTO],['Waluty w dolarach','USD',['EUR','GBP','CHF','JPY','CAD','AUD']]];
const paraJest=p=>PARY.some(([,na,k])=>k.some(x=>x+'-'+na==p));
let walutyPary=[],walutyOdswiez=()=>{};
// Nowy wybor par pobiera kursy od razu; spozniona odpowiedz dla poprzedniego wyboru jest pomijana.
function walutyWybierz(pary){if(''+pary==''+walutyPary)return;walutyPary=pary;
walutyOdswiez=pary.length?okresowo(async()=>{try{const {kursy}=(await api('waluty',{pary})).ok;if(pary==walutyPary)walutyM.ustaw({kursy});return true}catch{if(pary==walutyPary)walutyM.ustaw({kursy:{}})}},600000,60000):()=>{}}
const kursTekst=x=>liczbaStala(x,x>=1000?0:x>=1?2:4);
