#!/usr/bin/env python3
"""
PadelRadar live Swedish padel event aggregator.
Fetches upcoming tournaments & club events across Sweden from:
  1. RankedIn (public JSON calendar API)
  2. MATCHi (public activity search across Swedish hubs)
  3. Playtomic (public Swedish club competition pages)
  4. Court22 / C22 (public sitemap + Swedish venue pages)
"""

from __future__ import annotations

import concurrent.futures
import html
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
DATA_FILE = ROOT_DIR / "data" / "events.json"
PLAYTOMIC_CLUBS_FILE = SCRIPT_DIR / "playtomic_clubs.json"

sys.path.insert(0, str(SCRIPT_DIR))
from sweden_geo import resolve_location  # noqa: E402

TZ = ZoneInfo("Europe/Stockholm")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "sv-SE,sv;q=0.9,en;q=0.8",
}

SWEDISH_MONTHS = {
    "januari": 1, "jan": 1,
    "februari": 2, "feb": 2,
    "mars": 3, "mar": 3,
    "april": 4, "apr": 4,
    "maj": 5,
    "juni": 6, "jun": 6,
    "juli": 7, "jul": 7,
    "augusti": 8, "aug": 8,
    "september": 9, "sep": 9, "sept": 9,
    "oktober": 10, "okt": 10,
    "november": 11, "nov": 11,
    "december": 12, "dec": 12,
}

# 23 major Swedish hubs covering the entire country for MATCHi geo-search
MATCHI_HUBS = [
    ("Stockholm", 59.3293, 18.0686),
    ("Göteborg", 57.7089, 11.9746),
    ("Malmö", 55.6050, 13.0038),
    ("Uppsala", 59.8586, 17.6389),
    ("Linköping", 58.4108, 15.6214),
    ("Örebro", 59.2753, 15.2134),
    ("Västerås", 59.6099, 16.5448),
    ("Helsingborg", 56.0465, 12.6945),
    ("Jönköping", 57.7826, 14.1618),
    ("Norrköping", 58.5877, 16.1924),
    ("Umeå", 63.8258, 20.2630),
    ("Gävle", 60.6749, 17.1413),
    ("Borås", 57.7210, 12.9401),
    ("Karlstad", 59.3793, 13.5036),
    ("Växjö", 56.8790, 14.8059),
    ("Sundsvall", 62.3908, 17.3069),
    ("Luleå", 65.5848, 22.1567),
    ("Kalmar", 56.6634, 16.3568),
    ("Halmstad", 56.6745, 12.8578),
    ("Visby", 57.6348, 18.2948),
    ("Östersund", 63.1792, 14.6357),
    ("Skövde", 58.3903, 13.8461),
    ("Falun", 60.6065, 15.6355),
]


def make_session() -> requests.Session:
    s = requests.Session()
    s.headers.update(HEADERS)
    adapter = requests.adapters.HTTPAdapter(pool_connections=20, pool_maxsize=20, max_retries=1)
    s.mount("https://", adapter)
    s.mount("http://", adapter)
    return s


def classify_category(title: str, source: str, hint: str = "") -> str:
    t = f"{title} {hint}".lower()
    if "americano" in t:
        return "Americano"
    if "mexicano" in t:
        return "Mexicano"
    if any(k in t for k in ("vinnarbana", "king of the court", "queen of the court", "vinnarspel", "beat the box")):
        return "Vinnarbana"
    if any(k in t for k in ("seriespel", "gruppspel", "veckocup", "liga", "league", "division", "stege", "serie ")):
        return "Liga"
    if source == "RankedIn" or any(
        k in t
        for k in (
            "turnering", "tournament", " open", "open ", "cup", "spt", "mästerskap",
            "tävling", "mellandags", "tour", "championship", "klass ", "b/c/d", "sm ",
        )
    ):
        return "Turnering"
    if any(
        k in t
        for k in (
            "träning", "kurs", "clinic", "nybörjar", "teknik", "coach",
            "privatträning", "pt-pass", "pt pass", "personlig träning", "junior", "barn", "ungdom", "skola", "läger",
        )
    ):
        return "Träning / Event"
    if any(
        k in t
        for k in (
            "open play", "öppet spel", "social", "drop-in", "drop in", "frukost",
            "lunch", "morgon", "after work", "afterwork", "aw ", "senior",
            "fredags", "lördags", "söndags", "kvälls", "mix", "dam", "herr", "matchspel",
        )
    ):
        return "Öppet spel"
    return "Öppet spel" if source in ("MATCHi", "Court22", "Playtomic") else "Turnering"


def clean_text(s: Optional[str]) -> str:
    if not s:
        return ""
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


# ---------------------------------------------------------------------------
# 1. RankedIn
# ---------------------------------------------------------------------------
def fetch_rankedin(session: requests.Session) -> List[Dict[str, Any]]:
    events: List[Dict[str, Any]] = []
    seen: set[int] = set()
    state_map = {
        1: "Anmälan öppen",
        2: "Anmälan stängd",
        3: "Lottad",
        4: "Pågår",
        7: "Pågår / Stängd",
    }

    for offset in range(0, 250, 50):
        url = (
            f"https://api.rankedin.com/v1/calendar/GetEventsAsync"
            f"?from={offset}&take=50&country=152&sport=5&eventType=0&eventState=0"
            f"&startDate=&endDate=&calendarAgeGroups=0&calendarDateFilter=1&calendarOrganization=0"
        )
        r = session.get(url, timeout=15)
        r.raise_for_status()
        batch = r.json()
        if not isinstance(batch, list) or not batch:
            break

        for item in batch:
            eid = item.get("EventId")
            if not eid or eid in seen:
                continue
            seen.add(eid)

            title = clean_text(item.get("EventName"))
            start_raw = item.get("StartDate") or ""
            end_raw = item.get("EndDate") or ""
            if not title or not start_raw:
                continue

            try:
                dt_start = datetime.fromisoformat(start_raw).replace(tzinfo=TZ)
            except ValueError:
                continue
            dt_end = None
            if end_raw:
                try:
                    dt_end = datetime.fromisoformat(end_raw).replace(tzinfo=TZ)
                except ValueError:
                    dt_end = None

            address = clean_text(item.get("Address"))
            org = clean_text(item.get("OrganisationName"))
            club = org if org and org.lower() != "spf padel ranking" else (address.split(",")[0] if address else org or "RankedIn")
            hint_text = f"{title} {org} {address}"
            # Common Swedish venue street/club hints when RankedIn omits city
            for kw, fallback_city in [
                ("prästkragens", "Saltsjö-Boo"), ("uno ", "Saltsjö-Boo"), ("bon padel", "Göteborg"),
                ("lundatorpsvägen", "Skövde"), ("silovägen", "Järfälla"), ("terminalspåret", "Stockholm"),
                ("frihamnen", "Stockholm"), ("arlandastad", "Märsta"), ("good to great", "Danderyd"),
                ("dif ", "Stockholm"), ("smk ", "Uppsala"), ("slakthus", "Stockholm"),
            ]:
                if kw in hint_text.lower():
                    hint_text += f" {fallback_city}"
            city, region, lat, lng = resolve_location(address=address, club=hint_text)

            ev_url = item.get("EventUrl") or f"/tournament/{eid}"
            if ev_url.startswith("/"):
                ev_url = "https://www.rankedin.com" + ev_url

            status = state_map.get(item.get("EventState"), "")
            events.append({
                "id": f"rankedin-{eid}",
                "source": "RankedIn",
                "title": title,
                "category": classify_category(title, "RankedIn"),
                "start": dt_start.isoformat(),
                "end": dt_end.isoformat() if dt_end else None,
                "club": club,
                "city": city,
                "region": region,
                "lat": round(lat, 5) if lat is not None else None,
                "lng": round(lng, 5) if lng is not None else None,
                "level": None,
                "spotsTaken": None,
                "spotsTotal": None,
                "price": None,
                "status": status or None,
                "url": ev_url,
            })

        if len(batch) < 50:
            break

    return events


# ---------------------------------------------------------------------------
# 2. MATCHi
# ---------------------------------------------------------------------------
def _fetch_matchi_hub_day(
    session: requests.Session, hub_name: str, lat: float, lng: float, date_str: str
) -> List[Dict[str, Any]]:
    url = (
        f"https://www.matchi.se/activities"
        f"?sportIds=5&startDate={date_str}&lat={lat}&lng={lng}&offset=0&lang=sv"
    )
    try:
        r = session.get(url, timeout=14)
        if r.status_code != 200:
            return []
    except Exception:
        return []

    soup = BeautifulSoup(r.text, "html.parser")
    out: List[Dict[str, Any]] = []

    for row in soup.select("div.row"):
        fac_box = row.select_one("div.facility-info-text")
        act_box = row.select_one("div.activity-container")
        if not fac_box or not act_box:
            continue

        fac_link = fac_box.select_one("h4 a")
        club = clean_text(fac_link.get_text()) if fac_link else ""
        city_p = fac_box.select_one("p")
        city_raw = clean_text(city_p.get_text()) if city_p else ""

        title_a = act_box.select_one("h4 a")
        if not title_a:
            continue
        title = clean_text(title_a.get_text())
        if re.search(r"\b(bollmaskin|ball\s*machine|racket\s*hyra|banhyra)\b", title, re.I):
            continue
        href = title_a.get("href") or ""
        full_url = f"https://www.matchi.se{href}" if href.startswith("/") else href
        act_id_match = re.search(r"ClassActivity-(\d+)", href)
        act_id = act_id_match.group(1) if act_id_match else re.sub(r"[^a-z0-9]", "", title.lower())[:24]

        level_el = act_box.select_one("div.activity-level span")
        level = None
        if level_el:
            lv = clean_text(level_el.get_text()).replace("Spelnivå:", "").strip()
            if lv and lv != "-":
                level = lv

        city, region, elat, elng = resolve_location(city=city_raw, club=club)
        # Keep only Sweden (filters out Norway/Denmark/Finland spillover from border hubs)
        if not region:
            continue

        for occ in act_box.select("table.activity-occasions tr.activity-occasion"):
            tds = occ.find_all("td")
            if not tds:
                continue
            time_strong = tds[0].find("strong")
            date_small = tds[0].find("small")
            if not time_strong or not date_small:
                continue
            time_txt = clean_text(time_strong.get_text())
            d_txt = clean_text(date_small.get_text())
            tm = re.match(r"(\d{1,2}:\d{2})\s*-\s*(\d{1,2}:\d{2})", time_txt)
            if not tm or not re.match(r"\d{4}-\d{2}-\d{2}", d_txt):
                continue

            try:
                dt_start = datetime.fromisoformat(f"{d_txt}T{tm.group(1)}:00").replace(tzinfo=TZ)
                dt_end = datetime.fromisoformat(f"{d_txt}T{tm.group(2)}:00").replace(tzinfo=TZ)
            except ValueError:
                continue

            spots_taken = spots_total = None
            part_el = occ.select_one("span.participation")
            if part_el:
                pm = re.search(r"(\d+)\s*/\s*(\d+)", part_el.get_text())
                if pm:
                    spots_taken, spots_total = int(pm.group(1)), int(pm.group(2))

            price = None
            if len(tds) >= 3:
                p_txt = clean_text(tds[2].get_text())
                pm2 = re.search(r"(\d[\d\s]*)\s*(SEK|kr)", p_txt, re.I)
                if pm2:
                    price = f"{pm2.group(1).replace(' ', '')} kr"
                elif "gratis" in p_txt.lower() or p_txt == "0":
                    price = "Gratis"

            out.append({
                "id": f"matchi-{act_id}-{d_txt}-{tm.group(1).replace(':', '')}",
                "source": "MATCHi",
                "title": title,
                "category": classify_category(title, "MATCHi"),
                "start": dt_start.isoformat(),
                "end": dt_end.isoformat(),
                "club": club or "MATCHi-klubb",
                "city": city,
                "region": region,
                "lat": round(elat, 5) if elat is not None else None,
                "lng": round(elng, 5) if elng is not None else None,
                "level": level,
                "spotsTaken": spots_taken,
                "spotsTotal": spots_total,
                "price": price,
                "status": "Fullbokad" if (spots_total and spots_taken is not None and spots_taken >= spots_total) else None,
                "url": full_url,
            })

    return out


def fetch_matchi(session: requests.Session) -> List[Dict[str, Any]]:
    today = datetime.now(TZ).date()
    # Query 8 days ahead (today .. +7 days) across all 23 hubs
    tasks = []
    for day_offset in range(0, 8):
        d_str = (today + timedelta(days=day_offset)).isoformat()
        for hub_name, hlat, hlng in MATCHI_HUBS:
            tasks.append((hub_name, hlat, hlng, d_str))

    dedup: Dict[str, Dict[str, Any]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
        futs = [ex.submit(_fetch_matchi_hub_day, session, h, la, ln, d) for h, la, ln, d in tasks]
        for f in concurrent.futures.as_completed(futs):
            for ev in f.result():
                dedup[ev["id"]] = ev

    return list(dedup.values())


# ---------------------------------------------------------------------------
# 3. Playtomic
# ---------------------------------------------------------------------------
def _parse_swedish_pt_date(text: str, now: datetime) -> Optional[datetime]:
    # Example: "fredag 25 december | 12:00h" or "söndag 3 januari | 10:00h"
    m = re.search(r"(\d{1,2})\s+([a-zåäö]+)\s*\|\s*(\d{1,2}):(\d{2})", text.lower())
    if not m:
        return None
    day = int(m.group(1))
    month = SWEDISH_MONTHS.get(m.group(2))
    if not month:
        return None
    hour, minute = int(m.group(3)), int(m.group(4))
    year = now.year
    # Year rollover (e.g. Dec -> Jan)
    if month < now.month - 1:
        year += 1
    try:
        return datetime(year, month, day, hour, minute, tzinfo=TZ)
    except ValueError:
        return None


def _fetch_playtomic_club(session: requests.Session, slug: str, now: datetime) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    comp_types = [
        ("tournaments", "Turnering"),
        ("open-plays", "Öppet spel"),
        ("leagues", "Liga"),
    ]
    for path_seg, hint in comp_types:
        url = f"https://playtomic.com/sv/clubs/{slug}/competitions/{path_seg}"
        try:
            r = session.get(url, timeout=12)
            if r.status_code != 200:
                continue
        except Exception:
            continue

        soup = BeautifulSoup(r.text, "html.parser")
        cards = soup.select('div[data-slot="card"]')
        if not cards:
            continue

        # Club title fallback from h1
        h1 = soup.find("h1")
        h1_club = clean_text(h1.get_text()).replace("Tävlingar på ", "").replace("Turneringar på ", "").strip() if h1 else slug

        for idx, card in enumerate(cards):
            card_text = clean_text(card.get_text(" | "))
            # Skip non-Swedish currencies
            if re.search(r"[€£$]|\b(EUR|GBP|USD|ZAR|DKK|NOK)\b", card_text):
                continue

            ps = [clean_text(p.get_text()) for p in card.find_all("p") if clean_text(p.get_text())]
            date_str = next((p for p in ps if "|" in p and re.search(r"\d{1,2}:\d{2}", p)), "")
            dt_start = _parse_swedish_pt_date(date_str, now)
            if not dt_start:
                continue

            # Title is typically right after date_str in ps
            title = ""
            if date_str in ps:
                di = ps.index(date_str)
                if di + 1 < len(ps):
                    title = ps[di + 1]
            if not title:
                continue

            # Duration (e.g. "120 min")
            dt_end = None
            dm = re.search(r"(\d+)\s*min", card_text)
            if dm:
                dt_end = dt_start + timedelta(minutes=int(dm.group(1)))

            # Level (e.g. "0 – 7" or "1.5 - 3.5")
            level = None
            lm = re.search(r"\b(\d+(?:[.,]\d+)?\s*[–-]\s*\d+(?:[.,]\d+)?)\b", card_text)
            if lm:
                level = lm.group(1)

            # Spots (e.g. "17/32")
            spots_taken = spots_total = None
            sm = re.search(r"\b(\d+)\s*/\s*(\d+)\b", card_text)
            if sm:
                spots_taken, spots_total = int(sm.group(1)), int(sm.group(2))

            # Price (e.g. "140 kr" or "150 SEK")
            price = None
            pm = re.search(r"(\d[\d\s]*)\s*(kr|SEK)\b", card_text, re.I)
            if pm:
                price = f"{pm.group(1).replace(' ', '')} kr"

            # Direct link if present
            a_link = card.select_one('a[data-slot="card-link"]') or card.find("a", href=True)
            ev_url = url
            if a_link and a_link.get("href"):
                href = a_link["href"]
                ev_url = f"https://playtomic.com{href}" if href.startswith("/") else href

            # City & club: often the last few <p> tags or spans
            club = h1_club
            city_guess = ""
            # In Playtomic cards, club & city appear near the bottom
            for p_txt in reversed(ps):
                if p_txt == title or p_txt == date_str or re.search(r"kr|SEK|/|\d+:\d+", p_txt):
                    continue
                if not city_guess and len(p_txt) < 40 and p_txt.lower() != club.lower():
                    city_guess = p_txt
                    break

            city, region, elat, elng = resolve_location(city=city_guess, club=f"{club} {slug.replace('-', ' ')}")
            if not region:
                # Verify it's actually Sweden
                if "kr" not in (price or "").lower() and "sv" not in url:
                    continue

            ev_id = f"playtomic-{slug}-{path_seg}-{dt_start.strftime('%Y%m%d%H%M')}-{idx}"
            out.append({
                "id": ev_id,
                "source": "Playtomic",
                "title": title,
                "category": classify_category(title, "Playtomic", hint=hint),
                "start": dt_start.isoformat(),
                "end": dt_end.isoformat() if dt_end else None,
                "club": club,
                "city": city,
                "region": region,
                "lat": round(elat, 5) if elat is not None else None,
                "lng": round(elng, 5) if elng is not None else None,
                "level": level,
                "spotsTaken": spots_taken,
                "spotsTotal": spots_total,
                "price": price,
                "status": "Fullbokad" if (spots_total and spots_taken is not None and spots_taken >= spots_total) else None,
                "url": ev_url,
            })

    return out


def fetch_playtomic(session: requests.Session) -> List[Dict[str, Any]]:
    slugs: List[str] = []
    if PLAYTOMIC_CLUBS_FILE.exists():
        slugs = json.loads(PLAYTOMIC_CLUBS_FILE.read_text(encoding="utf-8"))

    now = datetime.now(TZ)
    dedup: Dict[str, Dict[str, Any]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
        futs = [ex.submit(_fetch_playtomic_club, session, slug, now) for slug in slugs]
        for f in concurrent.futures.as_completed(futs):
            for ev in f.result():
                key = f"{ev['club'].lower()}|{ev['title'].lower()}|{ev['start']}"
                dedup[key] = ev

    return list(dedup.values())


# ---------------------------------------------------------------------------
# 4. Court22 (C22)
# ---------------------------------------------------------------------------
def _fetch_court22_venue(session: requests.Session, venue_url: str) -> List[Dict[str, Any]]:
    try:
        r = session.get(venue_url, timeout=12)
        if r.status_code != 200:
            return []
    except Exception:
        return []

    raw = r.text
    if "share.court22.com/event/" not in raw:
        return []
    # Keep only Swedish venues (filters out UK/Spain venues in /sv/ sitemap)
    if '\\"countryCode\\":\\"SE\\"' not in raw and '"countryCode":"SE"' not in raw:
        return []

    soup = BeautifulSoup(raw, "html.parser")
    h1 = soup.find("h1")
    club = clean_text(h1.get_text()) if h1 else venue_url.rstrip("/").split("/")[-1].replace("-", " ").title()

    # Extract city / postalCode / street / lat / lon from Next.js RSC payload
    city_raw = ""
    postal = ""
    street = ""
    lat = lng = None

    for m_city in re.finditer(r'\\"city\\":\\"([^"\\]+)\\"', raw):
        cand = clean_text(m_city.group(1))
        if cand and cand.lower() not in ("stad", "city", "ort"):
            city_raw = cand
            break
    m_post = re.search(r'\\"postalCode\\":\\"([^"\\]+)\\"', raw)
    if m_post:
        postal = clean_text(m_post.group(1))
    m_street = re.search(r'\\"street\\":\\"([^"\\]+)\\"', raw)
    if m_street:
        street = clean_text(m_street.group(1))
    m_coord = re.search(r'\\"lat\\":(-?\d+\.\d+),\\"lon\\":(-?\d+\.\d+)', raw)
    if m_coord:
        try:
            la, ln = float(m_coord.group(1)), float(m_coord.group(2))
            if la != 0.0 and ln != 0.0:
                lat, lng = la, ln
        except ValueError:
            pass

    address = " ".join(x for x in [street, postal, city_raw] if x)
    city, region, elat, elng = resolve_location(city=city_raw, address=address, club=club, lat=lat, lng=lng)

    out: List[Dict[str, Any]] = []
    seen_ev: set[str] = set()
    for a in soup.find_all("a", href=re.compile(r"share\.court22\.com/event/")):
        href = a.get("href") or venue_url
        ev_uuid = href.rstrip("/").split("/")[-1]
        if ev_uuid in seen_ev:
            continue
        seen_ev.add(ev_uuid)

        h3 = a.find("h3")
        t_el = a.find("time")
        if not h3 or not t_el:
            continue
        title = clean_text(h3.get_text())
        dt_attr = t_el.get("datetime") or t_el.get("dateTime") or ""
        if not title or not dt_attr:
            continue

        try:
            dt_start = datetime.fromisoformat(dt_attr.replace("Z", "+00:00")).astimezone(TZ)
        except ValueError:
            continue

        # Parse end time from text like "22/12 14:30 - 16:00"
        dt_end = None
        t_txt = clean_text(t_el.get_text())
        em = re.search(r"-\s*(\d{1,2}):(\d{2})", t_txt)
        if em:
            eh, emin = int(em.group(1)), int(em.group(2))
            dt_end = dt_start.replace(hour=eh, minute=emin, second=0, microsecond=0)
            if dt_end <= dt_start:
                dt_end += timedelta(days=1)

        # Extract level if in title (e.g. "Nivå 6-7" or "Nivå 4+")
        level = None
        lm = re.search(r"niv[åa]\s*([0-9][0-9.,\s\-+–/]*)", title, re.I)
        if lm:
            level = lm.group(1).strip()

        out.append({
            "id": f"court22-{ev_uuid}",
            "source": "Court22",
            "title": title,
            "category": classify_category(title, "Court22"),
            "start": dt_start.isoformat(),
            "end": dt_end.isoformat() if dt_end else None,
            "club": club,
            "city": city,
            "region": region,
            "lat": round(elat, 5) if elat is not None else None,
            "lng": round(elng, 5) if elng is not None else None,
            "level": level,
            "spotsTaken": None,
            "spotsTotal": None,
            "price": None,
            "status": None,
            "url": href,
        })

    return out


def fetch_court22(session: requests.Session) -> List[Dict[str, Any]]:
    r = session.get("https://www.court22.com/sitemap.xml", timeout=15)
    r.raise_for_status()
    venue_urls = sorted(set(re.findall(r"https://www\.court22\.com/sv/venues/[^<\s]+", r.text)))

    events: List[Dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
        futs = [ex.submit(_fetch_court22_venue, session, u) for u in venue_urls]
        for f in concurrent.futures.as_completed(futs):
            events.extend(f.result())

    return events


# ---------------------------------------------------------------------------
# Main orchestrator
# ---------------------------------------------------------------------------
def load_previous_by_source() -> Dict[str, List[Dict[str, Any]]]:
    by_src: Dict[str, List[Dict[str, Any]]] = {}
    if not DATA_FILE.exists():
        return by_src
    try:
        data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        for ev in data.get("events", []):
            by_src.setdefault(ev.get("source", ""), []).append(ev)
    except Exception:
        pass
    return by_src



NON_PADEL_TITLE_RE = re.compile(
    r"(golf|inomhusgolf|trackman|golfsimulator|greenfee|vintertour|tennis|vuxentennis|"
    r"pickleball|squash|tjejsquash|badminton|bordtennis|pingis|boule|bowling|biljard|"
    r"dart\b|curling|crossfit|hyrox|yoga|pilates|spinning|cirkeltr[äa]ning|\bmma\b|"
    r"kl[äa]ttring|bollmaskin|mat\s*best[äa]ll)",
    re.I,
)
NON_PADEL_CLUB_RE = re.compile(
    r"(golf|tennis|squash|pickleball|badminton|bowling|crossfit|ridklubb|simhall)",
    re.I,
)


def is_non_padel_event(ev: Dict[str, Any]) -> bool:
    title = (ev.get("title") or "").strip()
    club = (ev.get("club") or "").strip()
    title_l = title.lower()
    club_l = club.lower()
    has_padel_in_title = "padel" in title_l

    # Explicit non-padel sport or non-play item in title
    if not has_padel_in_title and NON_PADEL_TITLE_RE.search(title):
        return True

    # Pure non-padel venue on multi-sport platforms (e.g. Court22 indoor golf / tennis clubs)
    if ev.get("source") == "Court22":
        if not has_padel_in_title and "padel" not in club_l and NON_PADEL_CLUB_RE.search(club):
            return True

    return False


def main() -> None:
    t0 = time.time()
    session = make_session()
    prev_by_source = load_previous_by_source()
    now = datetime.now(TZ)
    cutoff = now - timedelta(hours=2)

    fetchers = [
        ("RankedIn", fetch_rankedin),
        ("MATCHi", fetch_matchi),
        ("Playtomic", fetch_playtomic),
        ("Court22", fetch_court22),
    ]

    all_events: List[Dict[str, Any]] = []
    counts: Dict[str, int] = {}

    for name, fn in fetchers:
        st = time.time()
        try:
            evs = fn(session)
            if not evs and prev_by_source.get(name):
                print(f"[WARN] {name} returned 0 events; keeping previous cached events.")
                evs = prev_by_source[name]
            else:
                print(f"[OK] {name}: {len(evs)} events fetched in {time.time() - st:.1f}s")
        except Exception as exc:
            print(f"[ERR] {name} failed: {exc}; falling back to previous cache.")
            evs = prev_by_source.get(name, [])

        # Filter out past events and non-padel sports (golf, tennis, pickleball, squash, etc.)
        fresh = []
        dropped_non_padel = 0
        for ev in evs:
            if is_non_padel_event(ev):
                dropped_non_padel += 1
                continue
            try:
                dt = datetime.fromisoformat(ev["start"])
                if dt >= cutoff:
                    fresh.append(ev)
            except Exception:
                continue
        if dropped_non_padel:
            print(f"[FILTER] {name}: dropped {dropped_non_padel} non-padel events")

        counts[name] = len(fresh)
        all_events.extend(fresh)

    # Sort chronologically, then by title
    all_events.sort(key=lambda e: (e.get("start", ""), e.get("title", "")))

    geo_mapped = sum(1 for e in all_events if e.get("lat") is not None and e.get("region"))
    geo_pct = (100.0 * geo_mapped / len(all_events)) if all_events else 0.0

    payload = {
        "updatedAt": now.isoformat(),
        "totalEvents": len(all_events),
        "countsBySource": counts,
        "geoMappedPercent": round(geo_pct, 1),
        "events": all_events,
    }

    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    DATA_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"\nDone in {time.time() - t0:.1f}s: {len(all_events)} total events "
        f"({geo_mapped}/{len(all_events)} = {geo_pct:.1f}% geo-mapped). "
        f"Counts: {counts}"
    )


if __name__ == "__main__":
    main()
