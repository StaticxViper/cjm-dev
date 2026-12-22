"""Offline tests for the nearby-city fallback and the public result publisher."""
import importlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

scraper = importlib.import_module("scripts.city_data.city_data_scraper")
publisher = importlib.import_module("scripts.city_data.publish_city_results")

BASE = "https://www.city-data.com"
SLUGS = ["Beverly", "Clementon", "Moorestown-Lenola", "Orange", "Riverton"]
PLACES = {
    "delran": (40.0171546, -74.9496651),
    "moorestown": (39.9681875, -74.9487122),
    "moorestown-lenola": (39.9681875, -74.9487122),
    "cinnaminson": (40.0005567, -74.9932358),
    "riverton": (40.0115000, -75.0148000),
    "orange": (40.7680000, -74.2320000),
    "orange park": (30.1660000, -81.7065000),
}


def page(title):
    return (
        f"<html><body><h1>{title}</h1>"
        "<div>Population in 2024: 12,345</div></body></html>"
    )


class FakeSession:
    def __init__(self, pages):
        self.pages = pages
        self.fetched = []

    def fetch(self, url, wait_for=None):
        self.fetched.append(url)
        return self.pages.get(url, (404, "<html>Oops, Page Not Found!</html>", "HTTP 404"))

    def close(self):
        pass


class ChooseFallbackTests(unittest.TestCase):
    def test_name_variant_confirmed_by_census(self):
        choice = scraper.choose_fallback_slug("Moorestown", "NJ", SLUGS, PLACES)
        self.assertEqual(choice[0], "Moorestown-Lenola")
        self.assertEqual(choice[1], "name_variant")

    def test_prefix_match_far_away_is_not_a_variant(self):
        slugs = ["Orange-Park", "Riverton"]
        choice = scraper.choose_fallback_slug("Orange", "NJ", slugs, PLACES)
        self.assertTrue(choice is None or choice[1] != "name_variant")

    def test_prefix_match_needs_census_data(self):
        self.assertIsNone(scraper.choose_fallback_slug("Moorestown", "NJ", SLUGS, {}))

    def test_nearby_place_for_missing_town(self):
        choice = scraper.choose_fallback_slug("Delran", "NJ", SLUGS, PLACES)
        self.assertEqual(choice[0], "Moorestown-Lenola")
        self.assertEqual(choice[1], "nearby")
        self.assertLess(choice[2], 5)

    def test_nothing_when_no_place_is_close(self):
        choice = scraper.choose_fallback_slug("Delran", "NJ", ["Clementon"], {**PLACES, "clementon": (39.8, -75.0)})
        self.assertIsNone(choice)


class ListedSlugTests(unittest.TestCase):
    def test_reads_bigger_and_smaller_lists(self):
        html = (
            "<a href='javascript:l(\"Clementon\");'>Clementon</a>"
            "<a href='Moorestown-Lenola-New-Jersey.html'>Moorestown-Lenola</a>"
            "<a href='/city/New-York.html'>NY</a>"
        )
        scraper._state_index_cache.pop("NJ", None)
        with mock.patch.object(scraper, "_http_get", return_value=html) as get:
            slugs = scraper.listed_slugs_for_state("NJ")
        get.assert_called_once_with(f"{BASE}/city/New-Jersey.html")
        self.assertEqual(slugs, ["Clementon", "Moorestown-Lenola"])
        scraper._state_index_cache.pop("NJ", None)


class ApplyFallbackTests(unittest.TestCase):
    def run_scrape(self, cities, pages):
        session = FakeSession(pages)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.json"
            with mock.patch.object(scraper, "listed_slugs_for_state", return_value=SLUGS), mock.patch.object(scraper, "_census_places", return_value=PLACES), mock.patch.object(scraper, "_http_get", side_effect=AssertionError("live HTTP call")):
                payload = scraper.scrape_cities(
                    {"cities": cities, "fields": ["population"]},
                    out,
                    session=session,
                )
        return payload["results"], session

    def test_fallback_fetches_listed_page_with_state_suffix(self):
        results, session = self.run_scrape(
            [{"city": "Delran", "state": "NJ"}],
            {f"{BASE}/city/Moorestown-Lenola-New-Jersey.html": (200, page("Moorestown-Lenola"), None)},
        )
        self.assertIn(f"{BASE}/city/Moorestown-Lenola-New-Jersey.html", session.fetched)
        self.assertNotIn(f"{BASE}/city/Moorestown-Lenola.html", session.fetched)
        result = results[0]
        self.assertTrue(result["ok"])
        self.assertEqual(result["city"], "Delran")
        self.assertEqual(result["state"], "NJ")
        self.assertTrue(result["fallback"]["used"])
        self.assertEqual(result["fallback"]["listed_slug"], "Moorestown-Lenola")
        self.assertIn("Delran, NJ", result["fallback_note"])
        self.assertIn("nearby", result["fallback_note"])

    def test_missing_town_without_fallback_stays_not_found(self):
        results, _ = self.run_scrape([{"city": "Delran", "state": "NJ"}], {})
        self.assertFalse(results[0]["ok"])
        self.assertEqual(results[0]["error"], "City page not found")
        self.assertFalse(results[0]["fallback"]["used"])

    def test_found_city_is_unchanged(self):
        results, session = self.run_scrape(
            [{"city": "Clementon", "state": "NJ"}],
            {f"{BASE}/city/Clementon-New-Jersey.html": (200, page("Clementon"), None)},
        )
        self.assertTrue(results[0]["ok"])
        self.assertNotIn("fallback", results[0])


class PublisherTests(unittest.TestCase):
    def test_city_key_matches_property_portal(self):
        self.assertEqual(publisher.city_key("Clementon", "NJ"), "clementon-nj")
        self.assertEqual(publisher.city_key("Laurel Springs", "New Jersey"), "laurel-springs-nj")
        self.assertEqual(publisher.city_key("woodbury", "nj"), "woodbury-nj")
        self.assertIsNone(publisher.city_key("", "NJ"))

    def test_publishes_only_successful_results_with_allowed_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "in.json"
            dest = Path(tmp) / "out"
            src.write_text(json.dumps({
                "scraped_at": "2026-12-22T00:00:00+00:00",
                "results": [
                    {"city": "Delran", "state": "NJ", "ok": True, "population": {"total": 1},
                     "fallback_note": "note", "internal": "x"},
                    {"city": "Nowhere", "state": "NJ", "ok": False, "error": "City page not found"},
                ],
            }))
            publisher.main(["--input", str(src), "--dest", str(dest)])
            self.assertTrue((dest / "delran-nj.json").is_file())
            self.assertFalse((dest / "nowhere-nj.json").exists())
            record = json.loads((dest / "delran-nj.json").read_text())
            self.assertEqual(record["fallback_note"], "note")
            self.assertNotIn("internal", record)
            self.assertEqual(record["scraped_at"], "2026-12-22T00:00:00+00:00")
            index_before = (dest / "index.json").read_text()
            publisher.main(["--input", str(src), "--dest", str(dest)])
            self.assertEqual((dest / "index.json").read_text(), index_before)


if __name__ == "__main__":
    unittest.main()
