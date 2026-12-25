import React, {useEffect, useState} from 'react';
import {createRoot} from 'react-dom/client';
import './style.css';

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000';
async function request(path, options = {}) {
  const response = await fetch(API + path, {...options, headers: {'Content-Type':'application/json', ...(localStorage.token ? {Authorization:`Bearer ${localStorage.token}`} : {}), ...options.headers}});
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Please check your input');
  return data;
}
function Genie({onCart}) {
  const [messages,setMessages]=useState([{role:'Genie',text:'Tell me what you would like to eat.'}]);
  const [text,setText]=useState(''), [busy,setBusy]=useState(false), [preview,setPreview]=useState(null), [stage,setStage]=useState('');
  const append=(role,text)=>setMessages(items=>[...items,{role,text}]);
  async function chat(e) {
    e.preventDefault(); const message=text.trim(); if(!message||busy)return;
    setText('');setBusy(true);append('You',message);
    try {
      const response=await fetch(API+'/api/genie/chat',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+localStorage.token},body:JSON.stringify({message})});
      if(!response.ok)throw new Error('Unable to start chat');
      const reader=response.body.getReader(), decoder=new TextDecoder(); let buffer='', assistantStarted=false;
      while(true){const {value,done}=await reader.read();if(done)break;buffer+=decoder.decode(value,{stream:true});let pos;
        while((pos=buffer.indexOf('\n\n'))>=0){const block=buffer.slice(0,pos);buffer=buffer.slice(pos+2);const kind=block.split('\n').find(x=>x.startsWith('event: '))?.slice(7);const raw=block.split('\n').find(x=>x.startsWith('data: '))?.slice(6);if(!raw)continue;const data=JSON.parse(raw);
          if(kind==='text'){if(!assistantStarted){append('Genie',data.text);assistantStarted=true}else setMessages(items=>items.map((item,i)=>i===items.length-1&&item.role==='Genie'?{...item,text:item.text+data.text}:item));}
          if(kind==='tool'){append('Tool',`${data.name} · ${data.phase}${data.message?' · '+data.message:''}`);assistantStarted=false;}
          if(kind==='cart'){onCart(data);setPreview(null);setStage('');}
          if(kind==='error')append('Genie',data.message);
        }
      }
    }catch(err){append('Genie',err.message)}finally{setBusy(false)}
  }
  async function previewOrder(){try{const result=await request('/api/genie/preview',{method:'POST'});setPreview(result);setStage('approve');append('Tool','preview_order · complete')}catch(err){append('Genie',err.message)}}
  async function approve(action){try{const result=await request('/api/genie/approve',{method:'POST',body:JSON.stringify({action:action==='yes'&&stage==='high'?'confirm_high':action})});if(result.status==='confirm_high_total'){setStage('high');return}setPreview(null);setStage('');if(result.status==='placed'){append('Genie',`Order placed: ${result.order.order_id}`);onCart({items:[],total:0})}else append('Genie','Order not placed.')}catch(err){append('Genie',err.message);setPreview(null);setStage('')}}
  return <section className="card genie"><h2>Chat with Genie</h2><div className="messages" aria-live="polite">{messages.map((m,i)=><div className={'message '+m.role.toLowerCase()} key={i}><b>{m.role}</b> {m.text}</div>)}</div><form onSubmit={chat}><input aria-label="Message Genie" value={text} onChange={e=>setText(e.target.value)} placeholder="What would you like to eat?"/><button disabled={busy}>Send</button></form><button disabled={busy} onClick={previewOrder}>Preview order</button>{preview&&<div className="preview"><h3>Review your order</h3>{preview.items.map(item=><p key={item.dish_id}>{item.qty} × {item.name} · ₹{item.price*item.qty}</p>)}<strong>Total ₹{preview.total}</strong>{stage==='approve'?<p>Place this order?</p>:<p>This total is above ₹2,000. Confirm this higher amount separately?</p>}<button onClick={()=>approve('yes')}>{stage==='high'?'Confirm higher amount':'Yes, place order'}</button><button onClick={()=>approve('cancel')}>Cancel</button></div>}</section>
}
function App() {
  const [user,setUser] = useState(null), [email,setEmail] = useState(''), [password,setPassword] = useState('');
  const [restaurants,setRestaurants] = useState([]), [menu,setMenu] = useState(null), [cart,setCart] = useState({items:[],total:0});
  const [filters,setFilters] = useState({cuisine:'',max_price:'',min_rating:'',max_eta:''}), [error,setError] = useState('');
  const [profile,setProfile] = useState(null), [allergens,setAllergens] = useState('');
  const run = async fn => {try {setError(''); await fn();} catch(e) {setError(e.message)}};
  async function load() {const u=await request('/api/me');setUser(u);setProfile(u.profile);setAllergens(u.profile.allergens.join(', '));setCart(await request('/api/cart'));}
  useEffect(()=>{if(localStorage.token) run(load)},[]);
  async function auth(mode) {const result=await request('/api/'+mode,{method:'POST',body:JSON.stringify({email,password})});localStorage.token=result.token;setPassword('');await load()}
  async function search() {const params=new URLSearchParams(Object.entries(filters).filter(([,v])=>v!==''));setRestaurants(await request('/api/restaurants?'+params));}
  async function saveProfile(e) {e.preventDefault();const p={...profile,allergens:allergens.split(',').map(x=>x.trim()).filter(Boolean),budget:Number(profile.budget),latitude:profile.latitude === '' ? null : Number(profile.latitude),longitude:profile.longitude === '' ? null : Number(profile.longitude)};const result=await request('/api/me',{method:'PUT',body:JSON.stringify(p)});setProfile(result.profile);setMenu(null);await search()}
  async function add(d) {setCart(await request('/api/cart',{method:'POST',body:JSON.stringify({restaurant_id:menu.id,dish_id:d.id,qty:1})}));}
  async function quantity(item,qty) {setCart(await request('/api/cart/'+item.dish_id,{method:'PUT',body:JSON.stringify({qty})}));}
  if(!user) return <main><header>Twiggy Genie</header><div className="card"><h2>Sign in or create an account</h2><input placeholder="Email" value={email} onChange={e=>setEmail(e.target.value)}/><input type="password" placeholder="Password (8+ characters)" value={password} onChange={e=>setPassword(e.target.value)}/><button onClick={()=>run(()=>auth('login'))}>Sign in</button><button onClick={()=>run(()=>auth('signup'))}>Sign up</button>{error&&<p role="alert">{error}</p>}</div></main>;
  return <main><header>🍊 Twiggy Genie <button onClick={()=>{localStorage.removeItem('token');setUser(null);setRestaurants([]);setMenu(null)}}>Sign out</button></header>{error&&<p role="alert">{error}</p>}<div className="layout"><section><Genie onCart={setCart}/><form className="card" onSubmit={e=>run(()=>saveProfile(e))}><h2>Your profile</h2><label>City <input value={profile.city} onChange={e=>setProfile({...profile,city:e.target.value})}/></label><label>Address <input value={profile.address} onChange={e=>setProfile({...profile,address:e.target.value})}/></label><label>Diet <select value={profile.diet} onChange={e=>setProfile({...profile,diet:e.target.value})}>{['veg','jain','eggetarian','nonveg'].map(x=><option key={x}>{x}</option>)}</select></label><label>Allergens, comma separated <input value={allergens} onChange={e=>setAllergens(e.target.value)}/></label><label>Budget ₹ <input type="number" value={profile.budget} onChange={e=>setProfile({...profile,budget:e.target.value})}/></label><label>Latitude <input type="number" step="any" value={profile.latitude ?? ''} onChange={e=>setProfile({...profile,latitude:e.target.value})}/></label><label>Longitude <input type="number" step="any" value={profile.longitude ?? ''} onChange={e=>setProfile({...profile,longitude:e.target.value})}/></label><button>Save profile</button></form><div className="card"><h2>Find restaurants</h2>{Object.keys(filters).map(k=><label key={k}>{k.replace('_',' ')} <input value={filters[k]} onChange={e=>setFilters({...filters,[k]:e.target.value})}/></label>)}<button onClick={()=>run(search)}>Search</button></div>{restaurants.map(r=><div className="card" key={r.id}><b>{r.name}</b> · {r.cuisine} · ★{r.rating} · {r.is_open?'Open':'Closed'} {r.eta!=null&&`· ${r.eta} min`}<button onClick={()=>run(async()=>setMenu(await request('/api/restaurants/'+r.id+'/menu')))}>View menu</button></div>)}{menu&&<div className="card"><h2>{menu.name} menu</h2>{menu.dishes.map(d=><p key={d.id}>{d.name} · ₹{d.price} · {d.veg_type} {d.eta!=null&&`· ${d.eta} min`} <button disabled={!d.eligible} onClick={()=>run(()=>add(d))}>{d.eligible?'Add':'Unavailable'}</button></p>)}</div>}</section><aside><h2>Live cart</h2>{cart.items.map(x=><p key={x.dish_id}>{x.name} · ₹{x.price}<br/><button onClick={()=>run(()=>quantity(x,x.qty-1))}>−</button> {x.qty} <button onClick={()=>run(()=>quantity(x,x.qty+1))}>+</button></p>)}<hr/><b>Total ₹{cart.total}</b></aside></div></main>
}
createRoot(document.getElementById('root')).render(<App/>);
