"""SEO (docs/features/seo.md): titles, the DaySpa business details, sitemap, robots, noindex steps, the /g/ short link and the backfill."""
import json
import re
from decimal import Decimal
from io import StringIO

from django.core.management import call_command
from django.test import Client, TestCase, override_settings

from common import seo
from content.models import Page
from insights.metrics import K
from insights.models import DailyMetric
from plans import seed as plans_seed
from plans.management.commands.seed_phase1 import seed_all
from plans.models import SiteSettings
from plans.tests.helpers import open_memberships
from users.tests.test_register import with_journey

IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1"
ROOT = "https://public.example"


def ld_json(html):
    blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    return [json.loads(block) for block in blocks]


@override_settings(SITE_URL=ROOT)
class SeoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed_all()

    def locs(self):
        return re.findall(r"<loc>(.*?)</loc>", self.client.get("/sitemap.xml").content.decode())

    def test_titles_home_is_whole_and_other_pages_get_the_suffix_once(self):
        self.assertContains(self.client.get("/"), "<title>Spa 99 | Private Men&#x27;s Spa in North London</title>", html=False)
        self.assertContains(self.client.get("/the-spa/"), "<title>Saunas, Cold Plunge and Gym in North London | Spa 99</title>")
        self.assertContains(self.client.get("/visit/"), "<title>Visit Us, 99c Vale Road, London N4 | Spa 99</title>")
        self.assertContains(self.client.get("/tour/dry-sauna/"), "<title>Dry sauna, virtual tour | Spa 99</title>")

    def test_canonical_and_share_tags_use_the_public_domain_not_the_host(self):
        html = self.client.get("/the-spa/", HTTP_HOST="localhost").content.decode()
        for tag in (f'<link rel="canonical" href="{ROOT}/the-spa/">', f'<meta property="og:url" content="{ROOT}/the-spa/">'):
            self.assertEqual(html.count(tag), 1)
        for name in ("twitter:title", "twitter:description", "twitter:image"):
            self.assertEqual(html.count(f'<meta name="{name}"'), 1)
        self.assertRegex(html, rf'<meta property="og:image" content="{ROOT}/static/')

    def test_sitemap_lists_content_pages_rooms_and_last_edits_but_no_steps(self):
        locs = self.locs()
        self.assertNotIn(f"{ROOT}/memberships/", locs)  # hidden until opening
        self.assertIn(f"{ROOT}/", locs)
        self.assertIn(f"{ROOT}/tour/dry-sauna/", locs)
        self.assertNotIn(f"{ROOT}/tour/lounge/", locs)  # the lounge is /tour/ (the other address redirects)
        self.assertIn(f"{ROOT}/tour/", locs)
        for step in ("/journey/", "/login/", "/register/", "/gold-card/apply/", "/account/", "/g/", "/whatsapp/"):
            self.assertNotIn(f"{ROOT}{step}", locs)
        self.assertRegex(self.client.get("/sitemap.xml").content.decode(), r"<lastmod>\d{4}-\d\d-\d\d</lastmod>")
        open_memberships()
        self.assertIn(f"{ROOT}/memberships/", self.locs())

    def test_sitemap_pages_are_never_noindex(self):
        for loc in self.locs():
            path = loc.removeprefix(ROOT)
            with self.subTest(path=path):
                response = self.client.get(path, follow=True)
                self.assertNotContains(response, 'name="robots"')

    def test_robots_lines_and_the_staff_hosts(self):
        text = self.client.get("/robots.txt").content.decode()
        for line in ("Disallow: /g/", "Disallow: /whatsapp/", "Disallow: /journey/", f"Sitemap: {ROOT}/sitemap.xml"):
            self.assertIn(line, text.splitlines())
        for host in ("office.localhost", "system.localhost", "control.localhost"):
            response = self.client.get("/robots.txt", HTTP_HOST=host)
            self.assertEqual(response.content.decode(), "User-agent: *\nDisallow: /\n", host)

    def test_step_pages_are_noindex_and_the_account_pages_too(self):
        with_journey(self.client)  # Register needs a finished journey
        for path in ("/register/", "/login/", "/forgot-password/", "/journey/", "/journey/your-time/", "/gold-card/apply/"):
            with self.subTest(path=path):
                self.assertContains(self.client.get(path), '<meta name="robots" content="noindex">', count=1)
        self.assertTrue(seo.NOINDEX_URL_NAMES >= {"account", "account_book", "account_membership", "account_you", "reset_password", "password_change", "add_number"})

    def test_google_listing_link_redirects_with_the_campaign_and_is_counted_as_one_visit(self):
        for path in ("/g/", "/g"):
            response = self.client.get(path)
            self.assertEqual((response.status_code, response["Location"]), (302, "/?utm_source=google&utm_medium=organic&utm_campaign=business_profile"))
        visitor = Client(HTTP_HOST="localhost", HTTP_USER_AGENT=IPHONE, REMOTE_ADDR="81.2.69.142")
        self.assertEqual(visitor.get("/g/", follow=True).status_code, 200)
        count = lambda key, dim="": DailyMetric.objects.filter(key=key, dimension=dim).values_list("value", flat=True).first() or 0  # noqa: E731
        self.assertEqual((count(K.VISITS), count(K.CAMPAIGN_VISITS, "google|organic|business_profile|")), (1, 1))  # the redirect hop is not a page view


@override_settings(SITE_URL=ROOT)
class BusinessDetailsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed_all()

    def test_json_ld_is_built_from_settings_and_empty_fields_are_left_out(self):
        site = SiteSettings.load()
        bare = seo.business_schema(site, "Home description.")
        self.assertEqual((bare["@type"], bare["url"], bare["description"], bare["address"]["addressCountry"]), ("DaySpa", f"{ROOT}/", "Home description.", "GB"))
        for left_out in ("telephone", "hasMap", "sameAs", "geo"):
            self.assertNotIn(left_out, bare)
        site.phone_number, site.instagram_url, site.google_maps_url = "+44 20 4538 4999", "https://www.instagram.com/bml.spa99/", "https://maps.example/spa"
        site.latitude, site.longitude = Decimal("51.57614"), Decimal("-0.08982")
        full = seo.business_schema(site)
        self.assertEqual((full["telephone"], full["hasMap"], full["sameAs"]), ("+44 20 4538 4999", "https://maps.example/spa", ["https://www.instagram.com/bml.spa99/", "https://maps.example/spa"]))
        self.assertEqual(full["geo"], {"@type": "GeoCoordinates", "latitude": 51.57614, "longitude": -0.08982})
        self.assertTrue(full["logo"].startswith(f"{ROOT}/static/") and full["image"].endswith(".png"))
        self.assertNotIn("description", full)  # an empty description is left out too

    def test_json_ld_cannot_close_the_script_tag(self):
        text = str(seo.json_ld({"name": "</script><script>alert(1)</script> & co"}))
        self.assertNotIn("<", text)
        self.assertEqual(json.loads(text)["name"], "</script><script>alert(1)</script> & co")

    def test_the_block_is_on_every_content_page_and_not_on_steps(self):
        SiteSettings.objects.update(phone_number="+44 20 4538 4999", address_street="</script>x")
        for path in ("/", "/the-spa/", "/visit/", "/tour/gym/", "/privacy/"):
            with self.subTest(path=path):
                blocks = ld_json(self.client.get(path).content.decode())
                self.assertEqual(len(blocks), 1)
                self.assertEqual((blocks[0]["telephone"], blocks[0]["address"]["streetAddress"]), ("+44 20 4538 4999", "</script>x"))
                self.assertEqual(blocks[0]["description"], Page.objects.get(key="home").meta_description)
        with_journey(self.client)
        for path in ("/journey/", "/login/", "/register/", "/gold-card/apply/"):
            self.assertNotContains(self.client.get(path), "ld+json")

    def test_tour_room_photo_reserves_its_space(self):
        self.assertRegex(self.client.get("/tour/dry-sauna/").content.decode(), r'<img class="photo" src="[^"]+" width="\d+" height="\d+" alt="The dry sauna')


class SeoBackfillTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed_all()

    def run_command(self, *args):
        out = StringIO()
        call_command("backfill_site_data", *args, stdout=out)
        return out.getvalue()

    def old_rows(self):
        Page.objects.filter(key="home").update(title="Home", meta_description="Spa 99. A private spa for men in North London. Beyond Luxury. Opening {opening}.")
        Page.objects.filter(key="spa").update(title="Hand written title")  # edited in Control: left alone
        Page.objects.filter(key="visit").update(title="Visit us")
        SiteSettings.objects.update(phone_number="", instagram_url="", latitude=None, longitude=None, google_maps_url="")

    def test_old_seeded_text_changes_dry_run_shows_it_and_edited_text_is_kept(self):
        self.old_rows()
        self.assertIn("Would change 1 x plans.SiteSettings (business details for Google)", self.run_command("--dry-run"))
        self.assertEqual(Page.objects.get(key="home").title, "Home")
        self.assertEqual(SiteSettings.load().phone_number, "")
        self.run_command()
        home = Page.objects.get(key="home")
        self.assertEqual((home.title, Page.objects.get(key="visit").title, Page.objects.get(key="spa").title),
                         ("Spa 99 | Private Men's Spa in North London", "Visit Us, 99c Vale Road, London N4", "Hand written title"))
        self.assertNotIn("{opening}", home.meta_description)
        site = SiteSettings.load()
        self.assertEqual((site.phone_number, site.instagram_url, site.latitude, site.google_maps_url), ("+44 20 4538 4999", "https://www.instagram.com/bml.spa99/", Decimal("51.576140"), ""))

    def test_business_details_already_set_are_never_overwritten(self):
        SiteSettings.objects.update(phone_number="+44 1", instagram_url="", latitude=None, longitude=None)
        self.run_command()
        self.assertEqual(SiteSettings.load().phone_number, "+44 1")
        self.assertEqual(SiteSettings.load().instagram_url, plans_seed.BUSINESS_DETAILS["instagram_url"])
