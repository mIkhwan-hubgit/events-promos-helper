import html
import hashlib
import json
import re
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from icalendar import Calendar

import feedparser
import requests
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
}
MYT = timezone(timedelta(hours=8))  # Malaysia time, UTC+8
BANNER_DIR = Path(".cache") / "banners"
OFFER_HINT = re.compile(r"\d+\s*%|RM\s?\d+|\bfree\b", re.IGNORECASE)  # e.g. "15%", "RM10", "free"


class RateLimited(Exception):
    """The website told us to slow down (HTTP 429)."""


def polite_get(url, delay=2.0):
    time.sleep(delay)  # small pause before every request
    response = requests.get(url, headers=HEADERS, timeout=20)
    if response.status_code == 429:
        raise RateLimited(url)  # don't wait around; let the caller decide what to do
    response.raise_for_status()
    return response


def fetch_text(url):
    response = requests.get(url, headers=HEADERS, timeout=20)
    response.raise_for_status()  # stop with an error if status isn't 200
    soup = BeautifulSoup(response.text, "html.parser")
    return soup.get_text(separator="\n", strip=True), []  # no images yet for plain pages


def find_banner_image(page_url):
    response = polite_get(page_url)
    soup = BeautifulSoup(response.text, "html.parser")
    tag = soup.find("meta", property="og:image:secure_url") or soup.find("meta", property="og:image")
    return tag["content"] if tag and tag.get("content") else None


def download_image(url):
    response = polite_get(url)
    mime = response.headers.get("Content-Type", "image/jpeg").split(";")[0]
    return response.content, mime


def wants_banner(body):
    # Only look at the banner when the text doesn't already mention an offer
    return not OFFER_HINT.search(body)


def get_banner(post_url, allow_download=True):
    """Return (data, mime) for a post's banner, using the saved copy if we have one."""
    key = hashlib.sha256(post_url.encode("utf-8")).hexdigest()
    data_file = BANNER_DIR / f"{key}.img"
    meta_file = BANNER_DIR / f"{key}.json"
    if data_file.exists() and meta_file.exists():
        mime = json.loads(meta_file.read_text(encoding="utf-8"))["mime"]
        return data_file.read_bytes(), mime
    if not allow_download:
        return None
    image_url = find_banner_image(post_url)
    if not image_url:
        return None
    data, mime = download_image(image_url)
    BANNER_DIR.mkdir(parents=True, exist_ok=True)
    data_file.write_bytes(data)
    meta_file.write_text(json.dumps({"mime": mime, "post": post_url}), encoding="utf-8")
    return data, mime


def fetch_feed_text(url, max_age_days=45):
    response = requests.get(url, headers=HEADERS, timeout=20)
    response.raise_for_status()
    feed = feedparser.parse(response.content)

    cutoff = datetime.now(timezone.utc) - timedelta(days=max_age_days)
    parts, images = [], []
    rate_limited = False
    for entry in feed.entries:
        when = entry.get("published_parsed") or entry.get("updated_parsed")
        published = datetime(*when[:6], tzinfo=timezone.utc) if when else None
        if published and published < cutoff:
            continue  # skip old posts

        if "content" in entry:
            html = entry.content[0].value
        else:
            html = entry.get("summary", "")
        body = BeautifulSoup(html, "html.parser").get_text(separator="\n", strip=True)

        date_text = published.astimezone(MYT).date().isoformat() if published else "unknown"
        parts.append(f"Title: {entry.title}\nPublished: {date_text}\nLink: {entry.link}\n{body}")

        if not wants_banner(body):
            continue
        try:
            banner = get_banner(entry.link, allow_download=not rate_limited)
        except RateLimited:
            rate_limited = True
            print("Site is rate-limiting us: skipping new banner downloads this time (saved ones are still used).")
            continue
        except Exception as e:
            print(f"Couldn't get banner for '{entry.title}': {e}")
            continue
        if banner:
            data, mime = banner
            images.append({"label": entry.title, "data": data, "mime": mime})

    return "\n\n---\n\n".join(parts), images

LUMA_LINK = re.compile(r"https://luma\.com/\S+")


def to_myt(value):
    if isinstance(value, datetime):
        return value.astimezone(MYT)
    return datetime(value.year, value.month, value.day, tzinfo=MYT)  # all-day event (date only)


def fetch_ical_bytes(url):
    response = requests.get(url, headers=HEADERS, timeout=20)
    response.raise_for_status()
    return response.content


def parse_ical_events(data, after=None):
    calendar = Calendar.from_ical(data)
    events = []
    for item in calendar.walk("VEVENT"):
        raw_start = item.decoded("DTSTART")
        all_day = not isinstance(raw_start, datetime)  # a date with no time
        start = to_myt(raw_start)
        if item.get("DTEND"):
            raw_end = item.decoded("DTEND")
            if all_day:
                last_day = raw_end - timedelta(days=1)  # iCal all-day end dates are the day AFTER
                end = datetime(last_day.year, last_day.month, last_day.day, 23, 59, tzinfo=MYT)
            else:
                end = to_myt(raw_end)
        else:
            end = start
        if after and end < after:
            continue  # already finished

        description = str(item.get("DESCRIPTION", ""))
        location = str(item.get("LOCATION", "")).strip() or None
        uid = str(item.get("UID", ""))
        event_id = uid.split("@")[0]

        if event_id.startswith("evt-"):
            link = f"https://luma.com/event/{event_id}"  # Luma's permanent page for this exact event
        elif location and location.startswith("http"):
            link = location  # listed on Luma but hosted on another website
        else:
            match = LUMA_LINK.search(description)
            link = match.group(0) if match else None

        if location and location.startswith("http"):
            location = None  # a link, not a venue (hidden until you register, or hosted elsewhere)
        organizer = item.get("ORGANIZER")

        events.append({
            "uid": uid,
            "title": str(item.get("SUMMARY", "")).strip(),
            "start": start,
            "end": end,
            "all_day": all_day,
            "location": location,
            "link": link,
            "host": organizer.params.get("CN") if organizer is not None else None,
            "description": description,
        })
    return events


def fetch_ical_events(url):
    return parse_ical_events(fetch_ical_bytes(url), after=datetime.now(MYT))

def parse_jsonld_time(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))

TOPIC_WORDS = [  # checked in order; the first match wins
    ("Security", ["security", "infosec", "cyber"]),
    ("Cloud & DevOps", ["cloud", "devops", "kubernetes"]),
    ("Data", ["data", "analytics"]),
    ("AI", ["artificial intelligence", "(ai)", " ai ", "machine learning"]),
    ("Web & Mobile", ["web", "mobile", "javascript", "android", "ios"]),
    ("Design", ["design", "ux"]),
]

def topic_from_text(text):
    lowered = f" {text.lower()} "
    for topic, words in TOPIC_WORDS:
        if any(word in lowered for word in words):
            return topic
    return "Other tech"

def fetch_jsonld_events(url):
    response = requests.get(url, headers=HEADERS, timeout=20)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")

    now = datetime.now(MYT)
    events = []
    for block in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(block.string or "")
        except json.JSONDecodeError:
            continue
        for item in data if isinstance(data, list) else [data]:
            if not isinstance(item, dict) or not str(item.get("@type", "")).endswith("Event"):
                continue  # breadcrumbs and other non-event data
            if "Online" in str(item.get("eventAttendanceMode", "")):
                continue  # online events are listed on every city page, not just Malaysia's

            raw_start = parse_jsonld_time(item["startDate"])
            raw_end = parse_jsonld_time(item.get("endDate") or item["startDate"])
            all_day = (raw_start.hour, raw_start.minute) == (0, 0) and (raw_end.hour, raw_end.minute) == (0, 0)
            if all_day:  # dates given as midnight UTC really mean whole days
                start = datetime(raw_start.year, raw_start.month, raw_start.day, tzinfo=MYT)
                end = datetime(raw_end.year, raw_end.month, raw_end.day, 23, 59, tzinfo=MYT)  # end date is inclusive here
            else:
                start, end = raw_start.astimezone(MYT), raw_end.astimezone(MYT)
            if end < now:
                continue  # already finished

            place = item.get("location") if isinstance(item.get("location"), dict) else {}
            events.append({
                "uid": item.get("url") or item["name"],
                "title": item["name"],
                "start": start,
                "end": end,
                "all_day": all_day,
                "location": place.get("name"),
                "link": item.get("url"),
                "host": None,
                "description": item.get("description", ""),
                "topic": topic_from_text(item.get("description", "")),
            })
    return events

CLOUDJOI_CACHE = Path(".cache/cloudjoi")
DETAIL_CATEGORIES = {"Music", "Concert", "Event", "Exhibition"}  # vague categories worth reading the event page for


def cloudjoi_page_summary(link):
    """The event's own summary, read once from its page and then kept forever."""
    cache_file = CLOUDJOI_CACHE / f"{hashlib.sha256(link.encode('utf-8')).hexdigest()}.txt"
    if cache_file.exists():
        return html.unescape(cache_file.read_text(encoding="utf-8"))
    time.sleep(1)  # be polite: at most one page per second
    try:
        response = requests.get(link, headers=HEADERS, timeout=20)
        response.raise_for_status()
    except requests.RequestException:
        return ""  # one unreadable page shouldn't stop the others; not cached, so it's retried next time
    soup = BeautifulSoup(response.text, "html.parser")
    tag = soup.find("meta", attrs={"name": "description"}) or soup.find("meta", attrs={"property": "og:description"})
    summary = " ".join((tag.get("content") or "").split()) if tag else ""
    CLOUDJOI_CACHE.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(summary, encoding="utf-8")
    return html.unescape(summary)

def fetch_cloudjoi_events(url):
    response = requests.get(url, headers=HEADERS, timeout=20)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    tag = soup.find("script", id="__NEXT_DATA__")
    if not tag:
        raise ValueError("CloudJoi page has no embedded data - the site may have changed")

    queries = json.loads(tag.string)["props"]["pageProps"]["dehydratedState"]["queries"]
    blocks = next((q["state"]["data"] for q in queries if "theatron.home-blocks" in str(q.get("queryKey"))), [])

    now = datetime.now(MYT)
    events, seen = [], set()
    for block in blocks:
        if block.get("type") != "events":
            continue  # skip sections that list venues, organisers or categories
        for item in block.get("items") or []:
            if item.get("id") in seen:
                continue  # the same event appears in several homepage sections
            seen.add(item.get("id"))

            start = datetime.fromisoformat(item["starts_at"]).astimezone(MYT)
            end = datetime.fromisoformat(item.get("ends_at") or item["starts_at"]).astimezone(MYT)
            if end < now:
                continue  # already finished

            venues = item.get("venues") or []
            in_person = [v["name"] for v in venues if v.get("type") == "offline" and v.get("name")]
            location = in_person[0] if in_person else ("Online" if venues else None)

            prices = item.get("prices") or []
            symbol = (item.get("currency") or {}).get("symbol", "RM")
            if not prices:
                price = None
            elif min(prices) == 0:
                price = "Free"
            else:
                price = f"From {symbol}{min(prices):g}"

            categories = ", ".join(item.get("categories") or [])
            genres = ", ".join(item.get("genres") or [])
            link = f"https://www.cloudjoi.com/shows/{item['slug']}"
            description = f"Category: {categories}. Genres: {genres}. Venue: {location or 'unknown'}."
            if set(item.get("categories") or []) & DETAIL_CATEGORIES:
                summary = cloudjoi_page_summary(link)
                if summary:
                    description += f" About: {summary}"
            events.append({
                "uid": f"cloudjoi-{item.get('id')}",
                "title": item["title"].strip(),
                "start": start,
                "end": end,
                "all_day": False,
                "location": location,
                "link": link,
                "host": None,
                "price": price,
                "description": description,
            })
    return events

MWO_CACHE = Path(".cache/mwo")
MWO_MAX_AGE = timedelta(days=7)  # dates can change (e.g. tentative -> confirmed), so re-read pages weekly


def jsonld_items(html):
    soup = BeautifulSoup(html, "html.parser")
    for block in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(block.string or "")
        except json.JSONDecodeError:
            continue
        items = data if isinstance(data, list) else data.get("@graph", [data])
        yield from (item for item in items if isinstance(item, dict))


def jsonld_times(item):
    """Start, end and whether it's all-day, from a JSON-LD event with or without times."""
    raw_start = item["startDate"]
    raw_end = item.get("endDate") or raw_start
    if len(raw_start) == 10:  # a plain date like 2026-12-10 means a whole-day event
        first, last = date.fromisoformat(raw_start), date.fromisoformat(raw_end[:10])
        start = datetime(first.year, first.month, first.day, tzinfo=MYT)
        end = datetime(last.year, last.month, last.day, 23, 59, tzinfo=MYT)
        return start, end, True
    start = datetime.fromisoformat(raw_start).astimezone(MYT)
    if len(raw_end) == 10:
        last = date.fromisoformat(raw_end)
        end = datetime(last.year, last.month, last.day, 23, 59, tzinfo=MYT)
    else:
        end = datetime.fromisoformat(raw_end).astimezone(MYT)
    return start, end, False


def mwo_event_page(link):
    """One Malaysia What's On event page, cached for a week."""
    cache_file = MWO_CACHE / f"{hashlib.sha256(link.encode('utf-8')).hexdigest()}.json"
    if cache_file.exists():
        cached = json.loads(cache_file.read_text(encoding="utf-8"))
        if datetime.now(MYT) - datetime.fromisoformat(cached["fetched"]) < MWO_MAX_AGE:
            return cached
    time.sleep(1)  # be polite: at most one page per second
    try:
        response = requests.get(link, headers=HEADERS, timeout=20)
        response.raise_for_status()
    except requests.RequestException:
        return None  # not cached, so it's retried next time
    event = next((i for i in jsonld_items(response.text) if "Event" in str(i.get("@type"))), None)
    page_text = BeautifulSoup(response.text, "html.parser").get_text(" ").lower()
    result = {
        "fetched": datetime.now(MYT).isoformat(),
        "event": event,
        "confirmed": "confirmed date" in page_text,  # tentative pages never say this
    }
    MWO_CACHE.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return result


def fetch_mwo_events(url):
    response = requests.get(url, headers=HEADERS, timeout=20)
    response.raise_for_status()
    links = []
    for item in jsonld_items(response.text):
        if item.get("@type") == "ItemList":
            links += [x["url"] for x in item.get("itemListElement", []) if x.get("url")]

    now = datetime.now(MYT)
    events = []
    for link in links:
        page = mwo_event_page(link)
        if not page or not page["event"] or not page["confirmed"]:
            continue  # unreadable, no event data, or only a guessed (tentative) date
        item = page["event"]
        try:
            start, end, all_day = jsonld_times(item)
        except (KeyError, ValueError):
            continue  # dates missing or unreadable
        if end < now:
            continue
        place = item.get("location") if isinstance(item.get("location"), dict) else {}
        address = place.get("address") if isinstance(place.get("address"), dict) else {}
        location = ", ".join(p for p in [place.get("name"), address.get("addressLocality")] if p) or None
        events.append({
            "uid": link,
            "title": item["name"],
            "start": start,
            "end": end,
            "all_day": all_day,
            "location": location,
            "link": link,
            "host": None,
            "description": f"Type: {item.get('@type')}. {item.get('description', '')}",
        })
    return events

def klec_time(event, field):
    """Event time in Malaysia time; the API gives UTC times too, which are the safest to convert."""
    utc = event.get(f"utc_{field}")
    if utc:
        return datetime.fromisoformat(utc + "+00:00").astimezone(MYT)
    return datetime.fromisoformat(event[field]).replace(tzinfo=MYT)


def fetch_klec_events(url, headers=HEADERS):
    """KL Events Calendar: a WordPress events plugin with a public JSON list of upcoming events."""
    items, next_url, params = [], url, {"per_page": 50}
    for _ in range(5):  # at most 5 pages, so a site change can't make us loop forever
        response = requests.get(next_url, params=params, headers=headers, timeout=20)
        response.raise_for_status()
        data = response.json()
        items += data.get("events", [])
        next_url, params = data.get("next_rest_url"), None  # the next page's link already has its settings
        if not next_url:
            break

    now = datetime.now(MYT)
    events = []
    for e in items:
        try:
            start, end = klec_time(e, "start_date"), klec_time(e, "end_date")
        except (KeyError, ValueError):
            continue  # dates missing or unreadable
        if end < now:
            continue
        venue = e.get("venue") if isinstance(e.get("venue"), dict) else {}
        location = ", ".join(p for p in [html.unescape(venue.get("venue") or ""), venue.get("city")] if p) or None
        categories = ", ".join(html.unescape(c.get("name", "")) for c in e.get("categories", []))
        about = BeautifulSoup(e.get("excerpt") or e.get("description") or "", "html.parser").get_text(" ")
        about = " ".join(html.unescape(about).split())[:400]
        events.append({
            "uid": e.get("url") or e.get("id"),
            "title": html.unescape(e["title"]).strip(),
            "start": start,
            "end": end,
            "all_day": bool(e.get("all_day")),
            "location": location,
            "link": e.get("url"),
            "host": None,
            "description": f"Category: {categories or 'none'}. About: {about}",
            "categories": categories,
        })
    return events


# Says honestly who is reading, with a link back to the site
BOT_HEADERS = {"User-Agent": "WhatsOnMalaysiaBot/1.0 (+https://ikhwan-events-helper.vercel.app)"}


def fetch_whatsonkl_events(url):
    """WhatsOnKL uses the same WordPress events plugin as KL Events Calendar. Its robots.txt asks AI tools
    not to use its content, so this reader names itself honestly and its events are sorted by code
    (code_sort.py), never by Gemini."""
    return fetch_klec_events(url, headers=BOT_HEADERS)