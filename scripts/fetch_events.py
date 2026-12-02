#!/usr/bin/env python3
"""Fetch Tashkent hackathons from public sources and write events.json.

Sources:
  - hackathons.uz        listing + each event page's schema.org Event data
  - choyxona.tech        Uzbekistan events list (schema.org ItemList)
  - Telegram channels    public web previews (t.me/s/<channel>), keyword match only

Standard library only. Each source fails on its own without stopping the others.
"""
import html
import json
import re
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone

UA = "Mozilla/5.0 (compatible; tashkent-hackathons-bot/1.0; +https://github.com/baxromovsalohiddin/tashkent-hackathons)"
TZ = timezone(timedelta(hours=5))
NOW = datetime.now(TZ)

TASHKENT = re.compile(r"tashkent|toshkent|ташкент|тошкент", re.I)
HACK = re.compile(
    r"hackathon|hakaton|xakaton|хакатон|ideathon|идеатон|game ?jam|геймджем|\bctf\b|capture the flag|"
    r"buildathon|datathon|датaтон|codefest|code cup|startup weekend|pitch battle|"
    r"olympiad|олимпиад|challenge|чемпионат|championship|competition|конкурс|tanlov",
    re.I,
)
OTHER_CITY = re.compile(
    r"samar[qk]and|самарканд|bu[xkh]ara|бухар|namangan|наманган|andijan|andijon|андижан|farg.?ona|fergana|фергана|"
    r"nukus|нукус|qar[sşš]h?i|карши|termiz|termez|термез|urgan?ch|urgench|ургенч|navoi|navoiy|навои|jizza[xk]|джизак|"
    r"almaty|алматы|astana|астана|bishkek|бишкек|karaganda|караганд|dushanbe|душанбе|moscow|москв",
    re.I,
)
TG_CHANNELS = ["startupchoyxona", "startup_choyxona", "startupbaseuz", "hackathoncy"]


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en,ru;q=0.8"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def text(s):
    s = re.sub(r"<br\s*/?>", "\n", s or "")
    s = re.sub(r"<[^>]+>", "", s)
    return html.unescape(html.unescape(s)).strip()


def ld_json(page):
    out = []
    for m in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', page, re.S):
        try:
            out.append(json.loads(m.group(1)))
        except ValueError:
            pass
    return out


def walk(obj):
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from walk(v)


def iso(s):
    """Parse an ISO date or datetime into a Tashkent date string."""
    if not s:
        return None
    try:
        if len(s) == 10:
            return s
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=TZ)
        return d.astimezone(TZ).date().isoformat()
    except ValueError:
        return None


def clean_name(n):
    n = re.sub(r"^[\W_]+", "", n or "", flags=re.U)  # leading emoji/flags
    return re.sub(r"\s+", " ", n).strip()


# ---------- hackathons.uz ----------
def hackathons_uz():
    page = get("https://hackathons.uz/en/")
    events = []
    cards = re.split(r'<div class="card__wrapper', page)[1:]
    for c in cards:
        m = re.search(r'href="(/en/event/\?id=(\d+))"', c)
        if not m:
            continue
        status = text((re.search(r'card__status-text">(.*?)</p>', c, re.S) or [None, ""])[1])
        if status.lower().startswith("closed"):
            continue
        url = "https://hackathons.uz" + m.group(1)
        site = (re.search(r'card__website-link" href="([^"]+)"', c) or [None, url])[1]
        try:
            detail = get(url)
            time.sleep(0.5)
        except Exception as e:  # noqa: BLE001
            print("hackathons.uz detail failed", url, e, file=sys.stderr)
            continue
        ev = next((o for d in ld_json(detail) for o in walk(d) if o.get("@type") == "Event"), None)
        if not ev:
            continue
        name = clean_name(html.unescape(ev.get("name", "")))
        desc = html.unescape(ev.get("description", ""))
        meta = text((re.search(r'<meta name="description" content="([^"]*)"', detail) or [None, ""])[1])
        blob = " ".join([name, desc, meta])
        if not TASHKENT.search(blob):
            continue
        events.append({
            "n": name, "s": iso(ev.get("startDate")), "e": iso(ev.get("endDate")) or iso(ev.get("startDate")),
            "city": "Tashkent", "u": site if site.startswith("http") else url, "src": "hackathons.uz",
            "srcUrl": url, "note": (desc[:220] + "…") if len(desc) > 220 else desc, "status": status,
        })
    return events


# ---------- choyxona.tech ----------
def choyxona():
    page = get("https://choyxona.tech/en/events/uzbekistan/")
    events = []
    for d in ld_json(page):
        for o in walk(d):
            if o.get("@type") != "Event":
                continue
            name = clean_name(o.get("name", ""))
            loc = json.dumps(o.get("location", {}), ensure_ascii=False)
            if not HACK.search(name):
                continue
            if not (TASHKENT.search(name) or TASHKENT.search(loc)):
                continue
            events.append({
                "n": name, "s": iso(o.get("startDate")), "e": iso(o.get("endDate")) or iso(o.get("startDate")),
                "city": "Tashkent", "u": o.get("url", ""), "src": "Startup Choyxona", "srcUrl": o.get("url", ""),
                "note": "", "status": "",
            })
    return events


# ---------- Telegram public previews ----------
def telegram():
    posts = []
    cutoff = NOW - timedelta(days=45)
    for ch in TG_CHANNELS:
        try:
            page = get(f"https://t.me/s/{ch}")
            time.sleep(0.5)
        except Exception as e:  # noqa: BLE001
            print("telegram failed", ch, e, file=sys.stderr)
            continue
        for block in page.split('class="tgme_widget_message_wrap')[1:]:
            post = re.search(r'data-post="([^"]+)"', block)
            body = re.search(r'tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', block, re.S)
            when = re.search(r'<time datetime="([^"]+)"', block)
            if not (post and body and when):
                continue
            t = text(body.group(1))
            try:
                dt = datetime.fromisoformat(when.group(1)).astimezone(TZ)
            except ValueError:
                continue
            if dt < cutoff or not HACK.search(t):
                continue
            if OTHER_CITY.search(t) and not TASHKENT.search(t):
                continue
            first = t.split("\n", 1)[0]
            posts.append({
                "ch": ch, "u": "https://t.me/" + post.group(1), "d": dt.date().isoformat(),
                "title": clean_name(first)[:140], "text": re.sub(r"\s+", " ", t)[:320],
            })
    posts.sort(key=lambda p: p["d"], reverse=True)
    seen, out = set(), []
    for p in posts:  # same announcement is often reposted across channels
        k = re.sub(r"\W+", "", p["title"].lower())[:40]
        if k in seen:
            continue
        seen.add(k)
        out.append(p)
    return out[:30]


def key(n):
    n = re.sub(r"\b(20\d\d|tashkent|toshkent|ташкенте?|in|в|the)\b", "", n.lower())
    return re.sub(r"\W+", "", n)[:28]


def main():
    out = {"updated": NOW.isoformat(timespec="minutes"), "events": [], "posts": [], "errors": []}
    seen = set()
    for name, fn in [("hackathons.uz", hackathons_uz), ("choyxona.tech", choyxona)]:
        try:
            for e in fn():
                if not e["s"] or not e["e"]:
                    continue
                if e["e"] < (NOW - timedelta(days=1)).date().isoformat():
                    continue
                k = key(e["n"])
                if k in seen:
                    continue
                seen.add(k)
                out["events"].append(e)
        except Exception as ex:  # noqa: BLE001
            out["errors"].append(f"{name}: {ex}")
    try:
        out["posts"] = telegram()
    except Exception as ex:  # noqa: BLE001
        out["errors"].append(f"telegram: {ex}")
    out["events"].sort(key=lambda e: e["s"])
    with open("events.json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f"{len(out['events'])} events, {len(out['posts'])} posts, errors: {out['errors']}")


if __name__ == "__main__":
    main()
