#!/usr/bin/env python3
"""
One-page month designs: draws the two master images that the daily run composes from.

  open_p<n>.png   : every time slot available (dark grey)
  booked_p<n>.png : every time slot booked (deep red + strikethrough)

The two images are identical except inside the time-slot text, exactly like the Canva masters
of pages 1-4, so compose.py finds each slot from their difference. Each page shows one month
as two equal blocks of dates; its layout entry is written from them.
  page 5 = December: the slots of pages 3 and 4 (minus REMOVED_DATES, plus EXTRA_SLOTS)
  page 6 = January 2027: JANUARY_DATES with WEEKEND_TIMES (Sat/Sun) or WEEKDAY_TIMES
Run this only when the design or the dates/times change:

  python3 scripts/sg_calendar/month_master.py [page ...]   # writes assets/sg_masters/*_p<n>.png + layout

Fonts: Cormorant Garamond (assets/fonts, OFL) and Inter (system font, `fonts-inter`; set
INTER_FONT_DIR if it is elsewhere). The daily run does not need the fonts, only the PNGs.
"""
import datetime as dt
import json
import os
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
LAYOUT = ROOT / "config" / "sg_layout.json"
MASTERS = ROOT / "assets" / "sg_masters"
CORMORANT = ROOT / "assets" / "fonts" / "CormorantGaramond-wght.ttf"
INTER_DIR = Path(os.environ.get("INTER_FONT_DIR", "/usr/share/fonts/opentype/inter"))

SOURCE_PAGES = (3, 4)
REMOVED_DATES = {"2026-12-10", "2026-12-17"}   # taken off the calendar (no sessions)
EXTRA_SLOTS = [{"date": "2026-12-01", "time": "15:00", "row": 4}]   # booked outside the original times
SIZE = (1080, 1350)
BG = (244, 243, 239)
INK, SOFT, RULE = (92, 88, 84), (140, 134, 127), (222, 218, 211)
RED = (150, 58, 52)            # booked slots and Sundays
DATE, TIME = (88, 84, 80), (60, 57, 54)
LEFT, RIGHT, TOP, BLOCK_GAP, STEP, ROWS_PER_BLOCK = 115, 965, 380, 70, 58, 5   # page 5

JANUARY_DATES = (["2027-01-02", "2027-01-03", "2027-01-05", "2027-01-06"],
                 ["2027-01-09", "2027-01-10", "2027-01-12", "2027-01-13"])
WEEKEND_TIMES = ["10:00", "11:00", "12:00", "14:00", "15:00", "16:00"]
WEEKDAY_TIMES = ["10:00", "11:00", "12:00", "13:00"]
# page -> spacing (6 rows in January, so the rows are a little tighter)
GEOMETRY = {5: dict(top=TOP, gap=BLOCK_GAP, step=STEP, rows=ROWS_PER_BLOCK, title=(34, 10, 238)),
            6: dict(top=370, gap=56, step=50, rows=6, title=(34, 10, 238))}
PAGES = tuple(GEOMETRY)


def cormorant(size, weight):
    f = ImageFont.truetype(str(CORMORANT), size)
    f.set_variation_by_axes([weight])
    return f


def inter(size, style):
    return ImageFont.truetype(str(INTER_DIR / f"Inter-{style}.otf"), size)


def display_time(t):
    h, m = map(int, t.split(":"))
    return f"{h - 12 if h > 12 else h}:{m:02d}"


def spaced(d, cx, y, text, font, fill, track, features=None):
    """Letter-spaced text centred on cx; returns its width."""
    widths = [d.textlength(c, font=font, features=features) for c in text]
    total = sum(widths) + track * (len(text) - 1)
    x = cx - total / 2
    for c, w in zip(text, widths):
        d.text((x, y), c, font=font, fill=fill, features=features)
        x += w + track
    return total


def january_blocks():
    """[(dates, slots)] for January: weekend dates get WEEKEND_TIMES, weekdays WEEKDAY_TIMES."""
    out = []
    for part in JANUARY_DATES:
        mine = []
        for ds in part:
            times = WEEKEND_TIMES if dt.date.fromisoformat(ds).weekday() >= 5 else WEEKDAY_TIMES
            mine += [{"date": ds, "time": t, "row": i} for i, t in enumerate(times)]
        out.append((part, mine))
    return out


def blocks(layout, page=5):
    """[(dates, slots)] for the two blocks. Page 5: the December dates of pages 3-4 minus
    REMOVED_DATES, split evenly (first half on top); each slot keeps its time row from pages 3-4."""
    rows = GEOMETRY[page]["rows"]
    if page == 6:
        out = january_blocks()
        if len(out[0][0]) != len(out[1][0]) or max(s["row"] for _, m in out for s in m) >= rows:
            raise ValueError("January blocks must have equal dates and fit the rows")
        return out
    slots = [s for pg in layout["pages"] if pg["page"] in SOURCE_PAGES for s in pg["slots"]
             if s["date"] not in REMOVED_DATES]
    for extra in EXTRA_SLOTS:
        if any(s["date"] == extra["date"] and s["row"] == extra["row"] for s in slots):
            raise ValueError(f"extra slot {extra} collides with an existing time on that date")
        slots.append(extra)
    dates = sorted({s["date"] for s in slots})
    if len(dates) % 2:
        raise ValueError(f"{len(dates)} dates cannot be split into two equal blocks")
    half = len(dates) // 2
    out = []
    for part in (dates[:half], dates[half:]):
        mine = [s for s in slots if s["date"] in part]
        if max(s["row"] for s in mine) >= rows:
            raise ValueError(f"more than {rows} times on one date")
        out.append((part, mine))
    return out


def page_layout(layout, page=5):
    """Layout entry: block 1 rows 0..rows-1, block 2 the next rows, one column per date."""
    rows, bl = GEOMETRY[page]["rows"], blocks(layout, page)
    slots = []
    for bi, (dates, mine) in enumerate(bl):
        slots += [{"date": s["date"], "time": s["time"], "row": s["row"] + bi * rows,
                   "col": dates.index(s["date"])} for s in mine]
    rows_used = max(s["row"] for s in slots) + 1
    return {"page": page, "columns": len(bl[0][0]), "time_rows": rows_used,
            "slots": sorted(slots, key=lambda s: (s["row"], s["col"]))}


def draw(layout, booked_style, page=5):
    g = GEOMETRY[page]
    img = Image.new("RGB", SIZE, BG)
    d = ImageDraw.Draw(img)
    bl = blocks(layout, page)
    months = sorted({s["date"][:7] for _, mine in bl for s in mine})
    if len(months) != 1:
        raise ValueError(f"page {page} must show one month, got {months}")
    title = dt.date.fromisoformat(months[0] + "-01").strftime("%B  %Y").upper()
    spaced(d, 540, 132, "SINGAPORE", cormorant(60, 400), INK, 24)
    d.line([(495, 222), (585, 222)], fill=RULE, width=1)
    size, track, ty = g.get("title", (24, 8, 244))       # (font size, letter spacing, top)
    spaced(d, 540, ty, title, cormorant(size, 500), SOFT, track, ["lnum"])
    cw = (RIGHT - LEFT) / len(bl[0][0])
    for bi, (dates, mine) in enumerate(bl):
        y0 = g["top"] + bi * (102 + g["rows"] * g["step"] + g["gap"])
        for ci, ds in enumerate(dates):
            cx, day = LEFT + cw * (ci + 0.5), dt.date.fromisoformat(ds)
            sunday = day.weekday() == 6
            spaced(d, cx, y0, day.strftime("%a").upper(), inter(12, "Regular"), RED if sunday else SOFT, 3.5)
            spaced(d, cx, y0 + 27, str(day.day), cormorant(30, 400), RED if sunday else DATE, 1, ["lnum"])
        d.line([(LEFT + 20, y0 + 80), (RIGHT - 20, y0 + 80)], fill=RULE, width=1)
        for s in mine:
            cx = LEFT + cw * (dates.index(s["date"]) + 0.5)
            ty = y0 + 102 + s["row"] * g["step"]
            col = RED if booked_style else TIME
            w = spaced(d, cx, ty, display_time(s["time"]), inter(19, "ExtraLight"), col, 2.4)
            if booked_style:
                d.line([(cx - w / 2 - 4, ty + 12), (cx + w / 2 + 4, ty + 12)], fill=col, width=1)
    return img


def main(pages):
    layout = json.loads(LAYOUT.read_text())
    for page in pages:
        draw(layout, False, page).save(MASTERS / f"open_p{page}.png")
        draw(layout, True, page).save(MASTERS / f"booked_p{page}.png")
        entry = page_layout(layout, page)
        layout["pages"] = sorted([pg for pg in layout["pages"] if pg["page"] != page] + [entry],
                                 key=lambda pg: pg["page"])
        print(f"wrote open/booked_p{page}.png and layout page {page} ({len(entry['slots'])} slots)")
    LAYOUT.write_text(json.dumps(layout, ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    sys.exit(main([int(a) for a in sys.argv[1:]] or PAGES))
