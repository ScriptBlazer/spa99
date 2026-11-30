"""Facts and wording that used to be written in code now come from rows (2026-10-22 review)."""
from datetime import date
from io import StringIO

from django.core import mail
from django.core.management import call_command
from django.test import TestCase

from content import services as content
from content.models import Page, Section
from notifications.models import NotificationTemplate
from notifications.services import send_templated, subject_for
from pages import services as pages
from plans.management.commands.seed_phase1 import seed_all
from plans.models import Facility, OpeningRule, Plan, SiteSettings


class SiteSettingsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed_all()

    def test_address_and_opening_label_have_defaults_and_follow_the_date(self):
        site = SiteSettings.load()
        self.assertEqual(site.address_one_line, "BML House, 99c Vale Road, London N4 1PR")
        self.assertEqual(site.opening_label, "January 2027")
        SiteSettings.objects.update(opening_date=date(2027, 2, 14), address_street="1 New Street", address_postcode="N4 9ZZ")
        site = SiteSettings.load()
        self.assertEqual(site.opening_label, "February 2027")
        self.assertEqual(site.address_one_line, "1 New Street, London N4 9ZZ")

    def test_emails_use_the_site_address_and_the_subject_rows(self):
        SiteSettings.objects.update(address_street="1 New Street")
        NotificationTemplate.objects.filter(key="verify").update(subject="Please confirm, {name}")
        self.assertEqual(subject_for("verify", name="Hugo"), "Please confirm, Hugo")
        send_templated("password_reset", ["a@example.com"], subject_for("password_reset"), {"first_name": "A", "url": "http://x/"})
        self.assertIn("1 New Street, London N4 1PR", mail.outbox[0].body)
        NotificationTemplate.objects.all().delete()
        self.assertEqual(subject_for("welcome"), "Welcome to Spa 99")  # built-in default if a row is deleted

    def test_opening_placeholder_in_copy_follows_the_site_settings(self):
        self.assertEqual(content.page_content("home")["hero"].body, "A private spa for men in North London. Opening January 2027.")
        SiteSettings.objects.update(opening_date=date(2027, 3, 1))
        self.assertIn("Opening March 2027.", content.page_content("home")["hero"].body)
        Page.objects.filter(key="book").update(meta_description="Opening {opening}.")  # descriptions no longer use it (SEO), but the placeholder still works
        self.assertEqual(content.page_meta("book")["meta_description"], "Opening March 2027.")
        self.assertEqual(content.page_content("journey")["result_cta"].cta_label, "Register for {plan}")  # other braces untouched


class HoursAndLabelsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed_all()

    def test_shabbos_line_is_worked_out_from_the_offsets(self):
        self.assertIn(("Shabbos and Yom Tov", "Closes 2 hours before Shabbos and Yom Tov begin. Opens 1 hour after they end."),
                      pages.opening_hours())
        OpeningRule.objects.filter(key="shabbos-close").update(offset_minutes=90)
        self.assertIn(("Shabbos and Yom Tov", "Closes 90 minutes before Shabbos and Yom Tov begin. Opens 1 hour after they end."),
                      pages.opening_hours())
        OpeningRule.objects.filter(key__startswith="shabbos").update(offset_minutes=None, public_note="")
        self.assertFalse([row for row in pages.opening_hours() if "Shabbos" in row[0]])
        self.assertEqual(pages.hours_summary(), "Open 24 hours a day")

    def test_facility_alt_and_gold_perk_phrases_come_from_rows(self):
        Facility.objects.filter(slug="gym").update(image_alt="A bright gym")
        Facility.objects.filter(slug="showers").update(image_alt="")
        alts = {card["slug"]: card["alt"] for card in pages.facility_cards()}
        self.assertEqual((alts["gym"], alts["showers"]), ("A bright gym", "Showers"))
        beyond = dict(pages.gold_groups())["Beyond the spa"]
        self.assertEqual(beyond, ["Each merch release", "BML members' events"])  # Leil Shishi hidden (2026-10-26)

    def test_one_label_splitter(self):
        self.assertEqual(pages.split_label("Early morning (5 to 9am)"), ("Early morning", "5 to 9am"))
        self.assertEqual(pages.split_label("Weekly"), ("Weekly", ""))

    def test_only_visible_monthly_plans_allow_interest(self):
        flags = {p.slug: p.interest_allowed for p in Plan.objects.all()}
        self.assertEqual(flags, {"tier-1": True, "tier-2": True, "tier-3": True, "gold": False, "single-visit": False})
        cards = {c["slug"]: c["interest_allowed"] for c in pages.purchasable_plans()}
        self.assertFalse(cards["single-visit"])
        Plan.objects.filter(slug="tier-1").update(visible=False)
        self.assertFalse(Plan.objects.get(slug="tier-1").interest_allowed)


class BackfillCommandTests(TestCase):
    """The command that updates an install made before these fixes. Dry run saves nothing."""

    @classmethod
    def setUpTestData(cls):
        seed_all()

    def setUp(self):
        Section.objects.filter(page__key="home", key="hero").update(body="Opening January 2027.")
        Facility.objects.filter(slug="gym").update(image_alt="")
        OpeningRule.objects.filter(key="shabbos-close").update(public_note="", public_title="")

    def run_command(self, *args):
        out = StringIO()
        call_command("backfill_site_data", *args, stdout=out)
        return out.getvalue()

    def test_dry_run_changes_nothing_and_the_real_run_is_repeatable(self):
        text = self.run_command("--dry-run")
        self.assertIn("Would change", text)
        self.assertEqual(Section.objects.get(page__key="home", key="hero").body, "Opening January 2027.")
        self.assertEqual(Facility.objects.get(slug="gym").image_alt, "")

        self.run_command()
        self.assertEqual(Section.objects.get(page__key="home", key="hero").body, "Opening {opening}.")
        self.assertTrue(Facility.objects.get(slug="gym").image_alt)
        self.assertTrue(OpeningRule.objects.get(key="shabbos-close").public_note)
        self.assertIn("Nothing to change", self.run_command())

    def test_signin_caption_is_cleared_only_from_the_exact_old_words(self):
        """Moishe 2026-11-27: no "Your own locker, every visit." under the sign-in picture. A caption typed by hand stays."""
        Section.objects.filter(page__key="signin", key="caption").update(body="Your own locker, every visit.")
        self.run_command("--dry-run")
        self.assertEqual(Section.objects.get(page__key="signin", key="caption").body, "Your own locker, every visit.")
        self.run_command()
        self.assertEqual(Section.objects.get(page__key="signin", key="caption").body, "")
        Section.objects.filter(page__key="signin", key="caption").update(body="Hand written.")
        self.run_command()
        self.assertEqual(Section.objects.get(page__key="signin", key="caption").body, "Hand written.")


class JourneyAndGoldBackfillTests(TestCase):
    """2026-10-23 wording: only the exact old values are replaced, edited ones are left alone."""

    @classmethod
    def setUpTestData(cls):
        seed_all()

    def run_command(self):
        call_command("backfill_site_data", stdout=StringIO())

    def run_command_text(self):
        out = StringIO()
        call_command("backfill_site_data", stdout=out)
        return out.getvalue()

    def test_only_exact_old_values_change(self):
        from journey.models import Question
        Question.objects.filter(key="time").update(help_text="Choose any that fit.", min_choices=0)
        Question.objects.filter(key="facilities").update(help_text="Pick a few.", min_choices=0)  # edited by hand
        Section.objects.filter(page__key="journey", key="change_answers").update(cta_label="Change my answers")
        Section.objects.filter(page__key="gold-apply", key="screen_1").update(
            heading="Your property.", body="Our own words.")
        Section.objects.filter(page__key="journey", key="last_suggestion").delete()
        self.run_command()
        time, facilities = Question.objects.get(key="time"), Question.objects.get(key="facilities")
        self.assertEqual((time.help_text, time.min_choices), ("Choose at least one.", 1))
        self.assertEqual((facilities.help_text, facilities.min_choices), ("Pick a few.", 0))  # edited by hand: stays. The 2026-11-21 required step has already run here (its need_text words exist), so it leaves a 0 alone
        self.assertEqual(Section.objects.get(page__key="journey", key="change_answers").cta_label, "Start again")
        screen = Section.objects.get(page__key="gold-apply", key="screen_1")
        self.assertEqual((screen.heading, screen.body), ("About you.", "Our own words."))
        self.assertEqual(Section.objects.get(page__key="journey", key="last_suggestion").cta_label, "See my last suggestion")
        self.run_command()  # repeatable
        self.assertEqual(Question.objects.get(key="facilities").help_text, "Pick a few.")

    def test_round_4_wording_and_options_change_only_from_the_exact_old_values(self):
        from journey.models import Option, Question, SuggestionRule
        old = {("home", "opening", "heading"): "Launching {opening}.", ("spa", "opener_4", "body"): "Your robe and slippers are waiting.",
               ("spa", "moment_shower", "heading"): "In every shower.", ("spa", "moment_tote", "heading"): "On the way out.",
               ("spa", "arrive_kit", "heading"): "Every visit includes"}
        for (page, key, field), value in old.items():
            Section.objects.filter(page__key=page, key=key).update(**{field: value})
        Section.objects.filter(page__key="spa", key="step_2").update(body="Our own words.")  # edited by hand
        Option.objects.filter(question__key="company", value="sometimes").update(plan_points={"tier-2": 1, "tier-3": 1})
        Option.objects.filter(question__key="heard_via", value="bml").update(label="BML")
        Option.objects.filter(question__key="heard_via", value="social_media").delete()
        for question, value, label in (("company", "often", "Often with someone (Most visits.)"), ("heard_via", "instagram", "Instagram")):
            Option.objects.create(question=Question.objects.get(key=question), value=value, label=label, order=9)
        SuggestionRule.objects.filter(name__startswith="Evenings with guests").update(conditions=[
            {"question": "time", "any_of": ["evening", "late_night"]}, {"question": "company", "any_of": ["often"]}])
        call_command("backfill_site_data", "--dry-run", stdout=StringIO())
        self.assertEqual(Section.objects.get(page__key="home", key="opening").heading, "Launching {opening}.")  # dry run saves nothing
        self.run_command()
        self.assertEqual(Section.objects.get(page__key="home", key="opening").heading, "{opening}")  # no full stop since 2026-11-27
        self.assertEqual(Section.objects.get(page__key="spa", key="opener_4").body, "Take your time. Nothing here is rushed.")
        self.assertEqual(Section.objects.get(page__key="spa", key="moment_shower").heading, "Between rounds.")
        self.assertEqual(Section.objects.get(page__key="spa", key="moment_tote").heading, "Until next time.")
        self.assertEqual(Section.objects.get(page__key="spa", key="arrive_kit").heading, "The details.")
        self.assertEqual(Section.objects.get(page__key="spa", key="step_2").body, "Our own words.")
        sometimes = Option.objects.get(question__key="company", value="sometimes")
        self.assertEqual(sometimes.plan_points, {"tier-3": 3})
        self.assertEqual(Option.objects.get(question__key="heard_via", value="bml").label, "BML staff member")  # BML, then BML member, then BML staff member
        self.assertTrue(Option.objects.filter(question__key="heard_via", value="social_media", active=True).exists())
        for value in ("often", "instagram"):  # retired, not deleted: old answers keep their label
            self.assertFalse(Option.objects.get(value=value).active)
        rule = SuggestionRule.objects.get(name__startswith="Evenings with guests")
        self.assertEqual(rule.conditions[1], {"question": "company", "any_of": ["sometimes", "often"]})
        self.assertIn("Nothing to change", self.run_command_text())


class RegisterWordingBackfillTests(TestCase):
    """'Register interest' becomes 'Register': only the exact old values change."""

    def test_exact_old_wording_is_replaced_and_edits_are_left_alone(self):
        seed_all()
        Section.objects.filter(page__key="journey", key="result_cta").update(cta_label="Register interest in {plan}")
        Section.objects.filter(page__key="home", key="opening").update(cta_label="Register interest")
        Section.objects.filter(page__key="book", key="placeholder").update(cta_label="Join the list")  # edited by hand
        call_command("backfill_site_data", "--dry-run", stdout=StringIO())
        self.assertEqual(Section.objects.get(page__key="home", key="opening").cta_label, "Register interest")  # dry run saves nothing
        call_command("backfill_site_data", stdout=StringIO())
        self.assertEqual(Section.objects.get(page__key="journey", key="result_cta").cta_label, "Register for {plan}")
        self.assertEqual(Section.objects.get(page__key="home", key="opening").cta_label, "Register")
        self.assertEqual(Section.objects.get(page__key="book", key="placeholder").cta_label, "Join the list")


class WithAFriendBackfillTests(TestCase):
    """2026-10-26: 'with someone' becomes 'with a friend' and 'Your membership' becomes 'Based on your answers'; edits stay."""

    def test_exact_old_wording_is_swapped_and_edited_wording_is_left_alone(self):
        from journey.models import Option, Question, SuggestionRule
        seed_all()
        sometimes = Option.objects.get(question__key="company", value="sometimes")
        Option.objects.filter(pk=sometimes.pk).update(label="Sometimes with someone (A friend now and then.)", reason="Sometimes with someone")
        Option.objects.create(question=Question.objects.get(key="company"), value="often", active=False, order=9,
                              label="Often with someone (Most visits.)", reason="Often with someone")
        SuggestionRule.objects.filter(name="Sometimes with a friend: not Tier 1").update(name="Sometimes with someone: not Tier 1")
        SuggestionRule.objects.filter(name="Sometimes with a friend: tie goes to Tier 3").update(name="Our own tie rule")  # edited by hand
        Section.objects.filter(page__key="journey", key="result_label").update(body="Your membership")
        call_command("backfill_site_data", "--dry-run", stdout=StringIO())
        self.assertEqual(Option.objects.get(pk=sometimes.pk).reason, "Sometimes with someone")  # dry run saves nothing
        call_command("backfill_site_data", stdout=StringIO())
        sometimes.refresh_from_db()
        self.assertEqual((sometimes.label, sometimes.reason), ("Sometimes with a friend (Now and then.)", "Sometimes with a friend"))
        often = Option.objects.get(question__key="company", value="often")
        self.assertEqual((often.label, often.reason, often.active), ("Often with a friend (Most visits.)", "Often with a friend", False))
        self.assertTrue(sometimes.history.filter(label="Sometimes with a friend (Now and then.)").exists())
        self.assertTrue(SuggestionRule.objects.filter(name="Sometimes with a friend: not Tier 1").exists())
        self.assertTrue(SuggestionRule.objects.filter(name="Our own tie rule").exists())
        self.assertEqual(Section.objects.get(page__key="journey", key="result_label").body, "Based on your answers")


class BarryChangesBackfillTests(TestCase):
    """2026-10-29: live has the old wording stored. The data fix changes exact old values only (dry run first), never what was edited."""

    @classmethod
    def setUpTestData(cls):
        seed_all()

    def make_old(self):
        from gold.models import GoldChoice, GoldRule
        from journey.models import Option, Question
        Question.objects.filter(key="industry").update(text="What do you do?")
        Option.objects.filter(question__key="heard_via", value="bml").update(label="BML member")
        Option.objects.filter(question__key="heard_via", value__in=["barry_status", "news_update", "midweek"]).delete()
        Option.objects.filter(question__key="heard_via", value="other").update(order=4)
        GoldChoice.objects.filter(group="where", value="midlands").update(value="rest_of_london", label="Rest of London")
        GoldRule.objects.filter(group="bml", match_value="yes").update(label="BML staff")
        GoldRule.objects.create(group="where", match_value="rest_of_london", label="Rest of London", points=1)

    def run_command(self, *args):
        out = StringIO()
        call_command("backfill_site_data", *args, stdout=out)
        return out.getvalue()

    def test_dry_run_saves_nothing_then_the_real_run_updates_the_old_wording(self):
        from gold import services as gold_services
        from gold.models import GoldApplication, GoldChoice, GoldRule
        from gold.tests.test_gold import application_data
        from journey.models import Option, Question
        self.make_old()
        application = gold_services.submit_application(application_data(location="north_london"))[0]
        GoldApplication.objects.filter(pk=application.pk).update(location="rest_of_london")  # as saved before the change
        text = self.run_command("--dry-run")
        for expected in ("What industry are you in?", "BML staff member", "Barry's status", "Midlands", "Working with BML"):
            self.assertIn(expected, text)
        self.assertEqual(Question.objects.get(key="industry").text, "What do you do?")
        self.assertEqual(GoldApplication.objects.get(pk=application.pk).location, "rest_of_london")
        self.assertFalse(Option.objects.filter(value="barry_status").exists())

        self.run_command()
        self.assertEqual(Question.objects.get(key="industry").text, "What industry are you in?")
        self.assertEqual(Option.objects.get(question__key="heard_via", value="bml").label, "BML staff member")
        options = list(Option.objects.filter(question__key="heard_via", active=True).order_by("order", "value").values_list("value", flat=True))
        self.assertEqual(options[-4:], ["barry_status", "news_update", "midweek", "other"])  # the new ones sit just before Other
        self.assertEqual(GoldApplication.objects.get(pk=application.pk).location, "midlands")
        self.assertEqual(GoldChoice.objects.get(group="where", value="midlands").label, "Midlands")
        self.assertFalse(GoldChoice.objects.filter(value="rest_of_london").exists())
        self.assertEqual(GoldRule.objects.get(group="where", match_value="midlands").points, 1)
        self.assertEqual(GoldRule.objects.get(group="bml", match_value="yes").label, "Working with BML")
        self.assertEqual(GoldRule.objects.get(group="bml", match_value="yes").points, 3)  # the points are untouched
        self.assertIn("Nothing to change", self.run_command())

    def test_edited_values_are_left_alone(self):
        from gold.models import GoldApplication, GoldChoice, GoldRule
        from journey.models import Option, Question
        self.make_old()
        Question.objects.filter(key="industry").update(text="Your line of work?")
        Option.objects.filter(question__key="heard_via", value="bml").update(label="BML team")
        Option.objects.filter(question__key="heard_via", value="other").update(order=7)
        GoldChoice.objects.filter(group="where", value="rest_of_london").update(label="Greater London")
        GoldRule.objects.filter(group="bml", match_value="yes").update(label="BML colleague")
        self.run_command()
        self.assertEqual(Question.objects.get(key="industry").text, "Your line of work?")
        self.assertEqual(Option.objects.get(question__key="heard_via", value="bml").label, "BML team")
        self.assertEqual(Option.objects.get(question__key="heard_via", value="other").order, 10)  # each new option takes Other's place and Other moves down one
        self.assertEqual(Option.objects.get(question__key="heard_via", value="barry_status").order, 7)
        self.assertEqual(GoldChoice.objects.get(group="where", value="rest_of_london").label, "Greater London")
        self.assertEqual(GoldRule.objects.get(group="bml", match_value="yes").label, "BML colleague")
        self.assertFalse(GoldApplication.objects.filter(location="midlands").exists())

    def test_news_update_and_midweek_are_added_before_other_once(self):
        from journey.models import Option
        Option.objects.filter(question__key="heard_via", value__in=["news_update", "midweek"]).delete()
        self.assertIn("News Update", self.run_command("--dry-run"))
        self.assertFalse(Option.objects.filter(value="midweek").exists())
        self.run_command()
        self.run_command()  # twice: no duplicates
        options = list(Option.objects.filter(question__key="heard_via", active=True).order_by("order", "value").values_list("value", flat=True))
        self.assertEqual(options[-3:], ["news_update", "midweek", "other"])
        self.assertEqual(Option.objects.filter(value="midweek").count(), 1)

    def test_when_the_seed_already_made_midlands_the_old_row_is_retired_not_duplicated(self):
        from gold.models import GoldChoice, GoldApplication
        from gold.tests.test_gold import application_data
        from gold import services as gold_services
        GoldChoice.objects.create(group="where", value="rest_of_london", label="Rest of London", order=9)
        application = gold_services.submit_application(application_data())[0]
        GoldApplication.objects.filter(pk=application.pk).update(location="rest_of_london")
        self.run_command()
        self.assertFalse(GoldChoice.objects.get(group="where", value="rest_of_london").active)
        self.assertEqual(GoldChoice.objects.filter(group="where", value="midlands").count(), 1)
        self.assertEqual(GoldApplication.objects.get(pk=application.pk).location, "midlands")


class PrivacyNoticeBackfillTests(TestCase):
    """A database seeded on origin/main (real old parts 2 and 3) gets the WhatsApp wording; edits made by hand elsewhere survive."""

    def setUp(self):
        from content import legal
        from plans.tests.privacy_2026_10_30 import OLD_PART_2, OLD_PART_3

        seed_all()
        self.legal, self.new2, self.new3 = legal, Section.objects.get(page__key="privacy", key="part_2").body, Section.objects.get(page__key="privacy", key="part_3").body
        self.old2, self.old3 = OLD_PART_2, OLD_PART_3
        Section.objects.filter(page__key="privacy", key="part_2").update(body=OLD_PART_2)
        Section.objects.filter(page__key="privacy", key="part_3").update(body=OLD_PART_3)
        Section.objects.filter(page__key="privacy", key="updated").update(body="30 October 2026")
        SiteSettings.objects.update(privacy_version="2026-10-26")

    def body(self, key):
        return Section.objects.get(page__key="privacy", key=key).body

    def run_it(self, *args):
        out = StringIO()
        call_command("backfill_site_data", *args, stdout=out)
        return out.getvalue()

    def test_dry_run_lists_every_change_and_saves_nothing_then_the_run_matches_the_seed(self):
        dry = self.run_it("--dry-run")
        for line in ("part_2: the journey tick", "part_2: WhatsApp block", "part_3: news about", "part_3: withdrawing", "last updated", "privacy version"):
            self.assertIn(line, dry)
        self.assertNotIn("invitation email pixel line", dry)  # origin/main already has that line
        self.assertEqual((self.body("part_2"), self.body("part_3")), (self.old2, self.old3))
        self.assertEqual(SiteSettings.load().privacy_version, "2026-10-26")
        self.run_it()
        self.assertEqual((self.body("part_2"), self.body("part_3"), self.body("updated")), (self.new2, self.new3, self.legal.PRIVACY_UPDATED))
        self.assertEqual(SiteSettings.load().privacy_version, self.legal.PRIVACY_VERSION)
        self.assertIn("Nothing to change.", self.run_it())

    def test_hand_edited_text_stays_and_is_reported_left_alone(self):
        edited3 = self.old3.replace("Basis: your consent.", "Basis: consent (edited).", 1)
        tick = "a tick to say Spa 99 may email you about opening."
        edited2 = self.old2.replace(tick, "a tick to say we may write to you about opening.")
        Section.objects.filter(page__key="privacy", key="part_3").update(body=edited3)
        Section.objects.filter(page__key="privacy", key="part_2").update(body=edited2)
        dry = self.run_it("--dry-run")
        self.assertIn("Left alone", dry)
        self.assertIn("privacy part_2: the journey tick", dry.split("Left alone")[1])
        self.run_it()
        self.assertIn("Basis: consent (edited).", self.body("part_3"))
        self.assertIn("WhatsApping you", self.body("part_3"))
        self.assertIn("we may write to you about opening.", self.body("part_2"))
        self.assertIn(self.legal.WHATSAPP_BLOCK, self.body("part_2"))
