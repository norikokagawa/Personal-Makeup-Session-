import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from jp_calendar import render, run_daily as jp  # noqa: E402


def ev(res, start, full=False, locked=False):
    return {"meta": {"resource": {"id": res}}, "start": start, "full": full, "passwordProtected": locked}


class JpCalendar(unittest.TestCase):
    cities = jp.active_cities("2027-01-02")

    def free(self, *events):
        return jp.open_slots(list(events), self.cities)

    def test_open_full_and_other_pages(self):
        f = self.free(ev("1532729", "2027-02-03 14:00"), ev("541366", "2027-01-16 16:00", full=True),
                      ev("4249951", "2027-01-24 11:00"))
        self.assertEqual(f["tokyo"], {("2027-02-03", "14:00")})
        self.assertFalse(f["tokushima"] or f["osaka"])
        cap = jp.caption_for(jp.ordered(self.cities, f), f)
        self.assertIn("A few hours remain in Tokyo.", cap)
        self.assertIn("Fukuoka, Tokushima, Osaka and Okinawa are fully booked.", cap)
        self.assertNotIn("#", cap)

    def test_stops(self):
        for events in ([], {"error": 1}, [{"x": 1}], [ev("1532729", "2027-02-03 14:00", locked=True)],
                       [ev("1532729", "2027-03-03 14:00")]):
            with self.assertRaises(jp.Stop):
                jp.open_slots(events, self.cities)

    def test_cities_end(self):
        self.assertEqual([c["key"] for c in jp.active_cities("2027-02-08")], ["fukuoka", "okinawa"])
        self.assertEqual(jp.active_cities("2027-02-14"), [])

    def test_added_time_and_render(self):
        free = {("2027-01-30", "17:00")}
        c = next(c for c in self.cities if c["key"] == "tokushima")
        blocks = jp.city_blocks(c, free)
        self.assertIn("17:00", blocks[1]["2027-01-30"])
        for city in self.cities:
            self.assertEqual(render.draw(city["en"], jp.city_blocks(city, set()), set()).size, (1080, 1350))


if __name__ == "__main__":
    unittest.main()
