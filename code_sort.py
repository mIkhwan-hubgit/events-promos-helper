"""Sorts events into tabs with fixed keywords instead of Gemini.

Used for sites whose robots.txt asks AI tools not to use their content (WhatsOnKL). Only the
event's title and the site's own categories are checked, never its description.
"""
import re

# Checked in this order; the first match wins, so each event lands in one tab only.
# \b...\b means whole words only, so "classes" doesn't match inside another word.
# Plain "class" and "charity" are left out on purpose: they caught "business class" and charity gala dinners.
KEYWORD_TABS = [
    ("workshop", r"workshops?|classes|masterclass(es)?|(art|cooking|baking|dance|yoga|drawing|painting|music|craft|pottery"
                 r"|language|sewing) class|courses?|hands-on|diy|pottery|ceramics?|painting|watercolou?r"
                 r"|calligraphy|baking|candle[- ]making|crochet|knitting|terrarium|craft(s|ing)?"),
    ("orchestra", r"orchestras?|symphon(y|ies|ic)|philharmonic|classical|choirs?|choral|recitals?|opera|chamber music"
                  r"|string quartet|concerto|sinfonia"),
    ("video_games", r"video ?games?|gaming|gamers?|e-?sports|anime|cosplay|comic ?con|comic fiesta|game jam"
                    r"|pok[eé]mon|mobile legends|valorant|dota"),
    ("volunteer", r"volunteer(s|ing)?|charity (run|walk)|gotong[- ]royong|clean[- ]?ups?|tree planting|blood donation"),
]


def tab_for(text):
    for tab, pattern in KEYWORD_TABS:
        if re.search(rf"\b(?:{pattern})\b", text, re.IGNORECASE):
            return tab
    return None


def sort_by_keywords(events, source):
    """Tags each event with a tab; events that match no keyword are left out."""
    kept = []
    for event in events:
        tab = tab_for(f"{event['title']} {event.get('categories') or ''}")
        if tab:
            kept.append({**event, "category": tab})
    print(f"{source}: sorted {len(kept)} of {len(events)} events by keyword (no AI)", flush=True)
    return kept