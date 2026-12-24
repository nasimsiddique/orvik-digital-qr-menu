const menu=document.getElementById('menu'),cats=document.getElementById('categories');let data=[],active='All',cart={};const params=new URLSearchParams(location.search);const tableNo=Number(params.get('table'))||1;document.getElementById('tableLabel').textContent=`Ordering for Table ${tableNo}`;
function esc(s){return String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
async function load(){try{data=await(await fetch('/api/menu')).json();const all=['All',...new Set(data.map(x=>x.category))];cats.innerHTML=all.map(c=>`<button class="chip ${c===active?'active':''}" data-c="${esc(c)}">${esc(c)}</button>`).join('');cats.querySelectorAll('button').forEach(b=>b.onclick=()=>{active=b.dataset.c;render()});render()}catch{menu.textContent='Unable to load menu. Refresh the page.'}}
function render(){const rows=active==='All'?data:data.filter(x=>x.category===active);menu.innerHTML=rows.map(x=>`<article class="card"><img src="${esc(x.image_url||'https://placehold.co/600x400?text=Food')}" alt="${esc(x.name)}"><div class="info"><h3>${esc(x.name)}</h3><p>${esc(x.description)}</p><span class="price">₹${Number(x.price).toFixed(0)}</span><div class="add-row"><button onclick="addItem(${x.id})">Add to cart +</button><span>${cart[x.id]?.quantity||0} added</span></div></div></article>`).join('')||'<p>No items available.</p>';cats.querySelectorAll('button').forEach(b=>b.classList.toggle('active',b.dataset.c===active))}
function addItem(id){const x=data.find(i=>i.id===id);if(!x)return;if(!cart[id])cart[id]={...x,quantity:0};cart[id].quantity++;updateCart();render()}
function changeQty(id,delta){if(!cart[id])return;cart[id].quantity+=delta;if(cart[id].quantity<=0)delete cart[id];updateCart();renderCart()}
function updateCart(){const count=Object.values(cart).reduce((s,x)=>s+x.quantity,0);document.getElementById('cartCount').textContent=count;document.getElementById('cartFab').style.display=count?'block':'none';}
function openCart(){renderCart();document.getElementById('cartModal').classList.remove('hidden')};function closeCart(){document.getElementById('cartModal').classList.add('hidden')}
function renderCart(){const lines=Object.values(cart);document.getElementById('cartLines').innerHTML=lines.map(x=>`<div class="cart-line"><div><b>${esc(x.name)}</b><small>₹${x.price} each</small></div><div class="qty"><button type="button" onclick="changeQty(${x.id},-1)">−</button>${x.quantity}<button type="button" onclick="changeQty(${x.id},1)">+</button></div><b>₹${(x.price*x.quantity).toFixed(0)}</b></div>`).join('')||'<p>Your cart is empty.</p>';const total=lines.reduce((s,x)=>s+x.price*x.quantity,0);document.getElementById('cartTotal').textContent=`Total: ₹${total.toFixed(0)}`}
document.getElementById('checkout').onsubmit=async e=>{e.preventDefault();const items=Object.values(cart).map(x=>({item_id:x.id,quantity:x.quantity}));if(!items.length)return;const msg=document.getElementById('checkoutMessage');msg.textContent='Placing your order…';try{const r=await fetch('/api/orders',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({customer_name:document.getElementById('customerName').value,table_no:tableNo,notes:document.getElementById('orderNotes').value,items})});const result=await r.json();if(!r.ok)throw new Error(result.detail||'Could not place order');msg.innerHTML=`Order placed successfully!<br>Order ID: <b>${esc(result.order_code)}</b><br>Total: ₹${Number(result.total).toFixed(0)}<br><button type="button" onclick="trackOrder('${esc(result.order_code)}')">Track this order</button>`;cart={};updateCart();render();renderCart();e.target.reset()}catch(err){msg.textContent=err.message}};
load();

let trackingTimer=null;
async function trackOrder(code){
 const panel=document.getElementById('trackingPanel');
 document.getElementById('trackingCode').textContent='Order ID: '+code+' · Table '+tableNo;
 panel.classList.remove('hidden');
 if(trackingTimer)clearInterval(trackingTimer);
 await refreshTracking(code);
 trackingTimer=setInterval(()=>refreshTracking(code),8000);
}
async function refreshTracking(code){
 try{
  const r=await fetch('/api/orders/'+encodeURIComponent(code));
  if(!r.ok)throw new Error('Order not found');
  const o=await r.json();
  const steps=['New','Accepted','Preparing','Ready','Completed'];
  const labels={New:'Order received',Accepted:'Accepted by restaurant',Preparing:'Your food is being prepared',Ready:'Ready to serve',Completed:'Order completed',Rejected:'Order rejected'};
  const idx=steps.indexOf(o.status);
  document.getElementById('trackingStatus').innerHTML=`<span class="status status-${o.status.toLowerCase()}">${esc(labels[o.status]||o.status)}</span><div class="progress-steps">${steps.map((x,i)=>`<span class="${idx>=i?'done':''}">${x}</span>`).join('')}</div>`;
  document.getElementById('trackingItems').innerHTML=o.items.map(i=>`<div class="cart-line"><span>${esc(i.item_name)} × ${i.quantity}</span><b>₹${(i.unit_price*i.quantity).toFixed(0)}</b></div>`).join('')+`<h3>Total: ₹${Number(o.total).toFixed(0)}</h3>`;
  document.getElementById('trackingUpdated').textContent='Status refreshes automatically every 8 seconds.';
  if(['Completed','Rejected'].includes(o.status)&&trackingTimer){clearInterval(trackingTimer);trackingTimer=null;}
 }catch(e){document.getElementById('trackingStatus').textContent=e.message;}
}
function closeTracking(){document.getElementById('trackingPanel').classList.add('hidden');if(trackingTimer){clearInterval(trackingTimer);trackingTimer=null;}}
