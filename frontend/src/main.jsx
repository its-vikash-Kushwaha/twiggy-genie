import React, {useEffect, useRef, useState} from 'react';
import {createRoot} from 'react-dom/client';
import {parseEventBlock, splitEvents, formatPrice, restaurantSearchParams, matchesRestaurant, apiBaseUrl, exceedsDefaultBudget, credentialsError, signupProfileError, signupProfilePayload} from './ui-utils.js';
import VoiceControls from './VoiceControls.jsx';
import {GroupOrder, MealSuggestions} from './BonusPanels.jsx';
import './style.css';

const API = apiBaseUrl(import.meta.env.VITE_API_URL, import.meta.env.DEV, window.location.origin);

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
  const [mode, setMode] = useState('login');
  const [profile, setProfile] = useState({city:'', address:'', diet:'', allergens:'', budget:''});
  const [error, setError] = useState(''), [busy, setBusy] = useState('');
  async function authenticate(mode) {
    if (busy) return;
    const validation = credentialsError(email, password) || (mode === 'signup' ? signupProfileError(profile) : '');
    if (validation) {setError(validation); return;}
    setError(''); setBusy(mode);
    let authenticated = false;
    try {
      const body = {email:email.trim(), password};
      if (mode === 'signup') body.profile = signupProfilePayload(profile);
      const result = await request('/api/' + mode, {method: 'POST', body: JSON.stringify(body)});
      authenticated = true; localStorage.token = result.token; setPassword(''); await onAuthenticated();
    } catch (err) {
      if (authenticated) {
        localStorage.removeItem('token');
        setError(mode === 'signup' ? 'Your account was created, but we could not load it. Please sign in.' : 'Signed in, but we could not load your account. Please try again.');
      } else if (mode === 'signup' && err.message === 'Account already exists') {
        setError('An account with this email already exists. Please sign in.');
      } else setError(err.message);
    } finally { setBusy(''); }
  }
  return <div className="auth-shell"><header className="auth-header"><Brand/><span>YOUR PERSONAL FOOD ASSISTANT</span></header><main className="auth-layout">
    <section className="auth-intro"><div className="eyebrow"><span className="dot"/> FOOD, FIGURED OUT</div><h1>Good food.<br/><em>Less searching.</em></h1><p>Tell Genie what you’re craving. We’ll help you find something delicious that fits your preferences.</p><div className="auth-note"><Icon name="spark"/><span>Thoughtful picks, made for you.</span></div></section>
    <section className="auth-card"><div className="auth-icon"><Icon name="spark" size={23}/></div><p className="overline">WELCOME TO TWIGGY GENIE</p><h2>{mode==='signup'?'Create your account.':'Let’s get you in.'}</h2><p className="muted">{mode==='signup'?'Tell us where you are and what works for you.':'Sign in or create an account to start your order.'}</p><form noValidate onSubmit={e => {e.preventDefault(); authenticate(mode);}}><label>Email address<input type="email" autoComplete="email" required placeholder="you@example.com" value={email} onChange={e=>setEmail(e.target.value)}/></label><label>Password<input type="password" autoComplete={mode==='signup'?'new-password':'current-password'} required minLength={8} maxLength={128} placeholder="At least 8 characters" value={password} onChange={e=>setPassword(e.target.value)}/></label>{mode==='signup'&&<fieldset className="signup-preferences"><legend>Your preferences</legend><p>We use your city to find restaurants. You can update these details later.</p><div className="form-grid"><label>City <span aria-hidden="true">*</span><input required autoComplete="address-level2" maxLength={100} placeholder="e.g. Mumbai" value={profile.city} onChange={e=>setProfile({...profile,city:e.target.value})}/></label><label>Delivery address <small>(optional)</small><input autoComplete="street-address" maxLength={500} placeholder="Street and area" value={profile.address} onChange={e=>setProfile({...profile,address:e.target.value})}/></label><label>Diet <span aria-hidden="true">*</span><select required value={profile.diet} onChange={e=>setProfile({...profile,diet:e.target.value})}><option value="">Choose a diet</option><option value="veg">Vegetarian</option><option value="nonveg">Non-vegetarian</option><option value="jain">Jain</option><option value="eggetarian">Eggetarian</option></select></label><label>Default budget (₹) <span aria-hidden="true">*</span><input type="number" required min="0" max="100000" step="any" inputMode="decimal" placeholder="e.g. 500" value={profile.budget} onChange={e=>setProfile({...profile,budget:e.target.value})}/></label></div><label>Allergens <small>(optional, comma separated)</small><input placeholder="e.g. peanuts, dairy" value={profile.allergens} onChange={e=>setProfile({...profile,allergens:e.target.value})}/></label><p className="signup-location-note">Address does not set delivery coordinates automatically. Add coordinates in preferences if you need ETA filtering.</p></fieldset>}<Alert message={error}/><button className="button primary full" disabled={!!busy}>{busy==='signup'?'Creating account…':busy==='login'?'Signing in…':mode==='signup'?'Create account':'Sign in'}<Icon name="arrow"/></button><button type="button" className="button secondary full" disabled={!!busy} onClick={()=>{setMode(mode==='login'?'signup':'login');setError('');}}>{mode==='login'?'Create an account':'Back to sign in'}</button></form><p className="auth-foot">Your preferences stay with your account.</p></section>
  </main><footer className="auth-footer">MADE FOR GOOD FOOD MOMENTS <span>✳</span> POWERED BY GENIE</footer></div>;
}

function ToolMessage({message}) {
  const label = message.name.replaceAll('_', ' ');
  const status = message.phase === 'start' ? 'Running' : message.phase === 'error' ? 'Needs attention' : 'Done';
  return <details className="tool-details"><summary><span className="tool-icon"><Icon name="spark" size={14}/></span><span className="tool-name">{label}</span><span className={'tool-status '+message.phase}>{status}</span><Icon name="chevron" size={15}/></summary><div className="tool-body">{message.arguments && Object.keys(message.arguments).length > 0 && <><span>INPUT</span><pre>{JSON.stringify(message.arguments, null, 2)}</pre></>}{message.message && <p>{message.message}</p>}{!message.message && !Object.keys(message.arguments || {}).length && <p>No additional details.</p>}</div></details>;
}

function Chat({messages, busy, onSend}) {
  const [text,setText]=useState(''); const conversationRef=useRef(null);
  const latestReply = messages.findLast(message => message.role === 'assistant')?.text;
  useEffect(()=>{if(conversationRef.current)conversationRef.current.scrollTop=conversationRef.current.scrollHeight;},[messages,busy]);
  function submit(e) {e.preventDefault(); const value=text.trim(); if (!value || busy) return; setText(''); onSend(value);}
  return <section className="chat-panel" aria-labelledby="chat-title"><div className="chat-header"><div className="assistant-avatar"><Icon name="spark" size={21}/></div><div><div className="chat-heading"><h2 id="chat-title">Genie</h2><span className="online-dot"/></div><p>Your food-finding companion</p></div><div className="chat-header-badge"><Icon name="spark" size={13}/> HERE TO HELP</div><a className="mobile-cart-link" href="#cart-title"><Icon name="bag" size={15}/> View cart</a></div>
    <div className="conversation" ref={conversationRef} aria-live="polite" aria-relevant="additions text"><div className="conversation-date">YOUR CONVERSATION</div>{messages.map(message => message.role==='tool' ? <ToolMessage key={message.id} message={message}/> : <div key={message.id} className={'message-row '+message.role}><div className="message-avatar">{message.role==='assistant'?<Icon name="spark" size={15}/>:<Icon name="user" size={15}/>}</div><div className="message-content"><span className="message-label">{message.role==='assistant'?'GENIE':'YOU'}</span><div className="message-bubble">{message.text}</div></div></div>)}{busy && <div className="typing" role="status"><span/><span/><span/><span className="sr-only">Genie is working</span></div>}</div>
    <div className="composer-area"><form className="composer" onSubmit={submit}><label className="sr-only" htmlFor="genie-message">Message Genie</label><input id="genie-message" maxLength={2000} value={text} onChange={e=>setText(e.target.value)} placeholder="Ask me anything about food…"/><button aria-label="Send message" className="send-button" disabled={busy||!text.trim()}><Icon name="send" size={19}/></button></form><VoiceControls busy={busy} reply={latestReply} onTranscript={value => setText(value.slice(0, 2000))}/><div className="prompt-chips" aria-label="Example requests"><span>TRY ASKING</span>{['Something spicy under ₹300','What’s in my cart?','₹350 ke andar kuch veg dikhao'].map(example=><button key={example} type="button" disabled={busy} onClick={()=>onSend(example)}>{example} <span aria-hidden="true">↗</span></button>)}</div></div>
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

function Preview({preview, stage, budget, busy, error, onApprove, onCancel}) {
  const dialogRef=useRef(null), previousFocus=useRef(null);
  useEffect(()=>{previousFocus.current=document.activeElement;dialogRef.current?.focus();return()=>previousFocus.current?.focus();},[]);
  useEffect(()=>{function key(e){if(e.key==='Escape'&&!busy)onCancel();if(e.key==='Tab'&&dialogRef.current){const controls=[...dialogRef.current.querySelectorAll('button:not(:disabled),input:not(:disabled),select:not(:disabled),[tabindex="0"]')];if(!controls.length){e.preventDefault();dialogRef.current.focus();return;}const first=controls[0],last=controls.at(-1);if(e.shiftKey&&(document.activeElement===first||!dialogRef.current.contains(document.activeElement))){e.preventDefault();last.focus()}else if(!e.shiftKey&&(document.activeElement===last||!dialogRef.current.contains(document.activeElement))){e.preventDefault();first.focus()}}}document.addEventListener('keydown',key);return()=>document.removeEventListener('keydown',key);},[busy,onCancel]);
  return <div className="modal-backdrop"><section className="review-modal" role="dialog" aria-modal="true" aria-labelledby="review-title" tabIndex={-1} ref={dialogRef}><div className="modal-top"><div className="review-icon"><Icon name="bag" size={21}/></div><button className="close-button" aria-label="Cancel order review" disabled={busy} onClick={onCancel}>×</button></div><p className="overline">ONE LAST LOOK</p><h2 id="review-title">{stage==='high'?'One more confirmation':'Review your order'}</h2><p className="muted">{stage==='high'?'Your order is over ₹2,000. Please confirm the higher total separately.':'Make sure everything looks good before placing your order.'}</p><div className="review-items">{preview.items.map(item=><div key={item.dish_id}><span><b>{item.qty} ×</b> {item.name}<small>{item.restaurant}</small></span><strong>{formatPrice(item.price*item.qty)}</strong></div>)}</div><div className="review-total"><span>Order total</span><strong>{formatPrice(preview.total)}</strong></div>{exceedsDefaultBudget(preview.total,budget)&&<div className="high-warning"><b>Above your default budget</b><br/>Your saved budget is {formatPrice(budget)}. Review the total before deciding.</div>}{stage==='high'&&<div className="high-warning"><b>Additional confirmation required</b><br/>This is a separate approval for an order above ₹2,000.</div>}<Alert message={error}/><button className="button primary full" disabled={busy} onClick={onApprove}>{busy?'Processing…':stage==='high'?'Confirm higher total':'Yes, place order'}<Icon name="arrow"/></button><button className="button secondary full" disabled={busy} onClick={onCancel}>Not yet</button><p className="safe-note">Your order is only placed after you confirm.</p></section></div>;
}

function Preferences({profile, onSaved}) {
  const [draft,setDraft]=useState(profile), [allergens,setAllergens]=useState(profile.allergens.join(', ')), [busy,setBusy]=useState(false), [error,setError]=useState(''), [saved,setSaved]=useState(false);
  useEffect(()=>{setDraft(profile);setAllergens(profile.allergens.join(', '));},[profile]);
  async function save(e) {e.preventDefault();setBusy(true);setError('');setSaved(false);try {const result=await request('/api/me',{method:'PUT',body:JSON.stringify({...draft,allergens:allergens.split(',').map(x=>x.trim()).filter(Boolean),budget:Number(draft.budget),latitude:draft.latitude==null||draft.latitude===''?null:Number(draft.latitude),longitude:draft.longitude==null||draft.longitude===''?null:Number(draft.longitude)})});onSaved(result.profile);setSaved(true);}catch(err){setError(err.message);}finally{setBusy(false);}}
  return <details className="settings-card"><summary><span><Icon name="user"/> Your preferences</span><Icon name="chevron"/></summary><form onSubmit={save}><p>Genie uses these to help keep your choices suitable.</p><div className="form-grid"><label>City<input value={draft.city} required onChange={e=>setDraft({...draft,city:e.target.value})}/></label><label>Address<input value={draft.address} onChange={e=>setDraft({...draft,address:e.target.value})}/></label><label>Diet<select value={draft.diet} onChange={e=>setDraft({...draft,diet:e.target.value})}>{['veg','jain','eggetarian','nonveg'].map(x=><option key={x} value={x}>{x}</option>)}</select></label><label>Allergens <small>(comma separated)</small><input value={allergens} onChange={e=>setAllergens(e.target.value)} placeholder="e.g. peanuts, dairy"/></label><label>Default budget (₹)<input type="number" min="0" max="100000" value={draft.budget} onChange={e=>setDraft({...draft,budget:e.target.value})}/></label><label>Latitude<input type="number" step="any" min="-90" max="90" value={draft.latitude??''} onChange={e=>setDraft({...draft,latitude:e.target.value})}/></label><label>Longitude<input type="number" step="any" min="-180" max="180" value={draft.longitude??''} onChange={e=>setDraft({...draft,longitude:e.target.value})}/></label></div><p className="helper">Coordinates are needed for delivery-time estimates.</p><Alert message={error}/>{saved&&<p role="status" className="success-text">Preferences saved.</p>}<button className="button secondary" disabled={busy}>{busy?'Saving…':'Save preferences'}</button></form></details>;
}

function Browse({onCartChange, city}) {
  const [filters,setFilters]=useState({cuisine:'',max_price:'',min_rating:'',max_eta:'',veg:false});
  const [results,setResults]=useState(null), [menu,setMenu]=useState(null), [busy,setBusy]=useState(''), [error,setError]=useState('');
  const [query,setQuery]=useState(''), [menuQuery,setMenuQuery]=useState(''), [added,setAdded]=useState('');
  const searchVersion=useRef(0), menuHeading=useRef(null);
  async function search(e) {
    const version=++searchVersion.current;
    e?.preventDefault();setBusy('search');setError('');setMenu(null);setResults(null);setAdded('');
    try {
      const params=restaurantSearchParams(filters);
      const found=await request('/api/restaurants?'+params);
      if(version===searchVersion.current)setResults(found);
    } catch(err){if(version===searchVersion.current)setError(err.message)} finally{if(version===searchVersion.current)setBusy('')}
  }
  useEffect(()=>{search();},[city]);
  useEffect(()=>{if(menu)menuHeading.current?.focus({preventScroll:true});},[menu]);
  async function openMenu(r) {setBusy(r.id);setError('');setMenuQuery('');setAdded('');try {setMenu(await request('/api/restaurants/'+r.id+'/menu'))}catch(err){setError(err.message)}finally{setBusy('')}}
  async function add(d) {setBusy(d.id);setError('');setAdded('');try {onCartChange(await request('/api/cart',{method:'POST',body:JSON.stringify({restaurant_id:menu.id,dish_id:d.id,qty:1})}));setAdded(`${d.name} added to your cart.`);}catch(err){setError(err.message)}finally{setBusy('')}}
  const matching=(results||[]).filter(r=>matchesRestaurant(r,query));
  const dishes=(menu?.dishes||[]).filter(d=>d.name.toLowerCase().includes(menuQuery.trim().toLowerCase()));
  return <section className="discovery-panel" aria-labelledby="discover-title"><div className="discovery-heading"><div><p className="overline">SOMETHING FOR EVERY CRAVING</p><h2 id="discover-title">Explore restaurants</h2><p>Find a favourite in {city}, or let Genie help you decide.</p></div><span className="discover-stamp" aria-hidden="true">✳</span></div>
    <form className="discovery-filters" onSubmit={search}><div className="search-line"><label className="search-label"><span>Search these results</span><input value={query} onChange={e=>setQuery(e.target.value)} placeholder="Restaurant or cuisine"/></label><button className="button primary" disabled={!!busy}>{busy==='search'?'Searching…':'Apply filters'}<Icon name="arrow" size={16}/></button></div><details className="filter-disclosure"><summary><Icon name="sliders" size={15}/> More filters <Icon name="chevron" size={14}/></summary><div className="filter-grid"><label>Cuisine<input value={filters.cuisine} onChange={e=>setFilters({...filters,cuisine:e.target.value})} placeholder="e.g. South Indian"/></label><label>Max dish price (₹)<input type="number" min="0" value={filters.max_price} onChange={e=>setFilters({...filters,max_price:e.target.value})} placeholder="Any price"/></label><label>Minimum rating<input type="number" min="0" max="5" step="0.1" value={filters.min_rating} onChange={e=>setFilters({...filters,min_rating:e.target.value})} placeholder="0–5"/></label><label>Max ETA (min)<input type="number" min="0" value={filters.max_eta} onChange={e=>setFilters({...filters,max_eta:e.target.value})} placeholder="Any time"/></label><label className="check-label"><input type="checkbox" checked={filters.veg} onChange={e=>setFilters({...filters,veg:e.target.checked})}/> Vegetarian dishes only</label></div><p className="filter-help">Delivery estimates require coordinates in your preferences. Filters apply to eligible dishes.</p></details></form>
    <Alert message={error}/>{added&&<p role="status" className="added-notice"><Icon name="check" size={15}/> {added}</p>}
    {!menu&&<><div className="result-heading"><h3>Restaurants in {city}</h3>{results&&<span>{matching.length} {matching.length===1?'place':'places'}</span>}</div>{busy==='search'?<div className="discovery-empty" role="status">Finding restaurants…</div>:!results?<div className="discovery-empty">Search to explore restaurants.</div>:matching.length===0?<div className="discovery-empty" role="status"><b>No restaurants found</b><p>Try another search or adjust your filters.</p></div>:<div className="restaurant-grid">{matching.map(r=><article className="restaurant-card" key={r.id}><div className="restaurant-art"><span aria-hidden="true">✳</span><span className={'restaurant-state '+(r.is_open?'open':'closed')}>{r.is_open?'OPEN':'CLOSED'}</span><span className="restaurant-art-label">{r.cuisine}</span></div><div className="restaurant-body"><div className="restaurant-name"><h3>{r.name}</h3><span className="rating">★ {r.rating}</span></div><p>{r.cuisine} · {r.city}</p><div className="restaurant-meta"><span><Icon name="clock" size={14}/> {r.eta!=null?`${r.eta} min`:'ETA unavailable'}</span><button type="button" className="button text-button" disabled={!!busy} onClick={()=>openMenu(r)} aria-label={`View menu for ${r.name}`}>{busy===r.id?'Loading…':'View menu'} <Icon name="arrow" size={14}/></button></div></div></article>)}</div>}</>}
    {menu&&<div className="menu-view"><button className="back-link" type="button" onClick={()=>{setMenu(null);setError('');setAdded('')}}>← Back to restaurants</button><div className="menu-header"><div><p className="overline">EXPLORE THE MENU</p><h3 tabIndex={-1} ref={menuHeading}>{menu.name}</h3><p>{menu.cuisine} · ★ {menu.rating} · {menu.is_open?'Open':'Closed'}</p></div><span className="menu-count">{dishes.length} dishes</span></div><label className="menu-search"><span>Find a dish</span><input value={menuQuery} onChange={e=>setMenuQuery(e.target.value)} placeholder="Search this menu"/></label>{dishes.length===0?<div className="discovery-empty">No dishes match that search.</div>:<div className="dish-grid">{dishes.map(d=><article className="dish-card" key={d.id}><div className="dish-card-top"><span className={'diet-badge '+(d.veg_type==='veg'?'is-veg':'')}>{d.veg_type}</span>{d.jain_friendly&&<span className="jain-badge">Jain friendly</span>}</div><h4>{d.name}</h4><div className="dish-facts"><span>★ {d.rating}</span><span>Spice {d.spice_level}/5</span><span>{d.eta!=null?`${d.eta} min ETA`:`${d.prep_minutes} min prep`}</span></div><p className="allergen-info">{d.allergens.length?`Allergens: ${d.allergens.join(', ')}`:'No allergens listed in menu'}</p><div className="dish-card-bottom"><strong>{formatPrice(d.price)}</strong><button type="button" className="button text-button" disabled={!d.eligible||!!busy} onClick={()=>add(d)} aria-label={d.eligible?`Add ${d.name} to cart`:`${d.name} unavailable`}>{busy===d.id?'Adding…':d.eligible?'Add +':'Unavailable'}</button></div>{!d.eligible&&<p className="unavailable-note">Unavailable or outside your saved preferences</p>}</article>)}</div>}</div>}
  </section>;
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
      const reader=response.body.getReader(),decoder=new TextDecoder();let buffer='', completed=false;
      while(true){const {value,done}=await reader.read();buffer+=decoder.decode(value||new Uint8Array(),{stream:!done});const parsed=splitEvents(buffer);buffer=parsed.remainder;
        for(const block of parsed.blocks){const {kind,data}=parseEventBlock(block);if(!kind)continue;
          if(kind==='text'){if(assistantId===null)assistantId=append('assistant',data.text);else {const id=assistantId;setMessages(items=>items.map(item=>item.id===id?{...item,text:item.text+data.text}:item));}}
          if(kind==='tool'){assistantId=null;append('tool','',{name:data.name||'tool',phase:data.phase,arguments:data.arguments,message:data.message});}
          if(kind==='cart')cartChanged(data);
          if(kind==='error'){completed=true;assistantId=null;append('assistant',data.message||'Something went wrong. Please try again.');}
          if(kind==='done')completed=true;
        }
        if(done){if(!completed)append('assistant','The response was interrupted. Please try again.');break;}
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
  return <div className="app-shell"><header className="topbar"><Brand/><div className="topbar-right"><span className="location-pill"><span className="location-pin">●</span> {user.profile.city}</span><button className="signout" onClick={signOut}>Sign out <Icon name="arrow" size={15}/></button></div></header><main className="workspace"><div className="welcome"><div><div className="eyebrow"><span className="dot"/> YOUR TABLE IS READY</div><h1>What are we craving <em>today?</em></h1><p>A little help finding your next favourite meal.</p></div><div className="welcome-side"><Icon name="clock" size={15}/> MADE FOR YOUR MOMENT</div></div><div className="layout"><div className="main-column"><Chat messages={messages} busy={chatBusy} onSend={send}/><div className="below-chat"><Preferences profile={user.profile} onSaved={p=>{setUser({...user,profile:p});setPreview(null);}}/></div><MealSuggestions key={JSON.stringify(user.profile)} request={request} onCartChange={cartChanged} blocked={cartBusy||chatBusy||reviewBusy}/><GroupOrder request={request} onCartChange={cartChanged} blocked={cartBusy||chatBusy||reviewBusy}/><Browse key={JSON.stringify(user.profile)} onCartChange={cartChanged} city={user.profile.city}/></div><Cart cart={cart} profile={user.profile} loading={false} busy={cartBusy||chatBusy} error={cartError} onQuantity={quantity} onPreview={startPreview} previewBusy={reviewBusy}/></div><footer className="workspace-footer"><span>GOOD FOOD IS ALWAYS A GOOD IDEA</span><span>MADE WITH ✳ BY TWIGGY GENIE</span></footer></main>{preview&&<Preview preview={preview} stage={stage} budget={user.profile.budget} busy={reviewBusy} error={reviewError} onApprove={approve} onCancel={cancelReview}/>}</div>;
}
createRoot(document.getElementById('root')).render(<App/>);
