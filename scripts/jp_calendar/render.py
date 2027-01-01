"""日本セッションのスケジュール画像 (1080x1350)。デザインは SG (sg_calendar/month_master.py) と同じ色・書体。"""
import datetime as dt
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONTS = Path(__file__).resolve().parents[2] / "assets" / "fonts"
SIZE = (1080, 1350)
BG, INK, SOFT, RULE = (244, 243, 239), (92, 88, 84), (140, 134, 127), (222, 218, 211)
RED, DATE = (150, 58, 52), (88, 84, 80)


def cormorant(size, weight):
    f = ImageFont.truetype(str(FONTS / "CormorantGaramond-wght.ttf"), size)
    f.set_variation_by_axes([weight])
    return f


def inter(size, style):
    return ImageFont.truetype(str(FONTS / f"Inter-{style}.otf"), size)


def spaced(d, cx, y, text, font, fill, track, features=None):
    widths = [d.textlength(c, font=font, features=features) for c in text]
    total = sum(widths) + track * (len(text) - 1)
    x = cx - total / 2
    for c, w in zip(text, widths):
        d.text((x, y), c, font=font, fill=fill, features=features)
        x += w + track
    return total


def draw(title, blocks, open_slots):
    """blocks: [{"2027-02-02": ["11:00", ...]}], open_slots: {("2027-02-03", "14:00")}"""
    img = Image.new("RGB", SIZE, BG)
    d = ImageDraw.Draw(img)
    months = sorted({ds[:7] for b in blocks for ds in b})
    if len(months) != 1:
        raise ValueError(f"{title}: one month per page, got {months}")
    full = not open_slots
    spaced(d, 540, 132, title.upper(), cormorant(60, 400), INK, 24)
    d.line([(495, 222), (585, 222)], fill=RULE, width=1)
    sub = dt.date.fromisoformat(months[0] + "-01").strftime("%B  %Y").upper()
    spaced(d, 540, 238, sub, cormorant(34, 500), SOFT, 10, ["lnum"])
    one = len(blocks) == 1
    if full:
        spaced(d, 540, 306, "FULLY BOOKED", inter(17, "Regular"), RED, 4.5)
    wd, num, tf, step, head, rule = (16, 42, 27, 82, 38, 112) if one else (15, 36, 24, 58, 33, 94)
    heights = [rule + 24 + max(map(len, b.values())) * step for b in blocks]
    gap = 50
    y0 = 330 + (940 - sum(heights) - gap * (len(heights) - 1)) // 2 + (15 if full else -40 if one else 0)
    for b, h in zip(blocks, heights):
        left, right = {1: (390, 690), 2: (270, 810)}.get(len(b), (100, 980))
        cw = (right - left) / len(b)
        for i, (ds, times) in enumerate(b.items()):
            cx, day = left + cw * (i + .5), dt.date.fromisoformat(ds)
            spaced(d, cx, y0, day.strftime("%a").upper(), inter(wd, "Regular"), SOFT, 3.5)
            spaced(d, cx, y0 + head - 8, str(day.day), cormorant(num, 400), DATE, 1, ["lnum"])
            for r, t in enumerate(times):
                free, y = (ds, t) in open_slots, y0 + rule + 24 + r * step
                w = spaced(d, cx, y, t, inter(tf, "Light" if free else "ExtraLight"), DATE if free else RED, 2.4)
                if not free:
                    d.line([(cx - w / 2 - 5, y + tf * .63), (cx + w / 2 + 5, y + tf * .63)], fill=RED, width=1)
        d.line([(left + 20, y0 + rule), (right - 20, y0 + rule)], fill=RULE, width=1)
        y0 += h + gap
    return img
