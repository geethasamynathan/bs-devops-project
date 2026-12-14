const $=id=>document.getElementById(id);const money=p=>new Intl.NumberFormat('en-IN',{style:'currency',currency:'INR'}).format(p/100);let products=[],cart={items:[]},busy=false;

async function api(path,method='GET',body){const r=await fetch('/api/'+path,{method,headers:{'Content-Type':'application/json'},...(body===undefined?{}:{body:JSON.stringify(body)})});const data=await r.json();if(!r.ok)throw Error(data.error||r.status);return data;}

async function action(fn){if(busy)return;busy=true;try{await fn();}catch(e){$('message').textContent=e.message;}finally{busy=false;}}

function button(label,fn,disabled=false){const b=document.createElement('button');b.textContent=label;b.disabled=disabled;b.onclick=()=>action(fn);return b;}

async function update(id,q){cart=await api('cart/'+id,'PUT',{quantity:q});render();}

function render(){ $('products').replaceChildren();for(const p of products){const a=document.createElement('article');const q=cart.items.find(i=>i.id===p.id)?.quantity||0;a.innerHTML=`<div class="photo"><img src="/static/${encodeURIComponent(p.image)}" alt="${p.name}"></div><h3>${p.name}</h3><p>${money(p.price)}</p><p class="${p.stock?'stock':'empty'}">${p.stock?p.stock+' in stock':'Out of stock'}</p>`;a.append(button('Add to cart',()=>update(p.id,q+1),q>=p.stock));$('products').append(a);} $('cart').replaceChildren();for(const i of cart.items){const row=document.createElement('div');row.className='line';const label=document.createElement('span');label.textContent=i.name+' × '+i.quantity;row.append(label,button('−',()=>update(i.id,i.quantity-1)),button('+',()=>update(i.id,i.quantity+1)),button('Remove',()=>update(i.id,0)),document.createTextNode(money(i.line_total)));$('cart').append(row);}if(!cart.items.length)$('cart').textContent='Your cart is empty';for(const k of ['subtotal','discount','total'])$(k).textContent=money(cart[k]);$('count').textContent=cart.items.reduce((s,i)=>s+i.quantity,0)+' items';$('checkout').disabled=!cart.items.length;}

async function load(){products=await api('products');cart=await api('cart');render();const related=await api('recommendations');$('related').hidden=!related.length;$('recommendations').textContent=related.join(' • ');}

$('checkout').onclick=()=>action(async()=>{const receipt=await api('checkout','POST',{});await load();$('message').textContent='Order '+receipt.order_id+' successful! Paid '+money(receipt.total);});action(load);

 