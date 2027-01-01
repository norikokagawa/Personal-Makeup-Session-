#!/usr/bin/env python3
"""
atelier R 日本セッションのスケジュール — 毎朝のフィード投稿 (SG のカレンダー投稿とは独立)

  post      STORES の公開カレンダーで空きを読む → 都市ごとの画像 → カルーセルで公開 (05:05 SGT) → コメントオフ
  watchdog  公開済みか確認。そうでなければ失敗 (= Issue で通知)

- 空きは公開カレンダーに出ている枠だけ。出ていない枠は予約済みとして線を引く。
- 読めない・形が変わった・設定にない日付が出た・全都市が満席 のときは投稿せずに止める (exit 2)。
- 都市は最後の日程が過ぎたら外れる。一般予約の都市がすべて終わったら何もしない。
- 記録と画像は instagram-media-jp ブランチ (SG と同時に書き込まないため分けている)。
- DRY_RUN=true (既定) は Instagram にも GitHub にも書き込まない。
"""
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

os.environ.setdefault("MEDIA_BRANCH", "instagram-media-jp")     # sg_calendar.run_daily の読み込み前に決める
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import requests  # noqa: E402

from jp_calendar import render  # noqa: E402
from sg_calendar import run_daily as sg  # noqa: E402
from sg_calendar.post_state import Poster  # noqa: E402

CONFIG = json.loads((ROOT / "config" / "jp_calendar.json").read_text())
OUT = sg.OUT
STORES = "https://atelier-r-makeup.stores.jp/reserve/api/v2/merchants/{}/booking_events"


class Stop(RuntimeError):
    """投稿せずに止めて知らせる。"""


def dates(city):
    return [ds for b in city["blocks"] for ds in b]


def active_cities(day):
    cities = [c for c in CONFIG["cities"] if max(dates(c)) >= day]
    return cities if any(c["resource"] for c in cities) else []


def fetch_events(day):
    last = max(d for c in CONFIG["cities"] for d in dates(c))
    params = {"renderer": "fullcalendar", "start": f"{day}T00:00:00.000+09:00", "end": f"{last}T23:59:59.999+09:00"}
    for attempt in range(4):
        try:
            r = requests.get(STORES.format(CONFIG["merchant"]), params=params, timeout=30,
                             headers={"Accept": "application/json"})
            if r.ok:
                return r.json()
            problem = f"HTTP {r.status_code}"
        except (requests.RequestException, ValueError) as e:
            problem = type(e).__name__
        time.sleep(5 * (attempt + 1))
    raise Stop(f"STORES の公開カレンダーを読めません ({problem})")


def open_slots(events, cities):
    """{city key: {(date, "HH:MM")}}。予想外の形なら Stop。"""
    if not isinstance(events, list):
        raise Stop("STORES の返事の形が変わっています")
    by_res = {c["resource"]: c for c in cities if c["resource"]}
    out = {c["key"]: set() for c in cities}
    for e in events:
        try:
            res, start = str(e["meta"]["resource"]["id"]), e["start"]
            full, locked = e["full"], e["passwordProtected"]
            ds, t = start[:10], start[11:16]
            datetime.strptime(f"{ds} {t}", "%Y-%m-%d %H:%M")
        except (KeyError, TypeError, ValueError):
            raise Stop("STORES の返事の形が変わっています") from None
        city = by_res.get(res)
        if not city:
            continue                                  # プレビューなど別の予約ページ
        if locked:
            raise Stop(f"{city['ja']}の予約ページにパスワードがかかっています")
        if ds not in dates(city):
            raise Stop(f"{city['ja']} {ds} は設定にない日程です (config/jp_calendar.json を確認)")
        if not full:
            out[city["key"]].add((ds, t))
    if not any(out.values()):
        raise Stop("空きが1つもありません (全都市満席、または読み取りの異常)")
    return out


def city_blocks(city, free):
    """設定の枠 + STORES で追加された時間。"""
    return [{ds: sorted({f"{h:02d}:00" for h in hours} | {t for d, t in free if d == ds})
             for ds, hours in b.items()} for b in city["blocks"]]


def ordered(cities, free):
    """空きのある都市を先に、満席の都市を後に。"""
    return [c for c in cities if free[c["key"]]] + [c for c in cities if not free[c["key"]]]


def english(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def caption_for(cities, free):
    some = [c for c in cities if free[c["key"]]]
    full = [c for c in cities if not free[c["key"]]]
    lines = ["Quiet confidence.", "", "Personal Makeup Sessions, edited for you.", "Japan, Spring 2027", "",
             f"A few hours remain in {english([c['en'] for c in some])}."]
    if full:
        lines.append(f"{english([c['en'] for c in full])} {'is' if len(full) == 1 else 'are'} fully booked.")
    lines += ["", "春のセッション、一般のご予約を承っております。", "線のないお時間からお選びください。"]
    if full:
        lines.append(f"{'・'.join(c['ja'] for c in full)}は満席となりました。")
    return "\n".join(lines + ["", "ご予約はプロフィールのリンクから。"])


def publish_target(now):
    hh, mm = map(int, CONFIG["post_time"].split(":"))
    target = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    return target if now < target else now


def post(report, now):
    day = report["day"]
    if sg.load_record(day).get("items", {}).get("FEED", {}).get("state") == "published":
        return "ALREADY_POSTED"
    cities = active_cities(day)
    if not cities:
        return "TOUR_FINISHED"
    free = open_slots(fetch_events(day), cities)
    cities = ordered(cities, free)
    caption = caption_for(cities, free)
    report["open"] = {c["key"]: sorted(" ".join(s) for s in free[c["key"]]) for c in cities}
    report["caption"] = caption
    files = []
    for i, c in enumerate(cities, 1):
        p = OUT / f"{i}_{c['key']}.jpg"
        render.draw(c["en"], city_blocks(c, free[c["key"]]), free[c["key"]]).save(p, quality=95, subsampling=0)
        files.append(p)
    if sg.DRY_RUN:
        return "DRY_RUN_OK"

    sg.ensure_media_branch()
    run = now.strftime("%H%M%S")                       # 予備の回で画像が変わっても古い画像が使われないように
    urls = [sg.put_branch_file(f"media/{day}/{run}/{p.name}", p.read_bytes(), f"JP {p.stem} {day}") for p in files]
    ig = sg.instagram_client()
    poster = Poster(ig, sg.load_record(day), sg.record_saver(day), publish=sg.AUTO_PUBLISH, prepare=True,
                    wait_until=sg.make_waiter(publish_target(now)))
    if poster.item("FEED")["state"] == "pending":
        existing = sg.find_feed_today(ig, day, caption)
        if existing:
            poster._set("FEED", state="published", media_id=existing, note="found on Instagram")

    def feed(ig_):
        if len(urls) == 1:
            return ig_.create_image(urls[0], caption=caption), None
        children = [ig_.create_image(u, carousel_item=True) for u in urls]
        for c in children:
            ig_.wait_finished(c)
        return ig_.create_carousel(children, caption), children

    item = poster.run_item("FEED", feed)
    if item["state"] == "published":
        if not item.get("media_id"):
            mid = sg.find_feed_today(ig, day, caption)
            if mid:
                poster._set("FEED", media_id=mid)
        poster.comments_off("FEED")
    report["instagram"] = poster.summary()["FEED"]
    return "PUBLISHED" if sg.AUTO_PUBLISH else "PREPARED_NOT_PUBLISHED"


def main(mode):
    now = datetime.now(sg.SGT)
    OUT.mkdir(parents=True, exist_ok=True)
    day = now.strftime("%Y-%m-%d")
    report = {"mode": mode, "day": day, "run_at": now.isoformat(), "dry_run": sg.DRY_RUN}
    lo, hi = CONFIG["posting_window"]
    try:
        if not lo <= day <= hi and not sg.DRY_RUN:
            report["status"] = "OUTSIDE_POSTING_WINDOW"
        elif mode == "watchdog":
            state = sg.load_record(day).get("items", {}).get("FEED", {}).get("state", "missing")
            ok = state == "published" or not active_cities(day)
            report["status"] = "ALL_PUBLISHED" if ok else f"NOT_PUBLISHED ({state})"
        else:
            report["status"] = post(report, now)
    except Stop as e:
        report["status"], report["reason"] = "STOPPED", str(e)
    except Exception as e:
        report["status"], report["reason"] = "FAILED", f"{type(e).__name__}: {e}"
    text = json.dumps(report, ensure_ascii=False, indent=2)
    (OUT / "report.json").write_text(text)
    print(text, flush=True)
    return 2 if report["status"] == "STOPPED" else 1 if report["status"].startswith(("FAILED", "NOT_")) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "post"))
