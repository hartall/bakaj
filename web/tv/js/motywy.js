// ---------- wyglad ekranu telewizora ----------
// Jest jeden: Neon. Style data-motyw=vice sa podstawa, z ktorej korzysta tez telefon.
document.documentElement.dataset.motyw='vice';document.documentElement.dataset.layout='neon';
try{localStorage.removeItem('tvMotyw')}catch{}
