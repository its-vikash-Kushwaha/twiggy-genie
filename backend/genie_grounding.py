"""Render user-visible facts from successful commerce tools, never model prose."""
import re

from backend import hinglish
from backend.food_categories import matches_category

CHINESE = re.compile(r'\bchinese\b', re.I)
MUTATIONS = {'add_to_cart', 'set_cart_quantity', 'swap_cart_item'}

BUDGET_PHRASE = re.compile(
    r'\b(under|below|less than|up to|at most|(?:max(?:imum)?\s+)?(?:cart\s+)?budget(?:\s+of|\s+is|\s+to)?)'
    r'\s*[:=]?\s*(?:₹|rs\.?\s*|inr\s*)?\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)(?!\w|[.,]\d)'
    r'(?!\s*(?:k|minutes?|mins?|hours?|hrs?|calories?|kcal|grams?|g|kg|km|kilometers?|dishes|items|people|servings)\b)',
    re.I,
)


def requested_budget(message):
    """Return a ceiling for supported explicit budget phrases."""
    match = BUDGET_PHRASE.search(message)
    if not match:
        return None
    ceiling = float(match[2].replace(',', ''))
    if not 0 <= ceiling <= 1_000_000_000:
        return None
    if match[1].casefold() in {'under', 'below', 'less than'}:
        ceiling = max(0, round(ceiling - 0.01, 2))
    return ceiling


def is_budget_update(message):
    command = re.sub(r'^set\s+(?:(?:my|the)\s+)?', '', message.strip().rstrip('.!'), flags=re.I)
    return bool(BUDGET_PHRASE.fullmatch(command))


def label(value):
    # Catalogue strings are data; keep them on one line in the plain-text UI.
    return re.sub(r'[\x00-\x1f\x7f]+', ' ', str(value)).strip()[:120]


def relevant_options(options, message):
    """Apply only constraints we can verify from catalogue names and prices.

    These are conservative filters, not a complete natural-language parser.
    """
    text = message.casefold()
    constraints = False
    if re.search(r'\bdesserts?\b', text):
        constraints = True
        options = [(r,d) for r,d in options if matches_category('dessert', d['name'], r.get('cuisine', ''))]
    if re.search(r'\bbiryanis?\b', text):
        constraints = True
        options = [(r,d) for r,d in options if 'biryani' in str(d.get('name','')).casefold()]
        for term in ('chicken','paneer'):
            if re.search(r'\b' + term + r'\b', text):
                options = [(r,d) for r,d in options if term in str(d.get('name','')).casefold()]
    if CHINESE.search(text):
        constraints = True
        options = [(r,d) for r,d in options if matches_category('chinese', d['name'], r.get('cuisine', ''))]
    limit = requested_budget(message)
    if limit is not None:
        constraints = True
        options = [(r,d) for r,d in options if float(d['price']) <= limit]
    return options, constraints


def render_reply(observations, profile, message):
    """Render conservative, scoped facts; an empty filtered search is not absence.

    Menu eligibility comes from the commerce backend at tool-call time. It is
    based on catalogue metadata and does not guarantee ingredients/cross-contact.
    """
    use_hinglish = hinglish.is_hinglish(message)

    def reply(english, hindi):
        return hindi if use_hinglish else english

    budget_errors = [result for name, result in observations if name == 'budget_error']
    failed_change = any(name == 'change_error' for name, _ in observations)
    prefix = reply('A cart change could not be completed. ', 'Cart mein ek change nahi ho saka. ') if failed_change else ''
    if budget_errors:
        limit = budget_errors[-1].get('max_total')
        amount = f' of ₹{limit:,.2f}' if limit is not None else ''
        local_amount = f' ₹{limit:,.2f}' if limit is not None else ''
        prefix = reply(f'That change would exceed your cart budget{amount}. ',
                       f'Yeh change aapke cart budget{local_amount} se zyada hoga. ')
    mutations = [result for name, result in observations if name in MUTATIONS]
    carts = mutations or [result for name, result in observations if name == 'view_cart']
    if carts:
        cart = carts[-1]
        items = cart.get('items', [])
        if not items:
            return prefix + reply('Your cart is empty. What would you like to add?', 'Aapka cart khaali hai. Kya add karein?')
        lines = [f"{int(item['qty'])} × {label(item['name'])} — ₹{float(item['price']):.2f} each" for item in items]
        total = float(cart['total'])
        warning = ''
        if profile.get('budget') is not None and total > profile['budget']:
            amount = f"₹{profile['budget']:.2f}"
            warning = reply(f' This exceeds your saved budget of {amount}.', f' Yeh aapke saved budget {amount} se zyada hai.')
        heading = reply('Your cart contains:', 'Aapke cart mein:')
        approval = reply('Use Preview order to review and approve it.', 'Order check aur approve karne ke liye Preview order dabayein.')
        return prefix + heading + '\n' + '\n'.join(lines) + f"\nTotal: ₹{total:.2f}.{warning} {approval}"

    if failed_change:
        if budget_errors:
            return prefix.rstrip()
        return reply('The requested cart change could not be completed. Please check the cart and try another option.',
                     'Cart mein yeh change nahi ho saka. Cart check karke koi aur option try karein.')
    if budget_errors:
        return prefix.rstrip()

    orders = [result for name, result in observations if name == 'track_order']
    if orders:
        return f"Order {label(orders[-1].get('order_id', ''))}: {label(orders[-1].get('status', 'unknown'))}."

    options = []
    for name, result in observations:
        if name == 'find_dishes':
            options.extend(({'name': dish['restaurant'], 'cuisine': dish['cuisine']}, dish)
                           for dish in result.get('dishes', []))
            continue
        if name != 'get_menu':
            continue
        restaurant = result.get('restaurant', {})
        if not restaurant.get('is_open') or str(restaurant.get('city', '')).casefold() != str(profile.get('city', '')).casefold():
            continue
        for dish in restaurant.get('dishes', []):
            if dish.get('eligible') is True:
                options.append((restaurant, dish))
    options, constrained = relevant_options(options, hinglish.normalize_constraints(message))
    if options:
        lines = []
        for restaurant, dish in options[:3]:
            allergens = ', '.join(label(a) for a in dish.get('allergens', [])) or 'none listed'
            lines.append(f"{label(dish['name'])} at {label(restaurant['name'])} — ₹{float(dish['price']):.2f}; listed allergens: {allergens}")
        heading = reply(
            'Here are items eligible for your saved profile from the menus checked (they may not match every detail of your request):',
            'Check kiye gaye menus mein aapki saved preferences ke hisaab se yeh options mile. Har detail match ho, zaroori nahi:',
        )
        caution = reply(
            'Catalogue allergen information may be incomplete and does not guarantee against cross-contact. Which would you like?',
            'Menu ki allergen list incomplete ho sakti hai aur cross-contact ka risk hai. Kaunsa option chahiye?',
        )
        return heading + '\n' + '\n'.join(lines) + '\n' + caution

    if constrained and any(name in ('get_menu', 'find_dishes') for name, _ in observations):
        return reply('I could not verify a matching option in the menus I checked. Would you like to broaden the search?',
                     'Check kiye gaye menus mein matching option verify nahi hua. Kya aur options dekhein?')
    if any(name == 'find_dishes' for name, _ in observations):
        return reply('No eligible dishes matched the filters used. Would you like to broaden the search?',
                     'In filters ke saath koi eligible dish nahi mili. Kya aur options dekhein?')

    searches = [result for name, result in observations if name == 'search_restaurants']
    if searches:
        search = searches[-1]
        found = search.get('restaurants', [])
        filters = search.get('_filters', {})
        scope = f"city: {label(filters.get('city') or profile.get('city', ''))}; cuisine: {label(filters.get('cuisine') or 'any')}"
        for key in ('veg', 'max_price', 'min_rating', 'max_eta'):
            if key in filters:
                scope += f'; {key}: {label(filters[key])}'
        if CHINESE.search(message) and not CHINESE.search(str(filters.get('cuisine') or '')):
            return reply(f'Last search ({scope}) did not verify a Chinese menu option that fits your request. Would you like me to broaden the search?',
                         f'Last search ({scope}) mein matching Chinese dish verify nahi hui. Kya aur options dekhein?')
        if found:
            names = ', '.join(label(r.get('name', '')) for r in found[:3])
            return reply(f'Last search ({scope}) returned restaurants including {names}. Which restaurant or dish would you like?',
                         f'Last search ({scope}) mein {names} jaise restaurants mile. Kaunsa restaurant ya dish chahiye?')
        return reply(f'Last search ({scope}) returned no eligible results. Would you like to broaden the search?',
                     f'Last search ({scope}) mein koi eligible result nahi mila. Kya aur options dekhein?')
    if re.search(r'\b(?:minute|min|minutes|mins)\b', message, re.I) and (profile.get('latitude') is None or profile.get('longitude') is None):
        return reply('To check a delivery-time filter, please set your delivery coordinates in your profile. Which location should I use?',
                     'Delivery time check karne ke liye profile mein coordinates set karein. Kaunsi location use karein?')
    return reply('What dish, restaurant, or cart change would you like?', 'Kaunsi dish, restaurant, ya cart mein kaunsa change chahiye?')
