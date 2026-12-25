import React, {useEffect, useRef, useState} from 'react';
import {createRoot} from 'react-dom/client';
import {parseEventBlock, splitEvents, formatPrice} from './ui-utils.js';
import './style.css';

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000';

async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(API + path, {...options, headers: {'Content-Type': 'application/json', ...(localStorage.token ? {Authorization: `Bearer ${localStorage.token}`} : {}), ...options.headers}});
  } catch { throw new Error('Could not reach Twiggy. Check your connection and try again.'); }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Something went wrong. Please try again.');
  return data;
}

const paths = {
  spark: 'M12 2l1.8 5.6L19 9.5l-5.2 1.9L12 17l-1.8-5.6L5 9.5l5.2-1.9L12 2zM19 16l.7 2.1L22 19l-2.3.9L19 22l-.7-2.1L16 19l2.3-.9L19 16z',
  bag: 'M5 8h14l1 12H4L5 8zm4 0V6a3 3 0 0 1 6 0v2',
  arrow: 'M5 12h14m-5-5 5 5-5 5',
  send: 'M4 12l15-7-4 14-3-5-8-2zm8 2 7-9',
  chevron: 'm7 10 5 5 5-5',
  plus: 'M12 5v14M5 12h14',
  minus: 'M5 12h14',
  user: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zm-7 8a7 7 0 0 1 14 0',
  sliders: 'M4 7h10m4 0h2M4 17h2m4 0h10M14 4v6M10 14v6',
  clock: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zm0 4v5l3 2',
  check: 'm5 12 4 4L19 6',
};
function Icon({name, size = 18, className = ''}) { return <svg aria-hidden="true" className={className} width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d={paths[name]}/></svg>; }
function Brand() { return <div className="brand"><span className="brand-mark"><Icon name="spark" size={19}/></span><span>Twiggy<span className="brand-accent"> Genie</span></span></div>; }
function Alert({message}) { return message ? <div className="alert" role="alert"><span aria-hidden="true">!</span><p>{message}</p></div> : null; }

function Auth({onAuthenticated}) {
  const [email, setEmail] = useState(''), [password, setPassword] = useState('');
  const [error, setError] = useState(''), [busy, setBusy] = useState('');
  async function authenticate(mode) {
    if (busy) return;
    setError(''); setBusy(mode);
    try {
      const result = await request('/api/' + mode, {method: 'POST', body: JSON.stringify({email, password})});
      localStorage.token = result.token; setPassword(''); await onAuthenticated();
    } catch (err) { setError(err.message); } finally { setBusy(''); }
  }
  return <div className="auth-shell"><header className="auth-header"><Brand/><span>YOUR PERSONAL FOOD ASSISTANT</span></header><main className="auth-layout">
    <section className="auth-intro"><div className="eyebrow"><span className="dot"/> FOOD, FIGURED OUT</div><h1>Good food.<br/><em>Less searching.</em></h1><p>Tell Genie what you’re craving. We’ll help you find something delicious that fits your preferences.</p><div className="auth-note"><Icon name="spark"/><span>Thoughtful picks, made for you.</span></div></section>
    <section className="auth-card"><div className="auth-icon"><Icon name="spark" size={23}/></div><p className="overline">WELCOME TO TWIGGY GENIE</p><h2>Let’s get you in.</h2><p className="muted">Sign in or create an account to start your order.</p><form onSubmit={e => {e.preventDefault(); authenticate('login');}}><label>Email address<input type="email" autoComplete="email" required placeholder="you@example.com" value={email} onChange={e=>setEmail(e.target.value)}/></label><label>Password<input type="password" autoComplete="current-password" required minLength={8} placeholder="At least 8 characters" value={password} onChange={e=>setPassword(e.target.value)}/></label><Alert message={error}/><button className="button primary full" disabled={!!busy}>{busy==='login'?'Signing in…':'Sign in'}<Icon name="arrow"/></button><button type="button" className="button secondary full" disabled={!!busy} onClick={()=>authenticate('signup')}>{busy==='signup'?'Creating account…':'Create an account'}</button></form><p className="auth-foot">Your preferences stay with your account.</p></section>
  </main><footer className="auth-footer">MADE FOR GOOD FOOD MOMENTS <span>✳</span> POWERED BY GENIE</footer></div>;
}

function ToolMessage({message}) {
  const label = message.name.replaceAll('_', ' ');
  const status = message.phase === 'start' ? 'Running' : message.phase === 'error' ? 'Needs attention' : 'Done';
  return <details className="tool-details"><summary><span className="tool-icon"><Icon name="spark" size={14}/></span><span className="tool-name">{label}</span><span className={'tool-status '+message.phase}>{status}</span><Icon name="chevron" size={15}/></summary><div className="tool-body">{message.arguments && Object.keys(message.arguments).length > 0 && <><span>INPUT</span><pre>{JSON.stringify(message.arguments, null, 2)}</pre></>}{message.message && <p>{message.message}</p>}{!message.message && !Object.keys(message.arguments || {}).length && <p>No additional details.</p>}</div></details>;
}

function Chat({messages, busy, onSend}) {
  const [text,setText]=useState(''); const conversationRef=useRef(null);
  useEffect(()=>{if(conversationRef.current)conversationRef.current.scrollTop=conversationRef.current.scrollHeight;},[messages,busy]);
  function submit(e) {e.preventDefault(); const value=text.trim(); if (!value || busy) return; setText(''); onSend(value);}
  return <section className="chat-panel" aria-labelledby="chat-title"><div className="chat-header"><div className="assistant-avatar"><Icon name="spark" size={21}/></div><div><div className="chat-heading"><h2 id="chat-title">Genie</h2><span className="online-dot"/></div><p>Your food-finding companion</p></div><div className="chat-header-badge"><Icon name="spark" size={13}/> HERE TO HELP</div><a className="mobile-cart-link" href="#cart-title"><Icon name="bag" size={15}/> View cart</a></div>
    <div className="conversation" ref={conversationRef} aria-live="polite" aria-relevant="additions text"><div className="conversation-date">YOUR CONVERSATION</div>{messages.map(message => message.role==='tool' ? <ToolMessage key={message.id} message={message}/> : <div key={message.id} className={'message-row '+message.role}><div className="message-avatar">{message.role==='assistant'?<Icon name="spark" size={15}/>:<Icon name="user" size={15}/>}</div><div className="message-content"><span className="message-label">{message.role==='assistant'?'GENIE':'YOU'}</span><div className="message-bubble">{message.text}</div></div></div>)}{busy && <div className="typing" role="status"><span/><span/><span/><span className="sr-only">Genie is working</span></div>}</div>
    <div className="composer-area"><form className="composer" onSubmit={submit}><label className="sr-only" htmlFor="genie-message">Message Genie</label><input id="genie-message" maxLength={2000} value={text} onChange={e=>setText(e.target.value)} placeholder="Ask me anything about food…"/><button aria-label="Send message" className="send-button" disabled={busy||!text.trim()}><Icon name="send" size={19}/></button></form><p><Icon name="spark" size={13}/> Try “something spicy under ₹300” or “make it two”</p></div>
  </section>;
}

function Cart({cart, profile, loading, busy, error, onQuantity, onPreview, previewBusy}) {
  const count=cart.items.reduce((sum,item)=>sum+item.qty,0);
  return <aside className="cart-panel" aria-labelledby="cart-title"><div className="cart-top"><div><p className="overline">YOUR ORDER</p><h2 id="cart-title">The cart <span>{count}</span></h2></div><div className="cart-icon"><Icon name="bag" size={21}/></div></div>
    <p className="cart-subtitle">A little closer to something delicious.</p><div className="cart-divider"/>
    <Alert message={error}/>{loading ? <div className="cart-empty" role="status">Loading your cart…</div> : cart.items.length===0 ? <div className="cart-empty"><div className="empty-icon"><Icon name="bag" size={26}/></div><h3>Your cart is taking a breather</h3><p>Ask Genie for a recommendation or browse restaurants to get started.</p></div> : <div className="cart-items">{cart.items.map(item=><div className="cart-item" key={item.dish_id}><div className="dish-mark" aria-hidden="true">✳</div><div className="cart-item-content"><div className="item-heading"><h3>{item.name}</h3><strong>{formatPrice(item.price*item.qty)}</strong></div><p>{item.restaurant}</p><div className="item-bottom"><span>{formatPrice(item.price)} each</span><div className="stepper" aria-label={`Quantity for ${item.name}`}><button aria-label={`Remove one ${item.name}`} disabled={busy} onClick={()=>onQuantity(item,item.qty-1)}><Icon name="minus" size={13}/></button><span aria-live="polite">{item.qty}</span><button aria-label={`Add one ${item.name}`} disabled={busy||item.qty>=20} onClick={()=>onQuantity(item,item.qty+1)}><Icon name="plus" size={13}/></button></div></div></div></div>)}</div>}
    <div className="cart-summary"><div className="preference-note"><span className="preference-icon">◉</span><span><b>Your preferences</b><br/>{profile.diet}{profile.allergens.length ? ` · Avoiding ${profile.allergens.join(', ')}` : ' · No allergens listed'}</span></div><div className="total-line"><span>Subtotal</span><strong>{formatPrice(cart.total)}</strong></div><p className="total-caption">Based on the items currently in your cart.</p><button className="button primary full checkout" disabled={!cart.items.length||loading||busy||previewBusy} onClick={onPreview}>{previewBusy?'Preparing preview…':'Review your order'}<Icon name="arrow"/></button><p className="safe-note">You’ll review everything before placing an order.</p></div>
  </aside>;
}

function Preview({preview, stage, busy, error, onApprove, onCancel}) {
  const dialogRef=useRef(null), previousFocus=useRef(null);
  useEffect(()=>{previousFocus.current=document.activeElement;dialogRef.current?.focus();return()=>previousFocus.current?.focus();},[]);
  useEffect(()=>{function key(e){if(e.key==='Escape'&&!busy)onCancel();if(e.key==='Tab'&&dialogRef.current){const controls=[...dialogRef.current.querySelectorAll('button:not(:disabled),input:not(:disabled),select:not(:disabled),[tabindex="0"]')];if(!controls.length){e.preventDefault();dialogRef.current.focus();return;}const first=controls[0],last=controls.at(-1);if(e.shiftKey&&(document.activeElement===first||!dialogRef.current.contains(document.activeElement))){e.preventDefault();last.focus()}else if(!e.shiftKey&&(document.activeElement===last||!dialogRef.current.contains(document.activeElement))){e.preventDefault();first.focus()}}}document.addEventListener('keydown',key);return()=>document.removeEventListener('keydown',key);},[busy,onCancel]);
  return <div className="modal-backdrop"><section className="review-modal" role="dialog" aria-modal="true" aria-labelledby="review-title" tabIndex={-1} ref={dialogRef}><div className="modal-top"><div className="review-icon"><Icon name="bag" size={21}/></div><button className="close-button" aria-label="Cancel order review" disabled={busy} onClick={onCancel}>×</button></div><p className="overline">ONE LAST LOOK</p><h2 id="review-title">{stage==='high'?'One more confirmation':'Review your order'}</h2><p className="muted">{stage==='high'?'Your order is over ₹2,000. Please confirm the higher total separately.':'Make sure everything looks good before placing your order.'}</p><div className="review-items">{preview.items.map(item=><div key={item.dish_id}><span><b>{item.qty} ×</b> {item.name}<small>{item.restaurant}</small></span><strong>{formatPrice(item.price*item.qty)}</strong></div>)}</div><div className="review-total"><span>Order total</span><strong>{formatPrice(preview.total)}</strong></div>{stage==='high'&&<div className="high-warning"><b>Additional confirmation required</b><br/>This is a separate approval for an order above ₹2,000.</div>}<Alert message={error}/><button className="button primary full" disabled={busy} onClick={onApprove}>{busy?'Processing…':stage==='high'?'Confirm higher total':'Yes, place order'}<Icon name="arrow"/></button><button className="button secondary full" disabled={busy} onClick={onCancel}>Not yet</button><p className="safe-note">Your order is only placed after you confirm.</p></section></div>;
}

function Preferences({profile, onSaved}) {
  const [draft,setDraft]=useState(profile), [allergens,setAllergens]=useState(profile.allergens.join(', ')), [busy,setBusy]=useState(false), [error,setError]=useState(''), [saved,setSaved]=useState(false);
  useEffect(()=>{setDraft(profile);setAllergens(profile.allergens.join(', '));},[profile]);
  async function save(e) {e.preventDefault();setBusy(true);setError('');setSaved(false);try {const result=await request('/api/me',{method:'PUT',body:JSON.stringify({...draft,allergens:allergens.split(',').map(x=>x.trim()).filter(Boolean),budget:Number(draft.budget),latitude:draft.latitude==null||draft.latitude===''?null:Number(draft.latitude),longitude:draft.longitude==null||draft.longitude===''?null:Number(draft.longitude)})});onSaved(result.profile);setSaved(true);}catch(err){setError(err.message);}finally{setBusy(false);}}
  return <details className="settings-card"><summary><span><Icon name="user"/> Your preferences</span><Icon name="chevron"/></summary><form onSubmit={save}><p>Genie uses these to help keep your choices suitable.</p><div className="form-grid"><label>City<input value={draft.city} required onChange={e=>setDraft({...draft,city:e.target.value})}/></label><label>Address<input value={draft.address} onChange={e=>setDraft({...draft,address:e.target.value})}/></label><label>Diet<select value={draft.diet} onChange={e=>setDraft({...draft,diet:e.target.value})}>{['veg','jain','eggetarian','nonveg'].map(x=><option key={x} value={x}>{x}</option>)}</select></label><label>Allergens <small>(comma separated)</small><input value={allergens} onChange={e=>setAllergens(e.target.value)} placeholder="e.g. peanuts, dairy"/></label><label>Default budget (₹)<input type="number" min="0" max="100000" value={draft.budget} onChange={e=>setDraft({...draft,budget:e.target.value})}/></label><label>Latitude<input type="number" step="any" min="-90" max="90" value={draft.latitude??''} onChange={e=>setDraft({...draft,latitude:e.target.value})}/></label><label>Longitude<input type="number" step="any" min="-180" max="180" value={draft.longitude??''} onChange={e=>setDraft({...draft,longitude:e.target.value})}/></label></div><p className="helper">Coordinates are needed for delivery-time estimates.</p><Alert message={error}/>{saved&&<p role="status" className="success-text">Preferences saved.</p>}<button className="button secondary" disabled={busy}>{busy?'Saving…':'Save preferences'}</button></form></details>;
}

function Browse({onCartChange}) {
  const [filters,setFilters]=useState({cuisine:'',max_price:'',min_rating:'',max_eta:''}), [results,setResults]=useState(null), [menu,setMenu]=useState(null), [busy,setBusy]=useState(''), [error,setError]=useState('');
  async function search(e) {e.preventDefault();setBusy('search');setError('');setMenu(null);try {const params=new URLSearchParams(Object.entries(filters).filter(([,v])=>v!==''));setResults(await request('/api/restaurants?'+params));}catch(err){setError(err.message)}finally{setBusy('')}}
  async function openMenu(r) {setBusy(r.id);setError('');try {setMenu(await request('/api/restaurants/'+r.id+'/menu'))}catch(err){setError(err.message)}finally{setBusy('')}}
  async function add(d) {setBusy(d.id);setError('');try {onCartChange(await request('/api/cart',{method:'POST',body:JSON.stringify({restaurant_id:menu.id,dish_id:d.id,qty:1})}));}catch(err){setError(err.message)}finally{setBusy('')}}
  return <details className="settings-card"><summary><span><Icon name="sliders"/> Browse restaurants</span><Icon name="chevron"/></summary><div className="browse-content"><p>Prefer to explore? Filter restaurants and add from their menus.</p><form onSubmit={search}><div className="form-grid">{[['cuisine','Cuisine','text'],['max_price','Maximum price (₹)','number'],['min_rating','Minimum rating','number'],['max_eta','Maximum ETA (min)','number']].map(([key,label,type])=><label key={key}>{label}<input type={type} min={type==='number'?0:undefined} step={key==='min_rating'?'0.1':undefined} value={filters[key]} onChange={e=>setFilters({...filters,[key]:e.target.value})}/></label>)}</div><button className="button secondary" disabled={!!busy}>{busy==='search'?'Searching…':'Search restaurants'}</button></form><Alert message={error}/>{results?.length===0&&<p role="status">No matches yet. Try a different filter.</p>}{results?.map(r=><div className="browse-row" key={r.id}><div><b>{r.name}</b><small>{r.cuisine} · ★ {r.rating} · {r.is_open?'Open':'Closed'}{r.eta!=null?` · ${r.eta} min`:''}</small></div><button className="button text-button" disabled={!!busy} onClick={()=>openMenu(r)}>{busy===r.id?'Loading…':'View menu'}</button></div>)}{menu&&<div className="menu-list"><h3>{menu.name} menu</h3>{menu.dishes.map(d=><div className="browse-row" key={d.id}><div><b>{d.name}</b><small>{d.veg_type} · {formatPrice(d.price)}{d.eta!=null?` · ${d.eta} min`:''}</small></div><button className="button text-button" disabled={!d.eligible||!!busy} onClick={()=>add(d)}>{busy===d.id?'Adding…':d.eligible?'Add':'Unavailable'}</button></div>)}</div>}</div></details>;
}

function App() {
  const [user,setUser]=useState(null), [loading,setLoading]=useState(!!localStorage.token), [cart,setCart]=useState({items:[],total:0});
  const [messages,setMessages]=useState([{id:0,role:'assistant',text:'Hi! I’m Genie, your food-finding companion. What are you in the mood for today?'}]);
  const [chatBusy,setChatBusy]=useState(false), [cartBusy,setCartBusy]=useState(false), [cartError,setCartError]=useState('');
  const [preview,setPreview]=useState(null), [stage,setStage]=useState(''), [reviewBusy,setReviewBusy]=useState(false), [reviewError,setReviewError]=useState('');
  const nextId=useRef(1), chatAbort=useRef(null);
  const append=(role,text,extra={})=>{const id=nextId.current++;setMessages(items=>[...items,{id,role,text,...extra}]);return id;};
  async function load() {const [u,c]=await Promise.all([request('/api/me'),request('/api/cart')]);setUser(u);setCart(c);}
  useEffect(()=>{if(localStorage.token)load().catch(()=>{localStorage.removeItem('token');}).finally(()=>setLoading(false));},[]);
  function cartChanged(value){setCart(value);setPreview(null);setStage('');setReviewError('');}
  async function send(message) {
    const controller=new AbortController();chatAbort.current=controller;setChatBusy(true);append('user',message);let assistantId=null;
    try {
      const response=await fetch(API+'/api/genie/chat',{method:'POST',signal:controller.signal,headers:{'Content-Type':'application/json',Authorization:'Bearer '+localStorage.token},body:JSON.stringify({message})});
      if(!response.ok||!response.body)throw new Error('Could not start the conversation. Please try again.');
      const reader=response.body.getReader(),decoder=new TextDecoder();let buffer='';
      while(true){const {value,done}=await reader.read();buffer+=decoder.decode(value||new Uint8Array(),{stream:!done});const parsed=splitEvents(buffer);buffer=parsed.remainder;
        for(const block of parsed.blocks){const {kind,data}=parseEventBlock(block);if(!kind)continue;
          if(kind==='text'){if(assistantId===null)assistantId=append('assistant',data.text);else {const id=assistantId;setMessages(items=>items.map(item=>item.id===id?{...item,text:item.text+data.text}:item));}}
          if(kind==='tool'){assistantId=null;append('tool','',{name:data.name||'tool',phase:data.phase,arguments:data.arguments,message:data.message});}
          if(kind==='cart')cartChanged(data);
          if(kind==='error'){assistantId=null;append('assistant',data.message||'Something went wrong. Please try again.');}
        }
        if(done)break;
      }
    }catch(err){if(err.name!=='AbortError')append('assistant',err.message||'Could not connect. Please try again.');}finally{if(chatAbort.current===controller){chatAbort.current=null;setChatBusy(false);}}
  }
  async function quantity(item,qty){setCartBusy(true);setCartError('');try{cartChanged(await request('/api/cart/'+item.dish_id,{method:'PUT',body:JSON.stringify({qty})}));}catch(err){setCartError(err.message)}finally{setCartBusy(false)}}
  async function startPreview(){setReviewBusy(true);setCartError('');try{setPreview(await request('/api/genie/preview',{method:'POST'}));setStage('approve');setReviewError('');}catch(err){setCartError(err.message)}finally{setReviewBusy(false)}}
  async function approve(){setReviewBusy(true);setReviewError('');try{const result=await request('/api/genie/approve',{method:'POST',body:JSON.stringify({action:stage==='high'?'confirm_high':'yes'})});if(result.status==='confirm_high_total'){setStage('high');return}if(result.status==='placed'){cartChanged({items:[],total:0});append('assistant',`Your order is placed! Order ID: ${result.order.order_id}`)}else{setReviewError('The order was not placed. Please review your cart again.')}}catch(err){setReviewError(err.message)}finally{setReviewBusy(false)}}
  async function cancelReview(){if(reviewBusy)return;setReviewBusy(true);try{await request('/api/genie/approve',{method:'POST',body:JSON.stringify({action:'cancel'})});}catch(err){setCartError('Could not cancel the review on the server. Preview your cart again before ordering.');}finally{setPreview(null);setStage('');setReviewError('');setReviewBusy(false)}}
  function signOut(){chatAbort.current?.abort();chatAbort.current=null;setChatBusy(false);localStorage.removeItem('token');setUser(null);setCart({items:[],total:0});setPreview(null);setMessages([{id:0,role:'assistant',text:'Hi! I’m Genie, your food-finding companion. What are you in the mood for today?'}]);}
  if(loading)return <div className="loading-screen" role="status"><Brand/><p>Getting your table ready…</p></div>;
  if(!user)return <Auth onAuthenticated={load}/>;
  return <div className="app-shell"><header className="topbar"><Brand/><div className="topbar-right"><span className="location-pill"><span className="location-pin">●</span> {user.profile.city}</span><button className="signout" onClick={signOut}>Sign out <Icon name="arrow" size={15}/></button></div></header><main className="workspace"><div className="welcome"><div><div className="eyebrow"><span className="dot"/> YOUR TABLE IS READY</div><h1>What are we craving <em>today?</em></h1><p>A little help finding your next favourite meal.</p></div><div className="welcome-side"><Icon name="clock" size={15}/> MADE FOR YOUR MOMENT</div></div><div className="layout"><div className="main-column"><Chat messages={messages} busy={chatBusy} onSend={send}/><div className="below-chat"><Preferences profile={user.profile} onSaved={p=>{setUser({...user,profile:p});setPreview(null);}}/><Browse onCartChange={cartChanged}/></div></div><Cart cart={cart} profile={user.profile} loading={false} busy={cartBusy||chatBusy} error={cartError} onQuantity={quantity} onPreview={startPreview} previewBusy={reviewBusy}/></div><footer className="workspace-footer"><span>GOOD FOOD IS ALWAYS A GOOD IDEA</span><span>MADE WITH ✳ BY TWIGGY GENIE</span></footer></main>{preview&&<Preview preview={preview} stage={stage} busy={reviewBusy} error={reviewError} onApprove={approve} onCancel={cancelReview}/>}</div>;
}
createRoot(document.getElementById('root')).render(<App/>);
