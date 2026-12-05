"""Volunteer roles in KL and Selangor from MAD for Good (platform.madforgood.org).

The search page carries its results as data (window.__initialState), so dates, addresses and
organisers are read with code; no LLM is needed. Its robots.txt allows these pages.
"""
import json
import re
import time
from datetime import datetime, timedelta

import requests

import clock
from schema import EventItem

SITE = "https://platform.madforgood.org"
HEADERS = {"User-Agent": "WhatsOnMalaysiaBot/1.0 (+https://ikhwan-events-helper.vercel.app)"}  # says honestly who we are
IN_AREA = re.compile(r"Kuala Lumpur|Selangor|Putrajaya", re.IGNORECASE)
FREQUENCY = {"once": "One-off", "weekly": "Weekly", "monthly": "Monthly", "daily": "Daily", "flexible": "Flexible hours"}
MAX_PAGES = 10


def page_results(html):
    """The search results the page was built from. They're written as JavaScript, so the two
    JavaScript-only bits (new Date(...) and new Set(...)) are turned into plain JSON first."""
    marker = "window.__initialState="
    start = html.find(marker)
    if start < 0:
        raise ValueError("search results not found on the page; the site may have changed")
    text = html[start + len(marker):]
    text = re.sub(r'new Date\(("[^"]*")\)', r"\1", text)
    text = re.sub(r"new Set\((\[[^\]]*\])\)", r"\1", text)
    return json.JSONDecoder().raw_decode(text)[0]["searchResults"]


def in_english(field):
    if not field:
        return None
    value = field.get("en") or next(iter(field.values()), None)
    return (value or {}).get("value")


def malaysia_day(value):
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(clock.MYT).date()


def short_day(day, today):
    return f"{day:%d %b}" if day.year == today.year else f"{day:%d %b %Y}"


def role_to_item(role, today, path):
    if role.get("archived") or role.get("filled") or role.get("expired") or role.get("from_home"):
        return None
    address = role.get("address") or ""
    if not IN_AREA.search(address):
        return None  # outside KL and Selangor (the search covers 50 km), or no address given

    start = malaysia_day(role.get("date_starting"))
    deadline = malaysia_day(role.get("date_ending"))
    listed_until = malaysia_day(role.get("expires_at"))
    end = deadline or listed_until or today + timedelta(days=14)  # no end given: re-checked every morning
    if end < today:
        return None
    first = start or malaysia_day(role.get("published_at")) or today

    when = []
    if start and start > today:
        when.append(f"Starts {short_day(start, today)}")
    if deadline:
        when.append(f"Apply by {short_day(deadline, today)}")
    elif listed_until:
        when.append(f"Open until {short_day(listed_until, today)}")
    frequency = role.get("commitment_frequency")
    when.append(FREQUENCY.get(frequency) or (frequency or "").replace("_", " ").capitalize())
    low, high = role.get("hours_min"), role.get("hours_max")
    if low and high:
        when.append(f"{low} hrs" if low == high else f"{low}–{high} hrs")
    if role.get("required_availability"):
        when.append(role["required_availability"].replace("_", " ").capitalize())

    organisation = (role.get("organization") or {}).get("name")
    if organisation:
        when.append(f"Posted by {organisation}")
    summary = " ".join((in_english(role.get("summary")) or "").split())
    if len(summary) > 220:
        summary = summary[:217].rstrip() + "..."
    if summary:
        when.append(summary)

    if not path:
        slug = (role.get("organization") or {}).get("slug", "o")
        path = f"/o/{slug}/opportunities/role/{role['id']}"
    return EventItem(
        title=in_english(role.get("title")) or "Volunteer role",
        details=" · ".join(w for w in when if w),
        start_date=min(first, end).isoformat(),
        end_date=end.isoformat(),
        location=", ".join(x for x in (in_english(role.get("venue_name")), address) if x),
        channel=None,
        link=SITE + path,
        topic=None,
        category="volunteer",
    )


def fetch_madforgood_roles(url):
    today = clock.today()
    items, seen = [], set()
    for page in range(1, MAX_PAGES + 1):
        if page > 1:
            time.sleep(1)  # be polite: at most one page per second
        response = requests.get(url, params={"page": page} if page > 1 else None, headers=HEADERS, timeout=30)
        response.raise_for_status()
        results = page_results(response.text)
        paths = {int(n): p for p, n in re.findall(r'href="(/o/[^"]+/opportunities/[^"]+/(\d+))"', response.text)}
        new = [r for r in results.get("results", []) if r.get("id") not in seen]
        for role in new:
            seen.add(role["id"])
            item = role_to_item(role, today, paths.get(role["id"]))
            if item:
                items.append(item)
        if not new or page >= (results.get("pagination") or {}).get("pageCount", 1):
            break
    return items