import React from 'react';
import {formatPrice} from './ui-utils.js';

export default function ChatChoices({selection, active, busy, error, onSelect}) {
  return <div className="chat-choices">
    <ul aria-label="Dishes from Genie" tabIndex={0}>
      {selection.options.map(dish => <li className="chat-choice" key={dish.id}>
        <div className="chat-choice-title">
          <div><h3>{dish.name}</h3><p>{dish.restaurant}</p></div>
          <strong>{formatPrice(dish.price * dish.quantity)}</strong>
        </div>
        <p>{dish.quantity} × {formatPrice(dish.price)}
          {dish.eta != null && ` · Est. ${dish.eta} min`}
          {dish.spice_level != null && ` · Spice ${dish.spice_level}/5`}
        </p>
        <p>Listed allergens: {dish.allergens.map(name => name.replaceAll('_', ' ')).join(', ') || 'None listed'}</p>
        {active && <button type="button" className="button text-button" disabled={busy}
          onClick={() => onSelect(selection.selection_id, dish)}
          aria-label={`Add ${dish.name} from ${dish.restaurant} to cart`}>
          {busy ? 'Adding…' : 'Add to cart'}
        </button>}
      </li>)}
    </ul>
    <p className="chat-choice-note">Allergen information comes from the catalogue and may be incomplete.</p>
    {active && error && <p role="alert" className="chat-choice-error">{error}</p>}
  </div>;
}
