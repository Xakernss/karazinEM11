#!/usr/bin/env python3
"""Бере дедлайни з експорту календаря Moodle (iCal) і зберігає homework.json.

Адреса експорту особиста (містить токен), тому лежить у секреті MOODLE_ICS_URL.
Репозиторій і журнали Actions публічні — адресу тут ніде не виводимо.
"""
import os, re, sys, json, html, datetime, urllib.request
from zoneinfo import ZoneInfo

KYIV = ZoneInfo("Europe/Kyiv")

def unescape(v):
    return re.sub(r"\\(.)", lambda m: " " if m[1] in "nN" else m[1], v)

def when(params, value):
    """DTSTART -> час за Києвом."""
    if "T" not in value:  # подія на весь день
        return datetime.datetime.strptime(value, "%Y%m%d").replace(hour=23, minute=59, tzinfo=KYIV)
    t = datetime.datetime.strptime(value.rstrip("Z"), "%Y%m%dT%H%M%S")
    if value.endswith("Z"):
        return t.replace(tzinfo=datetime.timezone.utc).astimezone(KYIV)
    m = re.search(r"TZID=([^;]+)", params)
    return t.replace(tzinfo=ZoneInfo(m[1].strip('"')) if m else KYIV).astimezone(KYIV)

def parse(text):
    text = re.sub(r"\r?\n[ \t]", "", text)  # склеюємо перенесені рядки
    items = []
    for block in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", text, re.S):
        ev = {}
        for line in block.splitlines():
            m = re.match(r"([A-Z-]+)((?:;[^:]*)?):(.*)", line)
            if m: ev[m[1]] = (m[2], m[3].strip())
        # Особисті події не мають курсу (CATEGORIES) — на публічний сайт їх не беремо
        if not all(k in ev for k in ("UID", "SUMMARY", "DTSTART", "CATEGORIES")):
            continue
        t = when(*ev["DTSTART"])
        clean = lambda k: html.unescape(unescape(ev[k][1])).strip()
        items.append({"id": ev["UID"][1].split("@")[0], "course": clean("CATEGORIES"), "title": clean("SUMMARY"),
                      "due": t.isoformat(timespec="minutes"),
                      "url": f"https://moodle.karazin.ua/calendar/view.php?view=day&time={int(t.timestamp())}"})
    return sorted(items, key=lambda x: (x["due"], x["id"]))

def download():
    url = os.environ.get("MOODLE_ICS_URL", "").strip()
    if not url:
        print("Секрет MOODLE_ICS_URL не задано — домашні завдання пропущено")
        sys.exit(0)
    if not url.startswith("https://moodle.karazin.ua/calendar/export_execute.php?"):
        sys.exit("MOODLE_ICS_URL не схожий на адресу експорту календаря moodle.karazin.ua")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (group-homework-bot)"})
        text = urllib.request.urlopen(req, timeout=60).read().decode("utf-8", errors="replace")
    except Exception as e:
        sys.exit(f"Moodle недоступний: {type(e).__name__} {getattr(e, 'code', '')}")
    if "BEGIN:VCALENDAR" not in text:
        sys.exit("Moodle повернув не календар (можливо, токен застарів) — homework.json не змінено")
    return text

if __name__ == "__main__":
    items = parse(open(sys.argv[1], encoding="utf-8").read() if len(sys.argv) > 1 else download())
    try:
        old = json.load(open("homework.json", encoding="utf-8"))
    except (OSError, ValueError):
        old = {}
    if old.get("updated") and old.get("items") == items:
        print("Завдання не змінилися")
        sys.exit(0)
    now = datetime.datetime.now(KYIV).strftime("%Y-%m-%d %H:%M")
    json.dump({"updated": now, "items": items}, open("homework.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("Завдань:", len(items))
