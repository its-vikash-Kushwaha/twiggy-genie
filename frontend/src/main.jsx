import React, {useEffect, useLayoutEffect, useRef, useState} from 'react';
import {createRoot} from 'react-dom/client';
import {parseEventBlock, splitEvents, formatPrice, restaurantSearchParams, matchesRestaurant, apiBaseUrl, exceedsDefaultBudget, credentialsError, signupProfileError, signupProfilePayload} from './ui-utils.js';
import VoiceControls from './VoiceControls.jsx';
import ChatChoices from './ChatChoices.jsx';
import {GroupOrder, MealSuggestions} from './BonusPanels.jsx';
import './style.css';
import './workspace.css';
import cuisineAtlas from './assets/cuisine-atlas.webp';
import specialtyAtlas from './assets/specialty-atlas.webp';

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
  pin: 'M20 10c0 5-8 11-8 11S4 15 4 10a8 8 0 1 1 16 0zm-5 0a3 3 0 1 0-6 0 3 3 0 0 0 6 0z',
  fork: 'M4 3v6c0 2 1 3 3 3s3-1 3-3V3M7 3v18m12 0V3c-3 2-4 5-4 9h4',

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

function Chat({messages, busy, onSend, selection, selecting, selectionError, onSelect, cart, cartError, reviewBusy, onReview}) {
  const [text,setText]=useState('');
  const [awayFromLatest, setAwayFromLatest] = useState(false);
  const conversationRef = useRef(null);
  const latestMessage = messages.at(-1);
  const latestText = messages.findLast(message => message.role === 'assistant')?.text;
  const latestReply = latestMessage?.role === 'choices'
    ? [latestText, ...latestMessage.options.map(dish =>
      `${dish.name} at ${dish.restaurant}, ${formatPrice(dish.price)} each.`)].join(' ')
    : latestText;
  const followConversation = useRef(true);

  useLayoutEffect(() => {
    const log = conversationRef.current;
    if (log && followConversation.current) log.scrollTop = log.scrollHeight;
  }, [messages, busy]);

  function trackPosition(event) {
    const log = event.currentTarget;
    const nearBottom = log.scrollHeight - log.scrollTop - log.clientHeight < 32;
    followConversation.current = nearBottom;
    setAwayFromLatest(!nearBottom);
  }

  function jumpToLatest() {
    const log = conversationRef.current;
    followConversation.current = true;
    log.scrollTop = log.scrollHeight;
    log.focus({preventScroll: true});
    setAwayFromLatest(false);
  }

  function sendFromChat(value) {
    followConversation.current = true;
    setAwayFromLatest(false);
    onSend(value);
  }
  function submit(e) {e.preventDefault(); const value=text.trim(); if (!value || busy) return; setText(''); sendFromChat(value);}
  return <section className="chat-panel" aria-labelledby="chat-title">
    <div className="chat-header">
      <div className="assistant-avatar"><Icon name="spark" size={22}/></div>
      <div><h2 id="chat-title" tabIndex={-1}>Ask Genie</h2><p>Find dishes that fit your preferences</p></div>
    </div>
    <div className="conversation-shell">
      <div className="conversation" ref={conversationRef} role="log" aria-label="Genie conversation"
        tabIndex={0} onScroll={trackPosition}>
        {messages.map(message => message.role==='tool' ? <ToolMessage key={message.id} message={message}/> :
          message.role==='choices' ? <ChatChoices key={message.id} selection={message}
            active={selection===message.selection_id} busy={selecting || busy || reviewBusy}
            error={selectionError} onSelect={(id, dish) => {
              followConversation.current = true;
              setAwayFromLatest(false);
              onSelect(id, dish);
            }}/> :
          <div key={message.id} className={'message-row '+message.role}>
            <div className="message-avatar"><Icon name={message.role==='assistant'?'spark':'user'} size={15}/></div>
            <div className="message-content">
              <span className="message-label">{message.role==='assistant'?'Genie':'You'}</span>
              <div className="message-bubble">{message.text}</div>
            </div>
          </div>)}
        {busy && <div className="typing" role="status"><span/><span/><span/><span className="sr-only">Genie is working</span></div>}
      </div>
      {awayFromLatest && <button type="button" className="jump-to-latest" onClick={jumpToLatest}>
        Jump to latest <Icon name="chevron" size={15}/>
      </button>}
    </div>
    {cart.items.length>0 && <div className="chat-cart-bar">
      <span><Icon name="bag" size={17}/> Cart <strong>{formatPrice(cart.total)}</strong></span>
      <button type="button" className="button secondary" disabled={busy || selecting || reviewBusy} onClick={onReview}>Review order</button>
      <Alert message={cartError}/>
    </div>}
    <div className="composer-area"><form className="composer" onSubmit={submit}><label className="sr-only" htmlFor="genie-message">Message Genie</label><input id="genie-message" maxLength={2000} value={text} onChange={e=>setText(e.target.value)} placeholder="Ask Genie about a dish…"/><button aria-label="Send message" className="send-button" disabled={busy||!text.trim()}><Icon name="send" size={19}/></button></form><VoiceControls busy={busy} reply={latestReply} onTranscript={value => setText(value.slice(0, 2000))}/><div className="prompt-chips" aria-label="Example requests">{['Suggest dishes', 'Vegetarian lunch under ₹300', cart.items.length ? 'Make it two' : 'A dessert under ₹150'].map(example=><button key={example} type="button" disabled={busy} onClick={()=>sendFromChat(example)}>{example} <span aria-hidden="true">↗</span></button>)}</div></div>
  </section>;
}

function Cart({cart, profile, loading, busy, error, onQuantity, onPreview, previewBusy}) {
  const count=cart.items.reduce((sum,item)=>sum+item.qty,0);
  return <aside className="cart-panel" aria-labelledby="cart-title"><div className="cart-top"><h2 id="cart-title" tabIndex={-1}>Your cart <span>{count}</span></h2><div className="cart-icon"><Icon name="bag" size={21}/></div></div>
    <div className="cart-divider"/>
    <Alert message={error}/>{loading ? <div className="cart-empty" role="status">Loading your cart…</div> : cart.items.length===0 ? <div className="cart-empty"><div className="empty-icon"><Icon name="bag" size={26}/></div><h3>Your cart is empty</h3><p>Ask Genie for a recommendation or browse restaurants to get started.</p></div> : <div className="cart-items">{cart.items.map(item=><div className="cart-item" key={item.dish_id}><div className="dish-mark"><Icon name="fork" size={17}/></div><div className="cart-item-content"><div className="item-heading"><h3>{item.name}</h3><strong>{formatPrice(item.price*item.qty)}</strong></div><p>{item.restaurant}</p><div className="item-bottom"><span>{formatPrice(item.price)} each</span><div className="stepper" aria-label={`Quantity for ${item.name}`}><button aria-label={`Remove one ${item.name}`} disabled={busy} onClick={()=>onQuantity(item,item.qty-1)}><Icon name="minus" size={13}/></button><span aria-live="polite">{item.qty}</span><button aria-label={`Add one ${item.name}`} disabled={busy||item.qty>=20} onClick={()=>onQuantity(item,item.qty+1)}><Icon name="plus" size={13}/></button></div></div></div></div>)}</div>}
    <div className="cart-summary"><div className="preference-note"><span className="preference-icon">◉</span><span><b>Your preferences</b><br/>{profile.diet}{profile.allergens.length ? ` · Avoiding ${profile.allergens.join(', ')}` : ' · No allergens listed'}</span></div><div className="total-line"><span>Estimated total</span><strong>{formatPrice(cart.total)}</strong></div><button className="button primary full checkout" disabled={!cart.items.length||loading||busy||previewBusy} onClick={onPreview}>{previewBusy?'Preparing preview…':'Review your order'}<Icon name="arrow"/></button><p className="safe-note">You’ll review everything before placing an order.</p></div>
  </aside>;
}

function Preview({preview, stage, budget, busy, error, onApprove, onCancel}) {
  const dialogRef = useRef(null);
  const titleRef = useRef(null);
  const high = stage === 'high';
  useEffect(() => {
    const dialog = dialogRef.current;
    const trigger = document.activeElement;
    dialog.showModal();
    const originalOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      dialog.close();
      document.body.style.overflow = originalOverflow;
      trigger?.focus();
    };
  }, []);
  useEffect(() => { titleRef.current?.focus(); }, [high]);

  return <dialog className={high ? 'review-modal high-total' : 'review-modal'} aria-labelledby="review-title" ref={dialogRef}
    onCancel={event => { event.preventDefault(); if (!busy) onCancel(); }}>
    <div className="review-header">
      <div className="review-icon"><Icon name="bag" size={22}/></div>
      <button type="button" className="close-button" aria-label="Cancel order review" disabled={busy} onClick={onCancel}>×</button>
      <h2 id="review-title" tabIndex={-1} ref={titleRef}>{high?'Confirm the higher total':'Review your order'}</h2>
      <p className="muted">{high
        ? 'Your total is over ₹2,000. One more approval is required to place this order.'
        : 'Check the dishes, quantities and total before placing your simulated order.'}</p>
    </div>
    <div className="review-content">
      <ul className="review-items">{preview.items.map(item =>
        <li key={item.dish_id}>
          <span className="review-qty">{item.qty}×</span>
          <span className="review-dish"><b>{item.name}</b><small>{item.restaurant}</small></span>
          <strong>{formatPrice(item.price*item.qty)}</strong>
        </li>)}</ul>
      {exceedsDefaultBudget(preview.total,budget)&&<div className="high-warning">
        <b>Above your saved budget</b><p>Your default budget is {formatPrice(budget)}.</p>
      </div>}
      <Alert message={error}/>
    </div>
    <div className="review-actions">
      <div className="review-total"><span>Order total</span><strong>{formatPrice(preview.total)}</strong></div>
      <button className="button primary full" disabled={busy} onClick={onApprove}>
        {busy?'Processing…':high?'Confirm higher total':'Yes, place order'}<Icon name="arrow"/>
      </button>
      <button className="button secondary full" disabled={busy} onClick={onCancel}>Back to cart</button>
    </div>
  </dialog>;
}

function Preferences({profile, onSaved}) {
  const [draft,setDraft]=useState(profile), [allergens,setAllergens]=useState(profile.allergens.join(', ')), [busy,setBusy]=useState(false), [error,setError]=useState(''), [saved,setSaved]=useState(false);
  useEffect(()=>{setDraft(profile);setAllergens(profile.allergens.join(', '));},[profile]);
  async function save(e) {e.preventDefault();setBusy(true);setError('');setSaved(false);try {const result=await request('/api/me',{method:'PUT',body:JSON.stringify({...draft,allergens:allergens.split(',').map(x=>x.trim()).filter(Boolean),budget:Number(draft.budget),latitude:draft.latitude==null||draft.latitude===''?null:Number(draft.latitude),longitude:draft.longitude==null||draft.longitude===''?null:Number(draft.longitude)})});onSaved(result.profile);setSaved(true);}catch(err){setError(err.message);}finally{setBusy(false);}}
  return <details className="settings-card"><summary><span><Icon name="user"/> Your preferences</span><Icon name="chevron"/></summary><form onSubmit={save}><p>Genie uses these to help keep your choices suitable.</p><div className="form-grid"><label>City<input value={draft.city} required onChange={e=>setDraft({...draft,city:e.target.value})}/></label><label>Address<input value={draft.address} onChange={e=>setDraft({...draft,address:e.target.value})}/></label><label>Diet<select value={draft.diet} onChange={e=>setDraft({...draft,diet:e.target.value})}>{['veg','jain','eggetarian','nonveg'].map(x=><option key={x} value={x}>{x}</option>)}</select></label><label>Allergens <small>(comma separated)</small><input value={allergens} onChange={e=>setAllergens(e.target.value)} placeholder="e.g. peanuts, dairy"/></label><label>Default budget (₹)<input type="number" min="0" max="100000" value={draft.budget} onChange={e=>setDraft({...draft,budget:e.target.value})}/></label><label>Latitude<input type="number" step="any" min="-90" max="90" value={draft.latitude??''} onChange={e=>setDraft({...draft,latitude:e.target.value})}/></label><label>Longitude<input type="number" step="any" min="-180" max="180" value={draft.longitude??''} onChange={e=>setDraft({...draft,longitude:e.target.value})}/></label></div><p className="helper">Coordinates are needed for delivery-time estimates.</p><Alert message={error}/>{saved&&<p role="status" className="success-text">Preferences saved.</p>}<button className="button secondary" disabled={busy}>{busy?'Saving…':'Save preferences'}</button></form></details>;
}

const cuisineImages = {
  'North Indian': [cuisineAtlas, 'top-left'],
  'South Indian': [cuisineAtlas, 'top-right'],
  Chinese: [cuisineAtlas, 'bottom-left'],
  'Street Food': [cuisineAtlas, 'bottom-right'],
  Biryani: [specialtyAtlas, 'top-left'],
  Healthy: [specialtyAtlas, 'top-right'],
  Seafood: [specialtyAtlas, 'bottom-left'],
  Desserts: [specialtyAtlas, 'bottom-right'],
};
const restaurantPageSize = 6;

function RestaurantCard({restaurant, busy, onOpen, priority}) {
  const {id, name, cuisine, is_open, rating, eta} = restaurant;
  const photo = cuisineImages[cuisine];
  return <article className="restaurant-card">
    <div className={`restaurant-art ${photo?.[1] ?? ''}`}>
      {photo
        ? <img className="cuisine-photo" src={photo[0]} alt="" loading={priority ? 'eager' : 'lazy'} decoding="async"/>
        : <span className="cuisine-symbol"><Icon name="fork" size={36}/></span>}
      <span className={'restaurant-state '+(is_open?'open':'closed')}>{is_open?'Open':'Closed'}</span>
    </div>
    <div className="restaurant-body">
      <div className="restaurant-name">
        <h3>{name}</h3>
        <span className="rating" aria-label={`Rated ${rating} out of 5`}>★ {rating}</span>
      </div>
      <p>{cuisine}</p>
      <div className="restaurant-meta">
        <span><Icon name="clock" size={15}/>{eta!=null?`${eta} min`:'ETA unavailable'}</span>
        <button type="button" className="button text-button" disabled={!!busy} onClick={event => onOpen(restaurant, event.currentTarget)}
          aria-label={`View menu for ${name}`}>{busy===id?'Loading…':'View menu'}<Icon name="arrow" size={15}/></button>
      </div>
    </div>
  </article>;
}

function Browse({onCartChange, city}) {
  const [filters,setFilters]=useState({cuisine:'',max_price:'',min_rating:'',max_eta:'',veg:false});
  const [results,setResults]=useState(null), [menu,setMenu]=useState(null), [busy,setBusy]=useState(''), [error,setError]=useState('');
  const [query,setQuery]=useState(''), [menuQuery,setMenuQuery]=useState(''), [added,setAdded]=useState('');
  const [visibleCount, setVisibleCount] = useState(restaurantPageSize);
  const searchVersion=useRef(0), menuHeading=useRef(null), menuTrigger=useRef(null);
  async function search(e) {
    const version=++searchVersion.current;
    e?.preventDefault();setVisibleCount(restaurantPageSize);setBusy('search');setError('');setMenu(null);setResults(null);setAdded('');
    try {
      const params=restaurantSearchParams(filters);
      const found=await request('/api/restaurants?'+params);
      if(version===searchVersion.current)setResults(found);
    } catch(err){if(version===searchVersion.current)setError(err.message)} finally{if(version===searchVersion.current)setBusy('')}
  }
  useEffect(()=>{search();},[city]);
  useEffect(()=>{if(menu)menuHeading.current?.focus();},[menu]);
  async function openMenu(r, trigger) {menuTrigger.current = trigger; setBusy(r.id);setError('');setMenuQuery('');setAdded('');try {setMenu(await request('/api/restaurants/'+r.id+'/menu'))}catch(err){setError(err.message)}finally{setBusy('')}}
  async function add(d) {setBusy(d.id);setError('');setAdded('');try {onCartChange(await request('/api/cart',{method:'POST',body:JSON.stringify({restaurant_id:menu.id,dish_id:d.id,qty:1})}));setAdded(`${d.name} added to your cart.`);}catch(err){setError(err.message)}finally{setBusy('')}}
  function backToRestaurants() {
    const triggerLabel = menuTrigger.current?.getAttribute('aria-label');
    setMenu(null); setError(''); setAdded('');
    requestAnimationFrame(() => {
      const buttons = document.querySelectorAll('.restaurant-card button');
      [...buttons].find(button => button.getAttribute('aria-label') === triggerLabel)?.focus();
    });
  }
  const matching=(results||[]).filter(r=>matchesRestaurant(r,query));
  const dishes=(menu?.dishes||[]).filter(d=>d.name.toLowerCase().includes(menuQuery.trim().toLowerCase()));
  return <section className="discovery-panel" aria-labelledby="discover-title"><div className="discovery-heading"><div><h2 id="discover-title" tabIndex={-1}>Restaurants in {city}</h2><p>Explore menus and add dishes to your cart.</p></div></div>
    <form className="discovery-filters" onSubmit={search}><div className="search-line"><label className="search-label"><span>Find a restaurant</span><input value={query} onChange={e=>{setQuery(e.target.value);setVisibleCount(restaurantPageSize);}} placeholder="Restaurant or cuisine"/></label></div><details className="filter-disclosure"><summary><Icon name="sliders" size={15}/> More filters <Icon name="chevron" size={14}/></summary><div className="filter-grid"><label>Cuisine<input value={filters.cuisine} onChange={e=>setFilters({...filters,cuisine:e.target.value})} placeholder="e.g. South Indian"/></label><label>Max dish price (₹)<input type="number" min="0" value={filters.max_price} onChange={e=>setFilters({...filters,max_price:e.target.value})} placeholder="Any price"/></label><label>Minimum rating<input type="number" min="0" max="5" step="0.1" value={filters.min_rating} onChange={e=>setFilters({...filters,min_rating:e.target.value})} placeholder="0–5"/></label><label>Max ETA (min)<input type="number" min="0" value={filters.max_eta} onChange={e=>setFilters({...filters,max_eta:e.target.value})} placeholder="Any time"/></label><label className="check-label"><input type="checkbox" checked={filters.veg} onChange={e=>setFilters({...filters,veg:e.target.checked})}/> Vegetarian dishes only</label></div><p className="filter-help">Delivery estimates require coordinates in your preferences. Filters apply to eligible dishes.</p>
      <button type="submit" className="button primary apply-restaurant-filters" disabled={!!busy}>
        {busy==='search'?'Searching…':'Apply filters'}<Icon name="arrow" size={16}/>
      </button>
    </details></form>
    <Alert message={error}/>{added&&<p role="status" className="added-notice"><Icon name="check" size={15}/> {added}</p>}
    {!menu && <>
      {results && <p className="result-count" role="status">{matching.length} {matching.length===1?'restaurant':'restaurants'}</p>}
      {busy==='search' ? <div className="discovery-empty" role="status">Finding restaurants…</div>
        : !results ? <div className="discovery-empty">Apply filters to look up restaurants.</div>
        : matching.length===0 ? <div className="discovery-empty"><b>No restaurants found</b><p>Try another search or adjust your filters.</p></div>
        : <div className="restaurant-grid">{matching.slice(0,visibleCount).map((restaurant, index) =>
          <RestaurantCard key={restaurant.id} restaurant={restaurant} busy={busy} onOpen={openMenu} priority={index < 2}/>
        )}</div>}
      {matching.length > visibleCount && <button type="button" className="button secondary more-restaurants"
        onClick={() => setVisibleCount(visibleCount + restaurantPageSize)}>Show more restaurants</button>}
    </>}
    {menu&&<div className="menu-view"><button className="back-link" type="button" onClick={backToRestaurants}>← Back to restaurants</button><div className="menu-header"><div><h3 tabIndex={-1} ref={menuHeading}>{menu.name}</h3><p>{menu.cuisine} · ★ {menu.rating} · {menu.is_open?'Open':'Closed'}</p></div><span className="menu-count">{dishes.length} dishes</span></div><label className="menu-search"><span>Find a dish</span><input value={menuQuery} onChange={e=>setMenuQuery(e.target.value)} placeholder="Search this menu"/></label>{dishes.length===0?<div className="discovery-empty">No dishes match that search.</div>:<div className="dish-grid">{dishes.map(d=><article className="dish-card" key={d.id}><div className="dish-card-top"><span className={'diet-badge '+(d.veg_type==='veg'?'is-veg':'')}>{d.veg_type}</span>{d.jain_friendly&&<span className="jain-badge">Jain friendly</span>}</div><h4>{d.name}</h4><div className="dish-facts"><span>★ {d.rating}</span><span>Spice {d.spice_level}/5</span><span>{d.eta!=null?`${d.eta} min ETA`:`${d.prep_minutes} min prep`}</span></div><p className="allergen-info">{d.allergens.length?`Allergens: ${d.allergens.join(', ')}`:'No allergens listed in menu'}</p><div className="dish-card-bottom"><strong>{formatPrice(d.price)}</strong><button type="button" className="button text-button" disabled={!d.eligible||!!busy} onClick={()=>add(d)} aria-label={d.eligible?`Add ${d.name} to cart`:`${d.name} unavailable`}>{busy===d.id?'Adding…':d.eligible?'Add +':'Unavailable'}</button></div>{!d.eligible&&<p className="unavailable-note">Unavailable or outside your saved preferences</p>}</article>)}</div>}</div>}
  </section>;
}

function App() {
  const [user,setUser]=useState(null), [loading,setLoading]=useState(!!localStorage.token), [cart,setCart]=useState({items:[],total:0});
  const [messages,setMessages]=useState([{id:0,role:'assistant',text:'Hi! I’m Genie, your food-finding companion. What are you in the mood for today?'}]);
  const [chatBusy,setChatBusy]=useState(false), [cartBusy,setCartBusy]=useState(false), [cartError,setCartError]=useState('');
  const [selection,setSelection]=useState(null), [selecting,setSelecting]=useState(false), [selectionError,setSelectionError]=useState('');
  const [preview,setPreview]=useState(null), [stage,setStage]=useState(''), [reviewBusy,setReviewBusy]=useState(false), [reviewError,setReviewError]=useState('');
  const nextId=useRef(1), chatAbort=useRef(null);
  const append=(role,text,extra={})=>{const id=nextId.current++;setMessages(items=>[...items,{id,role,text,...extra}]);return id;};
  async function load() {const [u,c]=await Promise.all([request('/api/me'),request('/api/cart')]);setUser(u);setCart(c);}
  useEffect(()=>{if(localStorage.token)load().catch(()=>{localStorage.removeItem('token');}).finally(()=>setLoading(false));},[]);
  function cartChanged(value){setCart(value);setPreview(null);setStage('');setReviewError('');}
  async function send(message) {
    if (chatAbort.current || selecting) return;
    const controller=new AbortController();chatAbort.current=controller;setChatBusy(true);append('user',message);
    setSelection(null);setSelectionError('');
    let assistantId=null, toolId=null, toolName=null;
    try {
      const response=await fetch(API+'/api/genie/chat',{method:'POST',signal:controller.signal,headers:{'Content-Type':'application/json',Authorization:'Bearer '+localStorage.token},body:JSON.stringify({message,interactive:true})});
      if(!response.ok||!response.body)throw new Error('Could not start the conversation. Please try again.');
      const reader=response.body.getReader(),decoder=new TextDecoder();let buffer='', completed=false;
      while(true){const {value,done}=await reader.read();buffer+=decoder.decode(value||new Uint8Array(),{stream:!done});const parsed=splitEvents(buffer);buffer=parsed.remainder;
        for(const block of parsed.blocks){const {kind,data}=parseEventBlock(block);if(!kind)continue;
          if(kind==='text'){if(assistantId===null)assistantId=append('assistant',data.text);else {const id=assistantId;setMessages(items=>items.map(item=>item.id===id?{...item,text:item.text+data.text}:item));}}
          if(kind==='tool'){
            assistantId=null;
            const name=data.name||'tool';
            if(data.phase!=='start' && toolName===name){
              const id=toolId;
              setMessages(items=>items.map(item=>item.id===id?{...item,phase:data.phase,message:data.message}:item));
              toolId=null;toolName=null;
            }else{
              toolId=append('tool','',{name,phase:data.phase,arguments:data.arguments,message:data.message});
              toolName=data.phase==='start'?name:null;
            }
          }
          if(kind==='choices'){assistantId=null;append('choices','',data);setSelection(data.selection_id);}
          if(kind==='cart')cartChanged(data);
          if(kind==='error'){completed=true;assistantId=null;append('assistant',data.message||'Something went wrong. Please try again.');}
          if(kind==='done')completed=true;
        }
        if(done){if(!completed)append('assistant','The response was interrupted. Please try again.');break;}
      }
    }catch(err){if(err.name!=='AbortError')append('assistant',err.message||'Could not connect. Please try again.');}finally{if(chatAbort.current===controller){chatAbort.current=null;setChatBusy(false);}}
  }
  async function selectDish(selectionId,dish) {
    if(selecting || selectionId!==selection) return;
    setSelecting(true);setSelectionError('');
    try {
      const result=await request('/api/genie/select',{method:'POST',body:JSON.stringify({selection_id:selectionId,dish_id:dish.id})});
      cartChanged(result);setSelection(null);
      append('assistant', `Added ${dish.quantity} × ${dish.name}. Cart total: ${formatPrice(result.total)}. Review your order when you’re ready.`);
    } catch(err) {
      setSelectionError(err.message);
    } finally {
      setSelecting(false);
    }
  }
  async function quantity(item,qty){setCartBusy(true);setCartError('');try{cartChanged(await request('/api/cart/'+item.dish_id,{method:'PUT',body:JSON.stringify({qty})}));}catch(err){setCartError(err.message)}finally{setCartBusy(false)}}
  async function startPreview(){setReviewBusy(true);setCartError('');try{setPreview(await request('/api/genie/preview',{method:'POST'}));setStage('approve');setReviewError('');}catch(err){setCartError(err.message)}finally{setReviewBusy(false)}}
  async function approve(){setReviewBusy(true);setReviewError('');try{const result=await request('/api/genie/approve',{method:'POST',body:JSON.stringify({action:stage==='high'?'confirm_high':'yes'})});if(result.status==='confirm_high_total'){setStage('high');return}if(result.status==='placed'){cartChanged({items:[],total:0});append('assistant',`Your order is placed! Order ID: ${result.order.order_id}`)}else{setReviewError('The order was not placed. Please review your cart again.')}}catch(err){setReviewError(err.message)}finally{setReviewBusy(false)}}
  async function cancelReview(){if(reviewBusy)return;setReviewBusy(true);try{await request('/api/genie/approve',{method:'POST',body:JSON.stringify({action:'cancel'})});}catch(err){setCartError('Could not cancel the review on the server. Preview your cart again before ordering.');}finally{setPreview(null);setStage('');setReviewError('');setReviewBusy(false)}}
  function signOut(){chatAbort.current?.abort();chatAbort.current=null;setChatBusy(false);setSelection(null);setSelectionError('');localStorage.removeItem('token');setUser(null);setCart({items:[],total:0});setPreview(null);setMessages([{id:0,role:'assistant',text:'Hi! I’m Genie, your food-finding companion. What are you in the mood for today?'}]);}
  if(loading)return <div className="loading-screen" role="status"><Brand/><p>Getting your table ready…</p></div>;
  if(!user)return <Auth onAuthenticated={load}/>;
  const cartCount = cart.items.reduce((sum, item) => sum + item.qty, 0);
  return <div className="app-shell">
    <header className="topbar">
      <Brand/>
      <div className="topbar-right">
        <span className="location-pill"><Icon name="pin" size={16}/> {user.profile.city}</span>
        <button className="signout" disabled={selecting} onClick={signOut}>Sign out <Icon name="arrow" size={15}/></button>
      </div>
    </header>
    <main className="workspace">
      <section className="food-hero" aria-labelledby="hero-title">
        <div className="hero-content">
          <h1 id="hero-title">What are you<br className="hero-break"/> craving today?</h1>
          <p>Browse local menus or ask Genie to find the right dish for you.</p>
          <a className="hero-link" href="#chat-title"><Icon name="spark" size={18}/> Ask Genie <Icon name="arrow" size={16}/></a>
        </div>
      </section>
      <nav className="workspace-nav" aria-label="Ordering shortcuts">
        <a href="#discover-title"><Icon name="fork" size={18}/> Browse</a>
        <a href="#chat-title"><Icon name="spark" size={18}/> Genie</a>
        <a className="cart-shortcut" href="#cart-title"><Icon name="bag" size={18}/> Cart
          <span aria-label={`${cartCount} items`}>{cartCount}</span>
          {cartCount>0 && <strong>{formatPrice(cart.total)}</strong>}
        </a>
      </nav>
      <div className="layout">
        <div className="main-column">
          <Browse key={JSON.stringify(user.profile)} onCartChange={cartChanged} city={user.profile.city}/>
          <MealSuggestions key={JSON.stringify(user.profile)} request={request} onCartChange={cartChanged} blocked={cartBusy||chatBusy||selecting||reviewBusy}/>
          <GroupOrder request={request} onCartChange={cartChanged} blocked={cartBusy||chatBusy||selecting||reviewBusy}/>
          <div className="below-chat"><Preferences profile={user.profile} onSaved={p=>{setUser({...user,profile:p});setPreview(null);}}/></div>
        </div>
        <div className="ordering-column">
          <Chat messages={messages} busy={chatBusy||selecting} onSend={send} cart={cart} cartError={cartError}
            selection={selection} selecting={selecting} selectionError={selectionError}
            onSelect={selectDish} onReview={startPreview} reviewBusy={reviewBusy||cartBusy}/>
          <Cart cart={cart} profile={user.profile} loading={false} busy={cartBusy||chatBusy||selecting} error={cartError} onQuantity={quantity} onPreview={startPreview} previewBusy={reviewBusy}/>
        </div>
      </div>
    </main>
    {preview&&<Preview preview={preview} stage={stage} budget={user.profile.budget} busy={reviewBusy} error={reviewError} onApprove={approve} onCancel={cancelReview}/>}
  </div>;
}
createRoot(document.getElementById('root')).render(<App/>);
