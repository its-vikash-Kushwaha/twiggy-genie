import React, {useEffect, useState} from 'react';
import {formatPrice} from './ui-utils.js';

export function MealSuggestions({request, onCartChange, blocked}) {
  const [suggestions, setSuggestions] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let mounted = true;
    request('/api/suggestions')
      .then(result => {if (mounted) setSuggestions(result);})
      .catch(err => {if (mounted) setError(err.message);});
    return () => {mounted = false;};
  }, [request]);

  async function add(dish) {
    setBusy(true);
    setError('');
    try {
      onCartChange(await request('/api/cart', {
        method: 'POST',
        body: JSON.stringify({dish_id: dish.id, restaurant_id: dish.restaurant_id}),
      }));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }
  return <section className="settings-card bonus-panel" aria-labelledby="meal-suggestions-title">
    <h2 id="meal-suggestions-title">{suggestions ? suggestions.meal + ' picks' : 'Meal picks'}</h2>
    {error && <p className="alert" role="alert">{error}</p>}
    {!suggestions && !error && <p role="status">Finding dishes for this time of day…</p>}
    {suggestions?.dishes.length === 0 && <p>No suggestions match your preferences and budget right now.</p>}
    {suggestions?.dishes.map(dish => <div className="bonus-row" key={dish.id}>
      <span><strong>{dish.name}</strong><small>{dish.restaurant} · {formatPrice(dish.price)}</small></span>
      <button type="button" className="button text-button" disabled={blocked || busy} onClick={() => add(dish)} aria-label={`Add ${dish.name} to cart`}>Add</button>
    </div>)}
  </section>;
}

function invitationCode() {
  return /^#group=([A-Za-z0-9_-]{32})$/.exec(window.location.hash)?.[1] || '';
}

export function GroupOrder({request, onCartChange, blocked}) {
  const [code, setCode] = useState(invitationCode);
  const [open, setOpen] = useState(() => Boolean(invitationCode()));
  const [group, setGroup] = useState(null);
  const [menu, setMenu] = useState([]);
  const [restaurants, setRestaurants] = useState([]);
  const [restaurantId, setRestaurantId] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const path = '/api/groups/' + code;
  const shareUrl = window.location.origin + window.location.pathname + '#group=' + code;

  useEffect(() => {
    if (!open) return;
    let mounted = true;
    async function load() {
      setBusy(true);
      setError('');
      try {
        if (code) {
          const existing = await request(path);
          const dishes = await request('/api/restaurants/' + existing.restaurant_id + '/menu');
          if (mounted) {
            setGroup(existing);
            setMenu(dishes.dishes);
          }
        } else {
          const available = await request('/api/restaurants');
          if (mounted) setRestaurants(available.filter(item => item.is_open));
        }
      } catch (err) {
        if (mounted) setError(err.message);
      } finally {
        if (mounted) setBusy(false);
      }
    }
    load();
    return () => {mounted = false;};
  }, [code, open, path, request]);

  function linkTo(nextCode) {
    window.history.replaceState(null, '', window.location.pathname + window.location.search + (nextCode ? '#group=' + nextCode : ''));
    setGroup(null);
    setMenu([]);
    setCode(nextCode);
  }

  async function act(operation) {
    setBusy(true);
    setError('');
    setNotice('');
    try { await operation(); }
    catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }

  function change(dishId, qty) {
    return act(async () => setGroup(await request(path + '/items/' + dishId, {
      method: 'PUT', body: JSON.stringify({qty}),
    })));
  }

  const disabled = blocked || busy;
  return <details className="settings-card bonus-panel group-order" open={open} onToggle={event => setOpen(event.currentTarget.open)}>
    <summary>Group order</summary>
    <div className="group-order-body">
      {error && <p className="alert" role="alert">{error}</p>}
      {notice && <p role="status">{notice}</p>}
      {busy && <p role="status">Updating the group…</p>}
      {!code && <form onSubmit={event => {
        event.preventDefault();
        act(async () => {
          const created = await request('/api/groups', {method: 'POST', body: JSON.stringify({restaurant_id: restaurantId})});
          linkTo(created.code);
        });
      }}>
        <p>Create a group for one restaurant and share the link with friends. Everyone signs in before adding dishes.</p>
        <label>Restaurant<select value={restaurantId} onChange={event => setRestaurantId(event.target.value)}>
          <option value="">Choose an open restaurant</option>
          {restaurants.map(item => <option value={item.id} key={item.id}>{item.name}</option>)}
        </select></label>
        <button className="button secondary" disabled={disabled || !restaurantId}>Create group</button>
      </form>}
      {code && !group && !busy && <button type="button" className="button secondary" onClick={() => linkTo('')}>Leave link and start again</button>}
      {group && <>
        <h3>{group.restaurant}</h3>
        <label>Shareable invite link<input readOnly value={shareUrl} onFocus={event => event.target.select()}/></label>
        <div className="bonus-actions">
          <button type="button" className="button secondary" onClick={() => act(async () => {
            await navigator.clipboard.writeText(shareUrl);
            setNotice('Invite link copied.');
          })}>Copy link</button>
          <button type="button" className="button secondary" disabled={disabled} onClick={() => act(async () => setGroup(await request(path)))}>Refresh group</button>
          <button type="button" className="button secondary" disabled={disabled} onClick={() => {
            linkTo('');
            setNotice('You left the group view. Reopen the invite to return.');
          }}>Leave group view</button>
        </div>
        <h4>Shared selections</h4>
        {group.items.length === 0 && <p>No dishes have been added yet.</p>}
        {group.items.map((item, index) => <div className="bonus-row" key={item.dish_id + ':' + index}>
          <span>{item.qty} × {item.name}<small>{item.mine ? 'Your selection' : 'Guest selection'} · {formatPrice(item.price * item.qty)}</small></span>
          {item.mine && <button type="button" className="button text-button" disabled={disabled} onClick={() => change(item.dish_id, 0)} aria-label={`Remove your ${item.name}`}>Remove</button>}
        </div>)}
        <p><strong>Group total {formatPrice(group.total)}</strong></p>
        <h4>Add from the menu</h4>
        {!menu.some(dish => dish.eligible) && <p>No available dishes match your saved preferences.</p>}
        <div className="group-menu">
          {menu.filter(dish => dish.eligible).map(dish => {
            const qty = group.items.find(item => item.mine && item.dish_id === dish.id)?.qty ?? 0;
            return <div className="bonus-row" key={dish.id}>
              <span>{dish.name}<small>{formatPrice(dish.price)} · {qty} added by you</small></span>
              <button type="button" className="button text-button" disabled={disabled || qty >= 20} onClick={() => change(dish.id, qty + 1)} aria-label={`Add ${dish.name} to group`}>Add</button>
            </div>;
          })}
        </div>
        {group.is_host && <div className="bonus-actions">
          <button type="button" className="button secondary" disabled={disabled || !group.items.length} onClick={() => act(async () => {
            onCartChange(await request(path + '/transfer', {method: 'POST'}));
            linkTo('');
            setNotice('Group closed. Review your cart to approve and place the order.');
          })}>Move to my cart and close group</button>
          <button type="button" className="button secondary" disabled={disabled} onClick={() => act(async () => {
            await request(path, {method: 'DELETE'});
            linkTo('');
            setNotice('Group closed.');
          })}>Close group without ordering</button>
        </div>}
      </>}
    </div>
  </details>;
}
