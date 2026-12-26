const $=id=>document.getElementById(id),main=$('main'),page=location.pathname
const el=(tag,props={},to=main)=>{const e=Object.assign(document.createElement(tag),props);to.append(e);return e}
const toast=m=>{$('toast').textContent=m;$('toast').classList.add('on');setTimeout(()=>$('toast').classList.remove('on'),2500)}
async function api(url,method='GET',body){const r=await fetch(url,{method,headers:{'content-type':'application/json','x-app':'1'},body:body&&JSON.stringify(body)})
 if(r.status===401&&page!=='/')location.href='/'
 const d=await r.json().catch(()=>({}));if(!r.ok){toast(d.error||'Something went wrong');throw 0}return d}
if(page!=='/'){for(const [h,t] of [['/chat','Genie'],['/cart','Cart'],['/orders','Orders'],['/profile','Profile']])el('a',{href:h,textContent:t,className:h===page?'on':''},$('nav'))
 el('button',{textContent:'Log out',onclick:async()=>{await api('/api/logout','POST');location.href='/'}},$('nav'))}
function fields(p={}){const f={}
 const pick=(k,list)=>{f[k]=el('select');for(const v of list)el('option',{textContent:v},f[k]);if(p[k])f[k].value=p[k]}
 pick('diet',['veg','jain','eggetarian','nonveg']);pick('city',['Bengaluru','Mumbai','Delhi','Hyderabad','Chennai','Pune'])
 f.allergens=el('input',{placeholder:'Allergens, comma separated',value:(p.allergens||[]).join(', ')})
 f.budget=el('input',{type:'number',value:p.budget||500});f.address=el('input',{placeholder:'Address',value:p.address||''})
 return()=>({diet:f.diet.value,city:f.city.value,budget:+f.budget.value,address:f.address.value,allergens:f.allergens.value.split(',').filter(x=>x.trim())})}
const tiles=(node,at)=>{const m=L.map(node).setView(at,13);L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{attribution:'© OpenStreetMap'}).addTo(m);return m}
const views={
'/'(){const email=el('input',{type:'email',placeholder:'Email'}),password=el('input',{type:'password',placeholder:'Password (8+)'});el('p',{textContent:'New here? Fill in what you can eat, then sign up.'});const prof=fields()
 const go=async kind=>{await api('/api/'+kind,'POST',{email:email.value,password:password.value,profile:prof()});location.href='/chat'}
 el('button',{textContent:'Log in',className:'go',onclick:()=>go('login')});el('button',{textContent:'Sign up',onclick:()=>go('signup')})},
async '/profile'(){const p=await api('/api/profile'),prof=fields(p);let at=[p.lat,p.lng]
 el('p',{textContent:'Click the map to set your delivery point.'});const m=tiles(el('div',{className:'map'}),at),pin=L.circleMarker(at).addTo(m);let city
 m.on('click',e=>{at=[e.latlng.lat,e.latlng.lng];pin.setLatLng(at);city=true})
 el('button',{textContent:'Save profile',className:'go',onclick:async()=>{const d=prof();if(d.city===p.city||city)Object.assign(d,{lat:at[0],lng:at[1]});await api('/api/profile','PUT',d);toast('Saved. Your cart was cleared.')}})},
async '/cart'(){const show=async()=>{const c=await api('/api/cart');main.textContent=''
  if(!c.items.length)return el('div',{className:'card',textContent:'Your cart is empty'})
  for(const i of c.items){const row=el('div',{className:'card row'});el('span',{textContent:`${i.name} · ₹${i.price}`},row);const q=el('span',{},row)
   const set=async n=>{await api('/api/cart','POST',{dish_id:i.dish_id,quantity:n});show()}
   el('button',{textContent:'−',onclick:()=>set(i.quantity-1)},q);el('b',{textContent:i.quantity},q);el('button',{textContent:'+',onclick:()=>set(i.quantity+1)},q)}
  el('div',{className:'card',textContent:`Total ₹${c.total} · ${c.eta_minutes} min`})
  el('button',{textContent:'Review order',className:'go',onclick:async e=>{const v=await api('/api/preview','POST',{});e.target.remove()
   el('div',{className:'card',textContent:[`Deliver ${v.items.length} item(s) for ₹${v.total}?`,...v.warnings].join(' · ')})
   el('button',{textContent:'Yes, place order',className:'go',onclick:async()=>{const o=await api('/api/orders','POST',{confirmation_id:v.confirmation_id,acknowledge_warnings:true});location.href='/orders?id='+o.order_id}})}})};await show()},
async '/orders'(){const id=new URLSearchParams(location.search).get('id')
 if(!id){const list=await api('/api/orders');if(!list.length)el('div',{className:'card',textContent:'No orders yet'})
  for(const o of list){const base='/api/orders/'+encodeURIComponent(o.order_id)
   el('a',{href:'/orders?id='+encodeURIComponent(o.order_id),className:'card row',textContent:`${o.restaurant||o.order_id} · ${o.items.map(i=>i.quantity+' × '+i.name).join(', ')} · ₹${o.total} · ${o.status}${o.stars?' · '+'★'.repeat(o.stars):''}`})
   const row=el('div');el('button',{textContent:'Reorder',onclick:async()=>{await api(base+'/reorder','POST',{});location.href='/cart'}},row)
   if(o.status==='DELIVERED'&&!o.stars)for(let n=1;n<=5;n++)el('button',{textContent:n+'★',onclick:async()=>{await api(base+'/rate','POST',{stars:n});location.reload()}},row)}
  return}
 const url=`/api/orders/${encodeURIComponent(id)}/track`;let o=await api(url);const card=el('div',{className:'card'})
 if(!o.home)return card.textContent=o.status
 const pay=el('div',{className:'card'}),done=m=>pay.textContent=m==='DEMO_UPI'?'✅ Demo payment confirmed. No money moved.':'💵 Cash on delivery selected'
 const choose=async method=>{await api(url.replace('/track','/pay'),'POST',{method});done(method)}
 if(o.payment)done(o.payment);else if(o.status!=='CANCELLED'){el('b',{textContent:`Pay ₹${o.total} (demo only)`},pay)
  el('button',{textContent:'Demo UPI',className:'go',onclick:()=>{pay.textContent='DEMO PAYMENT SCREEN. Never enter a real PIN or password.';el('button',{textContent:`Confirm ₹${o.total}`,className:'go',onclick:()=>choose('DEMO_UPI')},pay)}},pay)
  el('button',{textContent:'Cash on delivery',onclick:()=>choose('CASH_ON_DELIVERY')},pay)}
 const m=tiles(el('div',{className:'map'}),o.home),a=o.origin,b=o.home
 L.marker(a,{icon:L.divIcon({html:'🍽️',className:'scooter'})}).addTo(m);L.marker(b,{icon:L.divIcon({html:'🏠',className:'scooter'})}).addTo(m)
 L.polyline([a,b],{color:'#ff3d77',dashArray:'6 8'}).addTo(m);m.fitBounds([a,b],{padding:[40,40]})
 const bike=L.marker(a,{icon:L.divIcon({html:'🛵',className:'scooter'})}).addTo(m)
 let shown=o.progress,target=o.progress
 const paint=()=>{target=o.status==='DELIVERED'?1:o.progress;card.textContent=`${o.restaurant}: ${o.status.replaceAll('_',' ')} (simulated position)`}
 const move=()=>{shown+=(target-shown)*.02;bike.setLatLng([a[0]+(b[0]-a[0])*shown,a[1]+(b[1]-a[1])*shown]);requestAnimationFrame(move)};paint();move()
 const poll=async()=>{o=await api(url);paint();if(!['DELIVERED','CANCELLED'].includes(o.status))setTimeout(poll,3000)};poll()
 el('button',{textContent:'Cancel order',onclick:async()=>{await api('/api/orders/'+encodeURIComponent(id),'DELETE');o=await api(url);paint()}})},
async '/chat'(){const log=el('div'),bar=el('form',{id:'bar'}),t=el('input',{id:'t',placeholder:'What are you craving?',maxLength:1000},bar);el('button',{textContent:'Send',className:'go'},bar)
 const say=(text,cls='')=>{const e=el('div',{textContent:text,className:'msg '+cls},log);e.scrollIntoView({block:'nearest'});return e}
 for(const m of await api('/api/chat/history'))say(m.text,m.role==='user'?'me':'')
 let busy=false,spoken=false
 const Rec=window.SpeechRecognition||window.webkitSpeechRecognition
 if(Rec){const mic=el('button',{type:'button',textContent:'🎤',title:'Speak'},bar)
  mic.onclick=()=>{const r=new Rec();r.lang='en-IN';speechSynthesis.cancel();mic.textContent='🔴'
   r.onresult=e=>{spoken=true;send(e.results[0][0].transcript.replace(/[.!]+$/,''))};r.onerror=()=>toast('Could not hear you. Check mic permission.');r.onend=()=>mic.textContent='🎤';r.start()}}
 const send=async text=>{if(busy||!text.trim())return;busy=true;t.value='';say(text,'me');const wait=say('','dots')
  try{const r=await fetch('/api/chat',{method:'POST',headers:{'content-type':'application/json','x-app':'1'},body:JSON.stringify({text})});if(!r.ok)throw 0
   const rd=r.body.getReader(),dec=new TextDecoder();let buf=''
   for(;;){const{value,done}=await rd.read();if(done)break;buf+=dec.decode(value,{stream:true});const parts=buf.split('\n\n');buf=parts.pop()
    for(const part of parts){const e=JSON.parse(part.slice(6))
     if(e.type==='reply'){say(e.text);if(spoken){speechSynthesis.cancel();speechSynthesis.speak(Object.assign(new SpeechSynthesisUtterance(e.text),{lang:'en-IN'}))}}
     if(e.type==='tool'){const d=el('details',{},log);el('summary',{textContent:(e.ok?'✓ ':'✗ ')+e.name},d);el('div',{textContent:e.result},d);log.append(wait)
      if(e.name==='preview_order'&&e.ok){const c=await api('/api/compare/'+JSON.parse(e.result).restaurant_id),box=el('div',{className:'card'},log)
       el('b',{textContent:'How this pick compares'},box)
       for(const [r,tag] of [[c.chosen,'✅ Picked'],...c.others.map(o=>[o,'Also available'])])if(r)el('div',{textContent:`${tag}: ${r.name} · ★${r.rating} · from ${r.eta} min · ${r.dishes.join(', ')}`},box);log.append(wait)}
      if(e.name==='place_order'&&e.ok)el('a',{href:'/orders?id='+JSON.parse(e.result).order_id,textContent:'💳 Pay and track',className:'card row'},log)}}}
  }catch{say('Could not reach Genie. Try again.')}
  wait.remove();busy=false}
 bar.onsubmit=e=>{e.preventDefault();spoken=false;send(t.value)}}}
views[page]?.()
let x=0,y=0,rx=0,ry=0
addEventListener('pointermove',e=>{x=e.clientX;y=e.clientY;$('glow').style.transform=`translate(${x}px,${y}px)`;$('ring').classList.toggle('big',!!e.target.closest('button,a,input,select,summary'))})
;(function follow(){rx+=(x-rx)*.18;ry+=(y-ry)*.18;$('ring').style.transform=`translate(${rx}px,${ry}px)`;requestAnimationFrame(follow)})()
