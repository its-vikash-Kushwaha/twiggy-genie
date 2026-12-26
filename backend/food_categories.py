"""Conservative categories derived from catalogue dish names."""
import re

_DESSERT = re.compile(
    r'\b(?:custard|cakes?|ice cream|brownies?|kulfi|kheer|halwa|gulab jamun|rasgulla|'
    r'rasmalai|shrikhand|barfi|jalebi|pudding|payasam|chikki|sweets?|desserts?)\b', re.I,
)
_CHINESE = re.compile(r'\b(?:manchurian|schezwan|chow mein|chop suey)\b', re.I)
_CHINESE_GENERIC = re.compile(r'\b(?:noodles?|fried rice)\b', re.I)
_MAIN = re.compile(r'\b(?:biryani|dal|dosa|idli|manchurian|khichdi|paneer|paratha|pulao|rice|roti|salad|thali|uttapam|upma)\b', re.I)
_LIGHT = re.compile(r'\b(?:salad|khichdi|idli|poha|upma)\b', re.I)


def matches_category(category, name, cuisine):
    if category == 'dessert':
        return bool(_DESSERT.search(name))
    if category == 'chinese':
        return bool(_CHINESE.search(name) or ('chinese' in cuisine.casefold() and _CHINESE_GENERIC.search(name)))
    if category == 'main':
        return bool(_MAIN.search(name))
    if category == 'light':
        return bool(_LIGHT.search(name))
    return True
