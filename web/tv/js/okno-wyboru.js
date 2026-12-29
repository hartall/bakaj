function tvChoices(title,items,index,fn){
 const d=el('dialog',{className:'exDialog'},el('h2',{textContent:title})),prev=document.activeElement;
 const buttons=[...items,'Anuluj'].map((t,i)=>el('button',{type:'button',textContent:t,onclick:()=>{d.close();d.remove();prev?.focus();if(i<items.length)fn(i)}}));
 d.append(...buttons);document.body.append(d);d.onclose=()=>d.remove();d.showModal();(buttons[index]||buttons[0]).focus()
}
