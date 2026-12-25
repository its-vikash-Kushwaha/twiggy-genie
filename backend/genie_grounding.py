"""Render user-visible facts from successful commerce tools, never model prose."""
import re


def label(value):
    # Catalogue strings are data; keep them on one line in the plain-text UI.
    return re.sub(r'[\x00-\x1f\x7f]+', ' ', str(value)).strip()[:120]


def render_reply(observations, profile, message):
    """Render conservative, scoped facts; an empty filtered search is not absence.

    Menu eligibility comes from the commerce backend at tool-call time. It is
    based on catalogue metadata and does not guarantee ingredients/cross-contact.
    """
    failed_change = any(name == 'change_error' for name, _ in observations)
    prefix = 'A cart change could not be completed. ' if failed_change else ''
    mutations = [result for name, result in observations if name in {'add_to_cart', 'set_cart_quantity', 'swap_cart_item'}]
    carts = mutations or [result for name, result in observations if name == 'view_cart']
    if carts:
        cart = carts[-1]
        items = cart.get('items', [])
        if not items:
            return prefix + 'Your cart is empty. What would you like to add?'
        lines = [f"{int(item['qty'])} × {label(item['name'])} — ₹{float(item['price']):.2f} each" for item in items]
        return prefix + 'Your cart contains:\n' + '\n'.join(lines) + f"\nTotal: ₹{float(cart['total']):.2f}. Use Preview order to review and approve it."

    if failed_change:
        return 'The requested cart change could not be completed. Please check the cart and try another option.'

    orders = [result for name, result in observations if name == 'track_order']
    if orders:
        return f"Order {label(orders[-1].get('order_id', ''))}: {label(orders[-1].get('status', 'unknown'))}."

    options = []
    for name, result in observations:
        if name != 'get_menu':
            continue
        restaurant = result.get('restaurant', {})
        if not restaurant.get('is_open') or str(restaurant.get('city', '')).casefold() != str(profile.get('city', '')).casefold():
            continue
        for dish in restaurant.get('dishes', []):
            if dish.get('eligible') is True:
                options.append((restaurant, dish))
    if options:
        lines = []
        for restaurant, dish in options[:3]:
            allergens = ', '.join(label(a) for a in dish.get('allergens', [])) or 'none listed'
            lines.append(f"{label(dish['name'])} at {label(restaurant['name'])} — ₹{float(dish['price']):.2f}; listed allergens: {allergens}")
        return ('Here are items eligible for your saved profile from the menus checked (they may not match every detail of your request):\n' + '\n'.join(lines) +
                '\nCatalogue allergen information may be incomplete and does not guarantee against cross-contact. Which would you like?')

    searches = [result for name, result in observations if name == 'search_restaurants']
    if searches:
        search = searches[-1]
        found = search.get('restaurants', [])
        filters = search.get('_filters', {})
        scope = f"city: {label(filters.get('city') or profile.get('city', ''))}; cuisine: {label(filters.get('cuisine') or 'any')}"
        for key in ('veg', 'max_price', 'min_rating', 'max_eta'):
            if key in filters:
                scope += f'; {key}: {label(filters[key])}'
        if found:
            names = ', '.join(label(r.get('name', '')) for r in found[:3])
            return f'Last search ({scope}) returned restaurants including {names}. Which restaurant or dish would you like?'
        return f'Last search ({scope}) returned no eligible results. Would you like to broaden the search?'
    if re.search(r'\b(?:minute|min|minutes|mins)\b', message, re.I) and (profile.get('latitude') is None or profile.get('longitude') is None):
        return 'To check a delivery-time filter, please set your delivery coordinates in your profile. Which location should I use?'
    return 'What dish, restaurant, or cart change would you like?'
