"""Support common Roman-script Hindi phrases in the ordering chat."""
import re


def is_hinglish(message):
    return bool(re.search(
        r'\b(?:mujhe|chahiye|chahie|dikhao|batao|kardo|karo|kar do|karna|wala|wali|wale|'
        r'kuch|kitna|kitne|kaunsa|kaun sa|ke andar|ke neeche|ke bina|nahi|nahin|bina|'
        r'do kar|anda|ande|moongfali|jhinga|doodh|rupaye)\b',
        message, re.I,
    ))


def quantity_edit(message):
    match = re.fullmatch(r'\s*(?:is(?: dish)? ko\s+)?(ek|do|teen|[1-9]|1\d|20)\s+kar\s*do[.!]?\s*', message, re.I)
    if match:
        quantity = match[1].casefold()
        return int(quantity) if quantity.isdecimal() else {'ek': 1, 'do': 2, 'teen': 3}[quantity]
    return None


def normalize_constraints(message):
    """Translate a small set of literal constraints for existing checks."""
    message = re.sub(
        r'(?P<amount>₹?\s*\d+(?:,\d{3})*(?:\.\d{1,2})?)\s*(?:rupees?\s*|rupaye\s*)?'
        r'(?P<bound>ke andar|ke neeche|se kam|tak)\b',
        lambda match: (
            ('up to ' if match['bound'].casefold() == 'tak' else 'under ') + match['amount'].strip()
        ),
        message, flags=re.I,
    )
    for source, target in (
        (r'anda|ande', 'egg'), (r'moongfali|mungfali', 'peanut'),
        (r'jhinga|jhinge', 'prawn'), (r'doodh|dudh', 'milk'),
        (r'meetha|mitha', 'dessert'),
    ):
        message = re.sub(r'\b(?:' + source + r')\b', target, message, flags=re.I)
    return message
