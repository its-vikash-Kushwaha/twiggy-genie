"""Parse narrow dish requests where the choice or scope is clear."""
import re
from dataclasses import dataclass

from backend.genie_grounding import BUDGET_PHRASE

_COUNT = r'one|two|three|four|five|[1-9]|1\d|20'
_WORDS = {'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5}
_BIRYANI = re.compile(
    rf'(?:(?:order|get me|add)\s+)?(?:(?P<before>{_COUNT})\s+)?'
    rf'(?P<name>chicken|paneer)\s+biryanis?(?:\s+for\s+(?P<after>{_COUNT}|the office|lunch|dinner))?',
    re.I,
)
_CHINESE = re.compile(
    r'(?:show me |find me )?chinese food(?:,?\s+(?:i am|i\'m) allergic to '
    r'(?P<allergen>soy|soya|dairy|milk|eggs?|peanuts?|tree nuts?|gluten|shellfish))?', re.I,
)
_DESSERT = re.compile(r'(?:(?:order|get me|add)\s+)?(?:a|one)\s+dessert\s+', re.I)
_RESTAURANT = re.compile(r'(?:order|get something) from (?P<name>[^,]{1,120}),?\s+(?:whatever they recommend|any recommendation)', re.I)
_PREFERENCES = re.compile(
    r'(?:(?:order|get me|add)\s+)?(?:a\s+)?(?:(?P<light>light)\s+)?'
    r'(?P<diet>vegetarian|veg|jain)\s+(?:lunch|dinner|meal|food)'
    r'(?:,?\s+(?:without\s+(?P<without>dairy|milk|gluten|soy|eggs?|peanuts?)'
    r'|(?P<free>dairy|milk|gluten|soy|eggs?|peanuts?)[ -]free))?',
    re.I,
)
_UNSPECIFIED = re.compile(
    r'(?:(?:i (?:want|need)|(?:get|order|find|show) me)\s+)?(?:something|anything)'
    r'(?:\s+(?:good|nice|tasty|to eat|for (?:breakfast|lunch|dinner)))?',
    re.I,
)
_GENERAL_SUGGESTION = re.compile(
    r'(?:(?:any |show me |give me )?(?:(?:dish|food|meal) )?(?:suggestions?|recommendations?)'
    r'|what do you recommend|(?:please )?(?:suggest|recommend)(?: me)?'
    r'(?: (?:some|a|one))?(?: (?:good|nice|tasty))?'
    r'(?: (?:dishes?|meals?|food|options?|something(?: good| nice| to eat)?))?(?: please)?)',
    re.I,
)
ETA_PHRASE = re.compile(r'\b(?:arrives? in|within|under|delivery in)\s+(\d{1,4})\s*(?:minutes?|mins?)\b', re.I)


@dataclass(frozen=True)
class DishRequest:
    filters: dict
    quantity: int | None = None


def needs_clarification(message):
    return bool(_UNSPECIFIED.fullmatch(message.strip().rstrip('.!?')))


def asks_for_suggestions(message):
    text = ETA_PHRASE.sub('', message)
    text = BUDGET_PHRASE.sub('', text).strip(' ,.!?')
    return bool(_GENERAL_SUGGESTION.fullmatch(text))


def parse(message):
    text = message.strip().rstrip('.!?')
    deadline = ETA_PHRASE.search(text)
    if deadline and deadline.end() == len(text):
        text = text[:deadline.start()].rstrip(' ,')
    biryani = _BIRYANI.fullmatch(text)
    if biryani:
        before = biryani['before']
        after = biryani['after']
        after = after if after and re.fullmatch(_COUNT, after, re.I) else None
        if before and after:
            return None  # Two counts can mean portions and diners.
        count = (before or after or 'one').casefold()
        quantity = int(count) if count.isdecimal() else _WORDS[count]
        return DishRequest({'name_terms': [biryani['name'].casefold(), 'biryani']}, quantity)
    chinese = _CHINESE.fullmatch(text)
    if chinese:
        filters = {'category': 'chinese'}
        if chinese['allergen']:
            filters['exclude_allergens'] = [chinese['allergen'].casefold()]
        return DishRequest(filters)
    dessert = _DESSERT.match(text)
    if dessert and BUDGET_PHRASE.fullmatch(text[dessert.end():]):
        return DishRequest({'category': 'dessert'}, 1)
    restaurant = _RESTAURANT.fullmatch(text)
    if restaurant:
        return DishRequest({'restaurant_name': restaurant['name'].strip()})
    # Only use the direct route if the full request consists of a supported
    # meal preference and an optional spending limit.
    spending = BUDGET_PHRASE.search(text)
    if spending and BUDGET_PHRASE.fullmatch(text[spending.start():]):
        text = text[:spending.start()].rstrip(' ,')
    meal = _PREFERENCES.fullmatch(text)
    if meal:
        filters = {'category': 'light' if meal['light'] else 'main', 'veg_only': True}
        if meal['diet'].casefold() == 'jain':
            filters['jain_only'] = True
        excluded = meal['without'] or meal['free']
        if excluded:
            filters['exclude_allergens'] = [excluded.casefold()]
        return DishRequest(filters, 1)
    return None
