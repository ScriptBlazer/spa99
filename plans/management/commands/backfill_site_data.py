"""One-off update for an EXISTING install after the "data, not code" review fixes (2026-10-22). New installs get all
of this from `seed_phase1`. This command fills the gaps in rows that already exist and changes nothing that was
written by hand:

- site copy that still says "January 2027" gets the {opening} placeholder (the date then lives in Site settings)
- facilities with no picture description get the starting one
- Gold perks with no short phrase get the starting one
- the Shabbos / Yom Tov hours line is written onto the opening rule
- (memberships page, 2026-10-22) plans with no tagline / render get the starting ones, perks with no `pill` get the
  starting one, and the "Not sure?" row gets the new wording only if it still has the exact old wording
- (The spa page, 2026-10-22) facilities get display, image name, focus and soft facts into empty slots only (the
  display is set only on a row that has no facts and no image name yet, so a later edit is never undone); missing
  `spa` copy rows are created; the exact old wording "Eight spaces, one quiet visit.", "Explore your membership" (spa
  closing button) and the massage line "by appointment" (OPS-06) are replaced

- (2026-10-23) facts are filled only on a never-touched row (cleared facts stay cleared); the three picture
  descriptions that no longer match the new photos (cold plunge, showers, massage room) are replaced only while they
  still have the exact old wording; the kitchenette goes from companion to tile only while it still has its seeded
  image and facts; the kitchenette moves after the showers only while all eight orders are still the old seeded ones

- (2026-10-23, round 3) missing rows for the opener lines, amenity moments and kit (`spa`), Gold page notes (`gold`), the
  Memberships "every visit" row and the whole `signin` page are created (never overwritten, never re-created for pages
  you did not ask about); step 2 pills lose "Towel, robe and slippers" only while exactly the old wording; Gold perks
  without a `note` get the starting one; the gym gets its bottle picture name only while it has no small picture at all.
  The last two run only on the first round 3 run (while the `signin` page does not exist), so clearing the gym's picture
  name or removing a note by hand stays cleared

- (Gold approval, 2026-10-23) the `gold_invite` and `gold_active` email rows are created when missing

- ("Register interest" becomes "Register", 2026-10-23) the button / heading / title rows, only while exactly the old wording

- (2026-10-23) the `gold_barry` / `gold_barry_repeat` email rows are renamed `gold_approver` / `gold_approver_repeat`

- (virtual tour, 2026-10-23) the `tour` page and its rows, and the `spa` `tour_link` row, are created when missing

- (legal pages, 2026-10-23) the Privacy notice and Terms of use get their full text (content/legal.py): missing rows are
  created, the "To be supplied." placeholder rows, the empty title row and the "Write to us at" contact row are replaced
  only while they still have exactly that wording, the "Draft." note is hidden while unchanged, and the privacy version
  in Site settings goes from "draft-1" to the dated version (people who accepted "draft-1" keep that record)
  (review round, same day) privacy parts still exactly as first written get the corrected text (Sentry wording, change
  history, Gold consents, optional details, tour storage, team sign-ins)

- (2026-11-21) the privacy line about the Ask us chat no longer says an email unlocks prices (exact old line only)

- (2026-10-26) "with someone" becomes "with a friend" (journey Company options and their reasons, the two guest suggestion
  rule names); the journey result label "Your membership" becomes "Based on your answers". Exact old wording only, so
  hand edits are kept; saved one by one so the change is in the history

- (Barry's changes, 2026-10-29) "What do you do?" becomes "What industry are you in?"; the heard_via option "BML member" becomes
  "BML staff member" and "Barry's status" (`barry_status`) is added before Other; Location "Rest of London" becomes "Midlands"
  (the Gold choice row, any rating row and any existing application go from `rest_of_london` to `midlands`); the rating reason
  "BML staff" becomes "Working with BML". Exact old wording only, so a row you edited is left alone.

- (cosmetic and WhatsApp, 2026-10-29) the Gold Card is described as "For BML clients: past, present and future." (Gold page hero,
  meta description and "who" note, home teaser, memberships line, journey Gold panel and line, the Gold plan's short description,
  the chat FAQ "What is the Gold Card?"): exact old wording only, so a row edited by hand is left alone. WhatsApp: while
  `whatsapp_number` is empty and the old `discount_contact_url` is a `https://wa.me/<digits>` link, the digits are copied into it
  (the saved message keeps the default from the migration). Never overwrites a number or message that is already set.

- (Privacy notice, 2026-10-30 to 2026-11-04) line by line on what is saved, so an admin's edits elsewhere stay: the invitation pixel line, the
  journey tick wording (email and WhatsApp, "opening and offers"), the WhatsApp block (part 2), the two part 3 lines, "Last updated" (3 November 2026;
  only if it still has an older date) and the privacy version (to the current one, only from an older one). On 2026-11-05 the
  WhatsApp block's Twilio / "Reply STOP" wording is replaced by the plain wording (the Office no longer sends WhatsApp through Twilio) and "Last updated" and the version move to 5 November / 2026-11-05. A line whose old wording was edited
  by hand is not changed and is listed as "Left alone".

- (Office 2, 2026-11-05) the saved Office dashboard default range moves from 7 days to All time (any other choice stays).

- (WhatsApp, 2026-11-03) the journey "Not you? Use another email" button (`journey` page, `not_you` row) becomes "Not you? Start again" (it now
  clears name, email and mobile): only while it still has exactly the old wording.

- (SEO, 2026-11-30) page titles and meta descriptions for home, spa, tour, memberships, book and visit (docs/features/seo.md S1), only
  while the row still has exactly the old seeded text; the business details for Google (phone, Instagram, map position) are filled
  into Site settings only while empty (the Google listing link is left for System).

Not a migration, on purpose. `--dry-run` shows what would change and saves nothing. Safe to run twice."""
import re
from collections import Counter

from django.core.management.base import BaseCommand
from django.db import transaction

from content import seed as content_seed
from content.models import Page, Section
from journey import seed as journey_seed
from journey.models import Option, Question, SuggestionRule
from plans import seed as plans_seed
from plans.models import Facility, OpeningRule, Plan, SiteSettings

OLD_OPENING = "January 2027"
# Seeded picture descriptions that no longer match the realistic photos (2026-10-23): replaced only while exactly this.
OLD_FACILITY_ALTS = {
    "cold-plunge": ("Cold plunge pool set into a travertine floor",),
    "showers": ("Rain showers behind walnut slatted screens",),
    "massage-room": ("Massage room with a walnut table", "Massage room with a made-up table and the swan on a timber slatted wall"),
}


def _swap(text):
    return text.replace(OLD_OPENING, "{opening}") if text and OLD_OPENING in text else text


def backfill():
    """Apply the updates. Returns Counter of 'what' -> rows changed."""
    changed = Counter()
    for section in Section.objects.all():
        new = {f: _swap(getattr(section, f)) for f in ("heading", "body", "cta_label")}
        if any(new[f] != getattr(section, f) for f in new):
            for field, value in new.items():
                setattr(section, field, value)
            section.save()
            changed["content.Section (opening placeholder)"] += 1
    for page in Page.objects.all():
        if _swap(page.meta_description) != page.meta_description:
            page.meta_description = _swap(page.meta_description)
            page.save()
            changed["content.Page (opening placeholder)"] += 1

    alts = {row[0]: row[4] for row in plans_seed.FACILITIES}
    for facility in Facility.objects.all():
        if facility.slug not in alts:
            continue
        if facility.image_alt == "" or facility.image_alt in OLD_FACILITY_ALTS.get(facility.slug, ()):  # exact old wording only
            facility.image_alt = alts[facility.slug]
            facility.save()
            changed["plans.Facility (picture description)"] += 1

    gold = Plan.objects.filter(slug="gold").first()
    phrases = {p["key"]: p["phrase"] for data in plans_seed.PLANS if data["slug"] == "gold" for p in data["perks"] if p.get("phrase")}
    if gold is not None:
        perks, touched = [dict(p) for p in gold.perks or []], False
        for perk in perks:
            if not perk.get("phrase") and perk.get("key") in phrases:
                perk["phrase"], touched = phrases[perk["key"]], True
        if touched:
            gold.perks = perks
            gold.save()
            changed["plans.Plan (Gold perk phrases)"] += 1

    for rule in OpeningRule.objects.filter(kind=OpeningRule.CLOSE_BEFORE_CANDLES, public_note=""):
        rule.public_title = rule.public_title or plans_seed.SHABBOS_TITLE
        rule.public_note = plans_seed.SHABBOS_NOTE
        rule.save()
        changed["plans.OpeningRule (Shabbos line)"] += 1

    for data in plans_seed.PLANS:  # memberships page: tagline, render, perk chips (only into empty slots)
        plan = Plan.objects.filter(slug=data["slug"]).first()
        if plan is None:
            continue
        touched = False
        for field in ("tagline", "render"):
            if data.get(field) and not getattr(plan, field):
                setattr(plan, field, data[field])
                touched = True
        pills = {p["key"]: p["pill"] for p in data["perks"] if p.get("pill")}
        perks = [dict(p) for p in plan.perks or []]
        for perk in perks:
            if not perk.get("pill") and perk.get("key") in pills:
                perk["pill"], touched = pills[perk["key"]], True
        if touched:
            plan.perks = perks
            plan.save()
            changed["plans.Plan (memberships page: tagline, render, pills)"] += 1

    not_sure = Section.objects.filter(page__key="memberships", key="not_sure", heading="Not sure? Find yours.").first()
    if not_sure is not None:
        not_sure.heading = "Not sure?"
        if not_sure.cta_label == "Explore your membership":
            not_sure.cta_label = "Tailor your membership"
        not_sure.save()
        changed["content.Section (memberships: Not sure?)"] += 1

    changed.update(_spa_page())
    changed.update(_ice_bucket_2026_10_26())
    changed.update(_home_opening_label())
    changed.update(_round_3())
    changed.update(_journey_and_gold_2026_10_23())
    changed.update(_virtual_tour())
    changed.update(_gold_invite_emails())
    changed.update(_approver_email_rows())
    changed.update(_gold_bml_no_off())
    changed.update(_industry_gold_points())
    changed.update(_legal_pages())
    changed.update(_barry_changes_2026_10_29())
    changed.update(_whatsapp_and_gold_2026_10_29())
    changed.update(_privacy_notice_2026_11_04())
    changed.update(_privacy_notice_2026_11_21())
    changed.update(_privacy_chat_email_2026_11_21())
    changed.update(_heard_via_papers_2026_11_21())
    changed.update(_journey_required_2026_11_21())
    changed.update(_industry_other_under_industry_2026_11_21())
    changed.update(_not_you_start_again_2026_11_03())
    changed.update(_dashboard_all_time_2026_11_05())
    changed.update(_signin_caption_2026_11_27())
    changed.update(_seo_2026_11_30())
    return changed


def _dashboard_all_time_2026_11_05():
    """(Office 2) The Office dashboard opens on All time: a saved default still on the old 7 days moves; any other choice stays."""
    from system.models import SiteDefaults

    moved = SiteDefaults.objects.filter(dashboard_range="7d").update(dashboard_range="all")
    return {"system.SiteDefaults (dashboard default range: All time)": moved} if moved else {}


OLD_INDUSTRY_TEXT, NEW_INDUSTRY_TEXT = "What do you do?", "What industry are you in?"
OLD_BML_OPTION, NEW_BML_OPTION = "BML member", "BML staff member"
OLD_BML_REASON, NEW_BML_REASON = "BML staff", "Working with BML"
OLD_LOCATION, NEW_LOCATION = ("rest_of_london", "Rest of London"), ("midlands", "Midlands")


def _midlands(changed):
    """Rest of London becomes Midlands, only while the choice row still has its exact old label (or there is no row). Applications
    are saved one by one so the change is in their history."""
    from gold.models import GoldApplication, GoldChoice, GoldRule

    old_value, old_label = OLD_LOCATION
    new_value, new_label = NEW_LOCATION
    row = GoldChoice.objects.filter(group="where", value=old_value).first()
    # Edge case: if the Rest of London row was deleted by hand (there is no row), applications and any rating row are still converted,
    # and the Midlands choice comes from the seed (a missing choice is never created here).
    if row is not None and row.label != old_label:
        return  # edited in Control: left alone, with its applications
    if row is not None:
        if GoldChoice.objects.filter(group="where", value=new_value).exists():  # the seed already made Midlands: retire the old row
            if row.active:
                row.active = False
                row.save()
                changed["gold.GoldChoice (Rest of London retired)"] += 1
        else:
            row.value, row.label = new_value, new_label
            row.save()
            changed["gold.GoldChoice (Rest of London becomes Midlands)"] += 1
    for rule in GoldRule.objects.filter(group="where", match_value=old_value, label__in=[old_label, ""]):
        if GoldRule.objects.filter(group="where", match_value=new_value).exists():
            continue  # a Midlands rule exists: the old one is left as it is
        rule.match_value, rule.label = new_value, new_label
        rule.save()
        changed["gold.GoldRule (Rest of London becomes Midlands)"] += 1
    for application in GoldApplication.objects.filter(location=old_value):
        application.location = new_value
        application.save()
        changed["gold.GoldApplication (location Rest of London becomes Midlands)"] += 1


GOLD_LINE = "A free membership{gold_star} for BML clients, past, present and future, by approval."
OLD_GOLD_SECTIONS = [  # page key, section key, field, old values (the original, then the brief interim wording), new value (2026-10-29)
    ('home', 'gold_teaser', "body", ('For people in property. Free{gold_star}, by application.', 'For BML clients: past, present and future. Free{gold_star}, by application.'), 'A free membership{gold_star} for BML clients, past, present and future, by approval.'),
    ('memberships', 'gold_line', "body", ('There is also the Gold Card, for people in property.', 'There is also the Gold Card, for BML clients: past, present and future.'), 'There is also the Gold Card, a free membership for BML clients, by approval.'),
    ('memberships', 'gold_cta', "body", ('The Gold Card is free{gold_star}, by application.', 'The Gold Card is for BML clients: past, present and future. Free{gold_star}, by application.'), 'The Gold Card: a free membership{gold_star} for BML clients, past, present and future, by approval.'),
    ('gold', 'hero', "body", ('For people who own, build and manage property. Free{gold_star}, by application.', 'For BML clients: past, present and future. Free{gold_star}, by application.'), 'A free membership{gold_star} for BML clients, past, present and future, by approval.'),
    ('gold', 'who_note', "body", ("Not in property? You're still welcome to apply.", "Not a BML client yet? You're still welcome to apply."), "Every application is reviewed personally. Not a BML client yet? You're still welcome to apply."),
    ('journey', 'gold_panel', "body", ("With your line of work, you may be invited to hold the Gold Card. It's free{gold_star}, by application, and your answers come with you.", "The Gold Card is for BML clients: past, present and future. It's free{gold_star}, by application, and your answers come with you."), 'The Gold Card is a free membership{gold_star} for BML clients, past, present and future, by approval. Your answers come with you.'),
    ('journey', 'gold_line', "body", ('You may be eligible for the Gold Card.', 'The Gold Card is for BML clients: past, present and future.'), 'The Gold Card: a free membership for BML clients, by approval.'),
    ("gold", "who", "body",
     ("Owners and investors\nDevelopers\nBlock, estate and portfolio managers\nPeople at property and management firms\nAgents and brokers\nProperty lawyers",),
     "Current BML clients\nPast BML clients\nFuture BML clients"),
]
OLD_GOLD_META = ("gold", ('The Spa 99 Gold Card: free{gold_star}, by application, for people in property.', 'The Spa 99 Gold Card: free{gold_star}, by application, for BML clients: past, present and future.'), 'The Spa 99 Gold Card: a free membership for BML clients, past, present and future, by approval.')
OLD_GOLD_PLAN = (('Free{gold_star}, by application. For people in property.', 'Free{gold_star}, by application. For BML clients: past, present and future.'), GOLD_LINE)
OLD_GOLD_FAQ = (('The Gold Card is for people who own, build and manage property: owners and investors, developers, block, estate and portfolio managers, people at property and management firms, agents and brokers, and property lawyers. Not in property? You are still welcome to apply. It holds the fullest membership, and a little more. It is by application: each application is read personally, and if it is a fit, we invite you.', 'The Gold Card is for BML clients: past, present and future. Not a BML client yet? You are still welcome to apply. It holds the fullest membership, and a little more. It is by application: each application is read personally, and if it is a fit, we invite you.'), 'The Gold Card is a free membership for BML clients, past, present and future, by approval. Every application is reviewed personally, so being a BML client does not make it automatic. Not a BML client yet? You are still welcome to apply. It holds the fullest membership, and a little more. If it is a fit, we invite you.')
WA_LINK = re.compile(r"^https://wa\.me/(\d{8,15})/?$")


def _whatsapp_and_gold_2026_10_29():
    """Gold wording and the WhatsApp number (2026-10-29). Exact old values only; saved one by one so the change is in the history."""
    from chat.models import FaqItem
    from plans.models import SiteSettings

    changed = Counter()
    for page_key, key, field, olds, new in OLD_GOLD_SECTIONS:
        for section in Section.objects.filter(page__key=page_key, key=key, **{f"{field}__in": olds}):
            setattr(section, field, new)
            section.save()
            changed["content.Section (Gold: for BML clients)"] += 1
    key, olds, new = OLD_GOLD_META
    for page in Page.objects.filter(key=key, meta_description__in=olds):
        page.meta_description = new
        page.save()
        changed["content.Page (Gold meta description)"] += 1
    for plan in Plan.objects.filter(slug="gold", short_description__in=OLD_GOLD_PLAN[0]):
        plan.short_description = OLD_GOLD_PLAN[1]
        plan.save()
        changed["plans.Plan (Gold short description)"] += 1
    for item in FaqItem.objects.filter(question="What is the Gold Card?", answer__in=OLD_GOLD_FAQ[0]):
        item.answer = OLD_GOLD_FAQ[1]
        item.save()
        changed["chat.FaqItem (What is the Gold Card?)"] += 1
    site = SiteSettings.load()
    match = WA_LINK.match(site.discount_contact_url or "")
    if match and not site.whatsapp_number:
        site.whatsapp_number = match.group(1)
        site.save()
        changed["plans.SiteSettings (WhatsApp number from the old link)"] += 1
    return changed


def _barry_changes_2026_10_29():
    """Barry's questionnaire changes (2026-10-29). New installs get them from the seeds; this updates live rows by exact old value."""
    from gold.models import GoldRule

    changed = Counter()
    for question in Question.objects.filter(key="industry", text=OLD_INDUSTRY_TEXT):
        question.text = NEW_INDUSTRY_TEXT
        question.save()
        changed["journey.Question (What industry are you in?)"] += 1
    for option in Option.objects.filter(question__key="heard_via", value="bml", label=OLD_BML_OPTION):
        option.label = NEW_BML_OPTION
        option.save()
        changed["journey.Option (BML staff member)"] += 1
    heard = Question.objects.filter(key="heard_via").first()
    if heard is not None and not Option.objects.filter(question=heard, value="barry_status").exists():
        other = Option.objects.filter(question=heard, value="other").first()
        order = other.order if other is not None else Option.objects.filter(question=heard).count() + 1
        if other is not None:  # the new option takes Other's place and Other moves down one (an edited order keeps its gap)
            other.order += 1
            other.save()
        Option.objects.create(question=heard, value="barry_status", label="Barry's status", order=order)
        changed["journey.Option (Barry's status added)"] += 1
    for rule in GoldRule.objects.filter(group="bml", match_value="yes", label=OLD_BML_REASON):
        rule.label = NEW_BML_REASON
        rule.save()
        changed["gold.GoldRule (Working with BML)"] += 1
    _midlands(changed)
    return changed


def _heard_via_papers_2026_11_21():
    """Moishe 2026-11-21: "News Update" and "Midweek" added to How did you hear about us?, before Other. Created only when missing."""
    changed = Counter()
    heard = Question.objects.filter(key="heard_via").first()
    if heard is None:
        return changed
    for value, label in (("news_update", "News Update"), ("midweek", "Midweek")):
        if Option.objects.filter(question=heard, value=value).exists():
            continue
        other = Option.objects.filter(question=heard, value="other").first()
        order = other.order if other is not None else Option.objects.filter(question=heard).count() + 1
        if other is not None:  # the new option takes Other's place and Other moves down one
            other.order += 1
            other.save()
        Option.objects.create(question=heard, value=value, label=label, order=order)
        changed[f"journey.Option ({label} added)"] += 1
    return changed


def _journey_required_2026_11_21():
    """Moishe 2026-11-21: nothing optional in the journey. The questions in journey_seed.REQUIRED_KEYS (the two typed follow-ups
    included) move from min_choices 0 to 1; any other value is a choice made in Control and stays. The words "Please write a few
    words." are added when missing, and the "About you." line stops saying Optional (only while it still has its exact old words)."""
    changed = Counter()
    page = Page.objects.filter(key="journey").first()
    # Once only: this step also adds the need_text words, so their presence means it has run. A later run must not undo a
    # question Moishe has since made optional in Control.
    first_run = page is None or not Section.objects.filter(page=page, key="need_text").exists()
    for question in Question.objects.filter(key__in=journey_seed.REQUIRED_KEYS, min_choices=0) if first_run else []:
        question.min_choices = 1
        question.save()  # one by one, so history records it
        changed["journey.Question (answer required)"] += 1
    if page is not None:
        sections = Section.objects.filter(page=page)
        need = content_seed.PAGES["journey"][2]
        text = next(row for row in need if row[0] == "need_text")
        if not sections.filter(key="need_text").exists():
            Section.objects.create(page=page, key="need_text", heading=text[1], body=text[2], cta_label=text[3], cta_url=text[4],
                                   order=(sections.order_by("-order").values_list("order", flat=True).first() or 0) + 1)
            changed["content.Section (journey: Please write a few words.)"] += 1
        about = sections.filter(key="screen_4", body="Optional, and only to suggest the right fit.").first()
        if about is not None:
            about.body = "Only to suggest the right fit."
            about.save()
            changed["content.Section (journey: About you. no longer optional)"] += 1
    return changed


def _legal_pages():
    """2026-10-23: the real Privacy notice and Terms of use. Never overwrites a row edited in Control."""
    from content import legal
    from plans.models import SiteSettings

    changed = Counter()
    pages = list(content_seed.PAGES)
    for page_key in ("privacy", "terms"):
        title, description, sections = content_seed.PAGES[page_key]
        page, made = Page.objects.get_or_create(key=page_key, defaults={
            "title": title, "meta_description": description, "order": pages.index(page_key) + 1})
        if made:
            changed["content.Page (legal pages)"] += 1
        touched = False
        for field, (old, new) in legal.OLD_PAGE_TEXT.get(page_key, {}).items():
            if getattr(page, field) == old:
                setattr(page, field, new)
                touched = True
        if touched:
            page.save()
            changed["content.Page (legal title and description)"] += 1
        for order, (key, heading, body, cta_label, cta_url) in enumerate(sections, start=1):
            section = Section.objects.filter(page=page, key=key).first()
            if section is None:
                Section.objects.create(page=page, key=key, heading=heading, body=body, cta_label=cta_label,
                                       cta_url=cta_url, order=order)
                changed["content.Section (legal rows created)"] += 1
                continue
            placeholder = (section.body == legal.OLD_PLACEHOLDER_BODY
                           or (key == "contact" and section.body == legal.OLD_CONTACT_BODY)
                           or (key == "body" and section.body == "" and section.heading == legal.OLD_BODY_HEADINGS[page_key]))
            if placeholder:
                section.heading, section.body, section.order = heading, body, order
                section.save()
                changed["content.Section (legal placeholder text replaced)"] += 1
        if page_key == "privacy":  # review round (2026-10-23): rows still exactly the first text get the corrected text
            bodies = {key: body for key, _, body, _, _ in sections}
            for key, old_body in legal.ROUND_1_PRIVACY_BODIES.items():
                for section in Section.objects.filter(page=page, key=key, body=old_body):
                    section.body = bodies[key]
                    section.save()
                    changed["content.Section (privacy notice review corrections)"] += 1
        for note in Section.objects.filter(page=page, key="draft_note", body=legal.OLD_DRAFT_NOTE, visible=True):
            note.visible = False
            note.save()
            changed["content.Section (legal draft note hidden)"] += 1

    site = SiteSettings.load()
    if site.privacy_version == "draft-1":
        site.privacy_version = legal.PRIVACY_VERSION
        site.save()
        changed["plans.SiteSettings (privacy version)"] += 1
    return changed


LEFT_ALONE = "Left alone (edited by hand, change it in Control): "  # a changed-count key with this start is printed as "Left alone", not "Changed"


def _edit_privacy_section(page, key, edits, changed, label):
    """Apply each (name, old text, new text) to the saved body only where the old text is still in it, one counted line per edit.
    Text an admin changed elsewhere is never touched; an edit whose old text is gone is reported as left alone."""
    for section in Section.objects.filter(page=page, key=key):
        body = section.body
        for name, old, new in edits:
            if new in body:
                continue  # already says it
            if old in body:
                body = body.replace(old, new, 1)
                changed[f"content.Section (privacy {key}: {name})"] += 1
            else:
                changed[f"{LEFT_ALONE}privacy {key}: {name}"] += 1
        if body != section.body:
            section.body = body
            section.save()


def _whatsapp_block(page, changed):
    """The WhatsApp block of part 2: added when the part has none; the Twilio / "Reply STOP" wording saved on live until 2026-11-05 is swapped for the plain wording. A block an admin edited
    (it has the heading but not the exact old text) is not touched and is listed as left alone; so is a part with no place to put it."""
    from content import legal as legal_text

    for section in Section.objects.filter(page=page, key="part_2"):
        body = section.body
        if legal_text.WHATSAPP_BLOCK in body:
            continue
        if legal_text.OLD_WHATSAPP_BLOCK in body:
            body, label = body.replace(legal_text.OLD_WHATSAPP_BLOCK, legal_text.WHATSAPP_BLOCK, 1), "WhatsApp block"
        elif "### WhatsApp" not in body and "### Our team" in body:
            body, label = body.replace("### Our team", legal_text.WHATSAPP_BLOCK + "\n### Our team", 1), "WhatsApp block"
        else:
            changed[f"{LEFT_ALONE}privacy part_2: WhatsApp block"] += 1
            continue
        section.body = body
        section.save()
        changed[f"content.Section (privacy part_2: {label})"] += 1


def _privacy_notice_2026_11_04():
    """Privacy notice, applied line by line to what is saved (the old wording is the real text on origin/main), so a part an admin edited
    elsewhere still gets the new lines and keeps their edit. Covers 2026-10-30 (invitation email pixel line), 2026-11-03/04 (WhatsApp:
    the journey tick, the WhatsApp block in part 2, the withdrawal and basis lines in part 3, "Last updated", the privacy version)."""
    from content import legal

    changed = Counter()
    page = Page.objects.filter(key="privacy").first()
    if page is None:
        return changed
    mailbox = "- Emails you send us, kept in our mailbox.\n"
    _whatsapp_block(page, changed)
    _edit_privacy_section(page, "part_2", [
        ("invitation email pixel line", mailbox, legal.INVITE_OPEN_LINE + "\n" + mailbox),
        ("the journey tick says email and WhatsApp", "a tick to say Spa 99 may email you about opening. We keep",
         "a tick to say Spa 99 may email and WhatsApp you about opening and offers. We keep"),
    ], changed, "part_2")
    _edit_privacy_section(page, "part_3", [
        ("news about opening and offers", "send news about the opening and to understand", "send news about the opening and offers, and to understand"),
        ("withdrawing stops WhatsApp too", "we then stop emailing you and delete the address.", "we then stop emailing and WhatsApping you and delete the address."),
    ], changed, "part_3")
    for section in Section.objects.filter(page=page, key="updated", body__in=["3 November 2026", "30 October 2026", "28 October 2026", "26 October 2026"]):
        section.body = legal.PRIVACY_UPDATED
        section.save()
        changed["content.Section (privacy notice: last updated)"] += 1
    from plans.models import SiteSettings

    site = SiteSettings.load()
    says_it = Section.objects.filter(page=page, key="part_2", body__contains=legal.WHATSAPP_BLOCK).exists()
    if site.privacy_version in ("2026-11-03", "2026-10-26", "2026-10-23", "draft-1") and says_it:  # the notice now says it: new sign-ups record the new version (nobody is asked to accept again; old records stay as they were)
        site.privacy_version = legal.PRIVACY_VERSION
        site.save()
        changed["plans.SiteSettings (privacy version)"] += 1
    return changed


def _privacy_notice_2026_11_21():
    """2026-11-21 (Analytics plus): the visitor counter paragraph says what else is noted. Added after the "name of the website" line only
    where that line is still there; "Last updated" moves only when the notice now says it. The privacy version is left as it is (nobody is asked to accept again)."""
    from content import legal

    changed = Counter()
    page = Page.objects.filter(key="privacy").first()
    if page is None:
        return changed
    anchor = "Only the name, never the full address."
    _edit_privacy_section(page, "part_5", [("visitor counter: device, country, time on page, taps, campaign tags", anchor, anchor + "\n" + legal.VISITOR_COUNTER_MORE)],
                          changed, "part_5")
    if Section.objects.filter(page=page, key="part_5", body__contains=legal.VISITOR_COUNTER_MORE).exists():
        for section in Section.objects.filter(page=page, key="updated", body="5 November 2026"):
            section.body = legal.PRIVACY_UPDATED
            section.save()
            changed["content.Section (privacy notice: last updated)"] += 1
    return changed


def _privacy_chat_email_2026_11_21():
    """2026-11-21: the Ask us chat no longer asks for an email, so the privacy line about it changes. Exact old line only (a part edited by hand
    is reported as left alone); the privacy version and "Last updated" are left as they are."""
    changed = Counter()
    page = Page.objects.filter(key="privacy").first()
    if page is None:
        return changed
    old = ("- What you type to the assistant and its replies, with the time. If you gave your email to see prices, or you are "
           "signed in, the chat is linked to it. We do not store your IP address with a chat.")
    new = ("- What you type to the assistant and its replies, with the time. If you are signed in, the chat is linked to your account. "
           "Chats from before 21 November 2026 may be linked to an email given in the chat. We do not store your IP address with a chat.")
    _edit_privacy_section(page, "part_2", [("Ask us chat no longer asks for an email", old, new)], changed, "part_2")
    return changed


def _not_you_start_again_2026_11_03():
    """2026-11-03: "Not you? Use another email" becomes "Not you? Start again", exact old wording only (a row edited by hand is left alone)."""
    changed = Counter()
    for section in Section.objects.filter(page__key="journey", key="not_you", cta_label="Not you? Use another email"):
        section.cta_label = "Not you? Start again"
        section.save()
        changed["content.Section (journey: Not you? Start again)"] += 1
    return changed


def _gold_invite_emails():
    """2026-10-23 (Gold approval): the two email rows are created when missing, never overwritten."""
    from notifications.models import NotificationTemplate
    from notifications.seed import DEFAULT_SUBJECTS

    changed = Counter()
    for key in ("gold_invite", "gold_active"):
        subject, note = DEFAULT_SUBJECTS[key]
        _, created = NotificationTemplate.objects.get_or_create(key=key, defaults={"subject": subject, "note": note})
        if created:
            changed["notifications.NotificationTemplate (Gold approval emails)"] += 1
    return changed


def _gold_bml_no_off():
    """2026-10-23 (Moishe): "Do you work with BML?" offers only Yes and Not yet. The "No" choice is switched off,
    never deleted, so older applications that answered No still read correctly."""
    from gold.models import GoldChoice

    changed = Counter()
    updated = GoldChoice.objects.filter(group="bml", value="no", active=True).update(active=False)
    if updated:
        changed["gold.GoldChoice (BML: No switched off)"] += updated
    return changed


def _industry_gold_points():
    """2026-10-23 (Moishe): Finance, Business owner and Law reach the Gold suggestion (3 points each, like a property
    owner). Only options still at 0 are set, so a value already changed in System is never overwritten."""
    from journey.models import Option
    from journey.seed import INDUSTRY_GOLD_POINTS

    changed = Counter()
    for value, points in INDUSTRY_GOLD_POINTS.items():
        if not points:
            continue
        updated = Option.objects.filter(question__key="industry", value=value, gold_points=0).update(gold_points=points)
        if updated:
            changed[f"journey.Option (industry {value}: {points} Gold points)"] += updated
    return changed


def _approver_email_rows():
    """2026-10-23: the `gold_barry` email rows are renamed `gold_approver` (keeping any subject edited in Control). If the
    new row was already created from the seed and still has its starting subject, the old edited row replaces it."""
    from notifications.models import NotificationTemplate
    from notifications.seed import DEFAULT_SUBJECTS, LEGACY_KEYS

    changed = Counter()
    for new_key, old_key in LEGACY_KEYS.items():
        old = NotificationTemplate.objects.filter(key=old_key).first()
        if old is None:
            continue
        new = NotificationTemplate.objects.filter(key=new_key).first()
        if new is not None:
            if new.subject != DEFAULT_SUBJECTS[new_key][0]:
                continue  # the new row was edited by hand: leave both, change nothing
            new.delete()
        old.key = new_key
        old.note = DEFAULT_SUBJECTS[new_key][1]
        old.save()
        changed["notifications.NotificationTemplate (gold_barry renamed gold_approver)"] += 1
    return changed


def _virtual_tour():
    """2026-10-23: the `tour` page and its rows are created when missing (the spa `tour_link` row is created by
    `_spa_page`, which creates every missing spa row). Existing rows are never touched."""
    changed = Counter()
    title, description, sections = content_seed.PAGES["tour"]
    page, made = Page.objects.get_or_create(key="tour", defaults={
        "title": title, "meta_description": description, "order": list(content_seed.PAGES).index("tour") + 1})
    if made:
        changed["content.Page (virtual tour)"] += 1
    for order, (key, heading, body, cta_label, cta_url) in enumerate(sections, start=1):
        _, made = Section.objects.get_or_create(page=page, key=key, defaults={
            "heading": heading, "body": body, "cta_label": cta_label, "cta_url": cta_url, "order": order})
        changed["content.Section (virtual tour rows)"] += made
    return +changed


# (2026-10-23) exact old wording only; anything an admin has edited is left alone.
OLD_JOURNEY_HELP = {"time": "Choose any that fit.", "facilities": "Choose as many as you like."}
_KIT_TAIL = "\nSlippers | slippers | 62% 60%\nToiletries | toiletries | 50% 55%"
OLD_KIT_BODIES = [  # every earlier seeded kit body (exact matches only)
    "Towels | towel-bench | 45% 50%\nRobe | robe | 100% 38%" + _KIT_TAIL,
    "Towels | towel-bench | 45% 50%\nRobe | robe | 66% 38%" + _KIT_TAIL,
    "Towels | towel-bench-portrait | 50% 45%\nRobe | robe | 66% 38%" + _KIT_TAIL,
]
OLD_SECTION_TEXT = [  # page key, section key, field, old value, new value
    ("journey", "change_answers", "cta_label", "Change my answers", "Start again"),
    ("gold-apply", "screen_1", "heading", "Your property.", "About you."),
    ("gold-apply", "screen_1", "body", "A few taps about your work in property.", "A few taps, so we know you."),
    # Round 4 (2026-10-23): no promises of amenities, and the opening date reads "Launching ..."
    ("home", "opening", "heading", "Launching {opening}.", "{opening}."),  # 2026-10-23 (later): "Launching" is a label row now
    ("home", "opening", "heading", "{opening}.", "{opening}"),  # Moishe 2026-11-27: no full stop after the date ("Launching 2027")
    ("spa", "opener_4", "body", "Your robe and slippers are waiting.", "Take your time. Nothing here is rushed."),
    ("spa", "moment_shower", "heading", "In every shower.", "Between rounds."),
    ("spa", "moment_shower", "body", "Toiletries in the swan bottles. A fresh towel on the rail.",
     "Warm water, cool stone and a moment to yourself."),
    ("spa", "moment_slippers", "heading", "Soft underfoot.", "Unhurried."),
    ("spa", "moment_slippers", "body", "Swan slippers, from the lockers to the loungers.",
     "From the lockers to the loungers, at your own pace."),
    ("spa", "moment_tote", "heading", "On the way out.", "Until next time."),
    ("spa", "arrive_kit", "heading", "Every visit includes", "The details."),
    *[("spa", "arrive_kit", "body", old, content_seed.KIT_BODY) for old in OLD_KIT_BODIES],
    ("memberships", "every_visit", "body", "Every visit: {kit}, and every room.", "Every visit: every room, as long as you like."),
    ("spa", "step_2", "body", "A towel, robe and slippers are waiting.", "Leave the day at the door."),
    # "Register interest" becomes "Register" everywhere (2026-10-23, owner decision)
    ("home", "opening", "cta_label", "Register interest", "Register"),
    ("memberships", "register_label", "cta_label", "Register interest", "Register"),
    ("memberships", "continue", "body", "Register your interest. Nothing to pay now.", "Register. Nothing to pay now."),
    ("journey", "result_cta", "cta_label", "Register interest in {plan}", "Register for {plan}"),
    ("book", "placeholder", "cta_label", "Register interest", "Register"),
    ("register", "intro", "heading", "Register interest", "Register"),
    ("journey", "result_label", "body", "Your membership", "Based on your answers"),  # 2026-10-26
]
# (page key, field, old value, new value) for the Page row itself
OLD_PAGE_TEXT = [
    ("register", "title", "Register interest", "Register"),
    ("register", "meta_description", "Register your interest in Spa 99.", "Register at Spa 99. Nothing to pay now."),
]
# Retired, never deleted: hidden from new journeys, old answers keep their label. (question, value, old label)
OLD_RETIRED_OPTIONS = [("company", "often", "Often with someone (Most visits.)"), ("heard_via", "instagram", "Instagram"),
                       ("heard_via", "walking_past", "Walking past")]
# 2026-10-26: "with someone" becomes "with a friend". (question, value, field, old, new); exact old wording only.
OLD_FRIEND_WORDING = [
    ("company", "sometimes", "label", "Sometimes with someone (A friend now and then.)", "Sometimes with a friend (Now and then.)"),
    ("company", "sometimes", "reason", "Sometimes with someone", "Sometimes with a friend"),
    ("company", "often", "label", "Often with someone (Most visits.)", "Often with a friend (Most visits.)"),
    ("company", "often", "reason", "Often with someone", "Often with a friend"),
]
OLD_TO_NEW_LABEL = {old: new for _, _, field, old, new in OLD_FRIEND_WORDING if field == "label"}
OLD_FRIEND_RULES = {"Sometimes with someone: not Tier 1": "Sometimes with a friend: not Tier 1",
                    "Sometimes with someone: tie goes to Tier 3": "Sometimes with a friend: tie goes to Tier 3"}
OLD_SOMETIMES_POINTS = {"tier-2": 1, "tier-3": 1}


def _journey_options_2026_10_23():
    """Company has two answers, 'Sometimes' leans to Tier 3 (GST-01); 'How did you hear' loses two answers."""
    changed = Counter()
    for key, value, label in OLD_RETIRED_OPTIONS:
        changed["journey.Option (retired)"] += Option.objects.filter(
            question__key=key, value=value, label__in=[label, OLD_TO_NEW_LABEL.get(label, label)], active=True).update(active=False)
    for option in Option.objects.filter(question__key="company", value="sometimes", plan_points=OLD_SOMETIMES_POINTS):
        option.plan_points = {"tier-3": 3}
        option.save()
        changed["journey.Option (Sometimes leans to Tier 3)"] += 1
    for option in Option.objects.filter(question__key="heard_via", value="bml", label="BML"):
        option.label = "BML member"
        option.save()
        changed["journey.Option (BML member)"] += 1
    social = Question.objects.filter(key="heard_via").first()
    if social is not None and Option.objects.filter(question=social, value="bml", label="BML member").exists():
        _, made = Option.objects.get_or_create(question=social, value="social_media", defaults={"label": "Social media", "order": 4})
        changed["journey.Option (Social media)"] += made
    for rule in SuggestionRule.objects.filter(name="Evenings with guests: towards Tier 3"):
        olds = ([{"question": "company", "any_of": ["often"]}], [{"question": "company", "any_of": ["sometimes"]}])
        if rule.conditions[1:] in olds:  # exact old conditions only
            rule.conditions = rule.conditions[:1] + [{"question": "company", "any_of": journey_seed.GUEST_COMPANY}]
            rule.save()
            changed["journey.SuggestionRule (guests rule)"] += 1
    for name, fields in journey_seed.GUEST_RULES.items():  # created when missing, never overwritten
        _, made = SuggestionRule.objects.get_or_create(name=name, defaults=fields)
        changed["journey.SuggestionRule (Sometimes: not Tier 1, ties to Tier 3)"] += made
    return +changed  # drop zero counts


def _with_a_friend_2026_10_26():
    """Journey options and guest rules: "with someone" becomes "with a friend" (saved via the model, so history records it)."""
    changed = Counter()
    for question, value, field, old, new in OLD_FRIEND_WORDING:
        for option in Option.objects.filter(question__key=question, value=value, **{field: old}):
            setattr(option, field, new)
            option.save()
            changed["journey.Option (with a friend wording)"] += 1
    for old, new in OLD_FRIEND_RULES.items():
        for rule in SuggestionRule.objects.filter(name=old):
            rule.name = new
            rule.save()
            changed["journey.SuggestionRule (with a friend wording)"] += 1
    return changed


def _journey_and_gold_2026_10_23():
    """'Choose at least one.' on Your time / What draws you (and the rule behind it), Start again, Gold 'About you.'"""
    changed = Counter()
    for question in Question.objects.filter(key__in=OLD_JOURNEY_HELP):
        if question.help_text == OLD_JOURNEY_HELP[question.key]:
            question.help_text = "Choose at least one."
            question.min_choices = max(question.min_choices, 1)
            question.save()
            changed["journey.Question (choose at least one)"] += 1
    for page_key, key, field, old, new in OLD_SECTION_TEXT:
        section = Section.objects.filter(page__key=page_key, key=key, **{field: old}).first()
        if section is not None:
            setattr(section, field, new)
            section.save()
            changed["content.Section (journey / Gold apply / spa / home wording)"] += 1
    for page_key, field, old, new in OLD_PAGE_TEXT:
        page = Page.objects.filter(key=page_key, **{field: old}).first()
        if page is not None:
            setattr(page, field, new)
            page.save()
            changed["content.Page (Register wording)"] += 1
    changed.update(_with_a_friend_2026_10_26())  # before the options step, so renamed rules are found, not re-created
    changed.update(_journey_options_2026_10_23())
    return changed


OLD_STEP_2_PILLS = "Towel, robe and slippers\nYour own locker\nPhones stay in the locker"
# page key -> the rows added in round 3 (None = every row of the page, creating the page too)
ROUND_3_ROWS = {
    "spa": ["opener_1", "opener_2", "opener_3", "opener_4", "opener_image", "moment_shower",
            "moment_slippers", "moment_tote", "arrive_kit"],
    "gold": ["holds_lead", "apply_note"],
    "memberships": ["every_visit"],
    "signin": None,
    "journey": ["last_suggestion", "need_one"],  # 2026-10-23: the "See my last suggestion" link on reopening
}


def _home_opening_label():
    """2026-10-23: the home `opening_label` row ("Launching"), created when missing; never overwritten."""
    page = Page.objects.filter(key="home").first()
    if page is None:
        return {}
    top = Section.objects.filter(page=page).order_by("-order").values_list("order", flat=True).first() or 0
    _, made = Section.objects.get_or_create(page=page, key="opening_label", defaults={"body": "Launching", "order": top + 1})
    return {"content.Section (home opening label)": 1} if made else {}


def _round_3():
    """Round 3 data (2026-10-23): fills missing rows only; the one wording change needs the exact old text."""
    changed = Counter()
    pages = list(content_seed.PAGES)
    # The record that round 3 has run is the `signin` page (new in round 3). Perk notes and the gym picture name can be
    # emptied by hand, and empty looks the same as "never set", so they are only set while that page does not exist yet.
    first_run = not Page.objects.filter(key="signin").exists()
    for page_key, wanted in ROUND_3_ROWS.items():
        title, description, sections = content_seed.PAGES[page_key]
        page = Page.objects.filter(key=page_key).first()
        if page is None and wanted is None:
            page = Page.objects.create(key=page_key, title=title, meta_description=description, order=pages.index(page_key) + 1)
            changed["content.Page (round 3)"] += 1
        if page is None:
            continue
        for order, (key, heading, body, cta_label, cta_url) in enumerate(sections, start=1):
            if wanted is not None and key not in wanted:
                continue
            _, made = Section.objects.get_or_create(page=page, key=key, defaults={
                "heading": heading, "body": body, "cta_label": cta_label, "cta_url": cta_url, "order": order})
            if made:
                changed["content.Section (round 3 rows)"] += 1
    pills = Section.objects.filter(page__key="spa", key="step_2_pills", body=OLD_STEP_2_PILLS).first()
    if pills is not None:
        pills.body = content_seed.STEP_2_PILLS
        pills.save()
        changed["content.Section (spa step 2 pills)"] += 1

    gold = Plan.objects.filter(slug="gold").first()
    if gold is not None and first_run:
        perks, touched = [dict(p) for p in gold.perks or []], False
        for perk in perks:
            note = plans_seed.GOLD_PERK_NOTES.get(perk.get("key"))
            if note and "note" not in perk:
                perk["note"], touched = note, True
        if touched:
            gold.perks = perks
            gold.save()
            changed["plans.Plan (Gold perk notes)"] += 1

    gym = Facility.objects.filter(slug="gym").first()
    if gym is not None and first_run and not gym.detail_image and not gym.detail_image_name:
        gym.detail_image_name = plans_seed.GYM_DETAIL["detail_image_name"]
        gym.detail_alt = gym.detail_alt or plans_seed.GYM_DETAIL["detail_alt"]
        gym.save()
        changed["plans.Facility (gym small picture)"] += 1
    return changed


OLD_MASSAGE_LINE = "A quiet room for a massage, by appointment."
OLD_SHOWERS_LINE = "Rain showers, good towels, everything you need."
# 2026-10-23 (later): exact old fact lists only, slug -> (old, new)
OLD_FACILITY_FACTS = {
    "dry-sauna": (["80–90°C", "Dry heat", "10–15 minutes", "Sit on a towel"], ["80–90°C", "Dry heat", "10–15 minutes"]),
    "cold-plunge": (["8–10°C", "1–3 minutes", "After the heat"], ["12°C", "1–3 minutes", "After the heat"]),
    "showers": (["Rain showers", "Between rounds"], ["Rain showers", "Warm rain, cool stone"]),
}
OLD_SPA_INTRO = "Eight spaces, one quiet visit."
# Stand-in images replaced by the realistic fal set (2026-10-22): swapped only while the old name is still set.
OLD_FACILITY_IMAGES = {"cold-plunge": "cold-tub", "kitchenette": "lounge"}


# The seeded order before 2026-10-23 (kitchenette last). Reordered only while the rows still have exactly these.
OLD_FACILITY_ORDER = {"dry-sauna": 1, "wet-sauna": 2, "cold-plunge": 3, "showers": 4, "relaxing-zone": 5,
                      "massage-room": 6, "gym": 7, "kitchenette": 8}


def _reorder_facilities():
    """Kitchenette goes right after the showers so the four tiles share one row. Never touches a rearranged set."""
    facilities = list(Facility.objects.all())
    if {f.slug: f.order for f in facilities} != OLD_FACILITY_ORDER:
        return 0
    new = {row[0]: order for order, row in enumerate(plans_seed.FACILITIES, start=1)}
    for facility in facilities:
        if facility.order != new[facility.slug]:
            facility.order = new[facility.slug]
            facility.save()
    return 1


PRE_ICE_BUCKET_ORDER = {"dry-sauna": 1, "wet-sauna": 2, "cold-plunge": 3, "showers": 4, "kitchenette": 5, "relaxing-zone": 6,
                        "massage-room": 7, "gym": 8}


def _small_kitchenette(changed):
    """2026-10-26: the kitchenette is the small companion beside the "After the heat." moment, the ice bucket a tile in the
    first group. Changed only while each still has its seeded picture and facts and its old seeded display."""
    seed = plans_seed.FACILITY_SPA_PAGE["kitchenette"]
    kitchenette = Facility.objects.filter(slug="kitchenette").first()
    if (kitchenette and kitchenette.display == Facility.TILE and kitchenette.image_name == seed["image_name"]
            and kitchenette.facts == seed["facts"]):
        kitchenette.display = Facility.COMPANION
        kitchenette.save()
        changed["plans.Facility (kitchenette is a small companion)"] += 1
    ice = Facility.objects.filter(slug="ice-bucket").first()
    ice_seed = plans_seed.FACILITY_SPA_PAGE["ice-bucket"]
    if ice and ice.display == Facility.COMPANION and ice.image_name == ice_seed["image_name"] and ice.facts == ice_seed["facts"]:
        ice.display = Facility.TILE
        ice.save()
        changed["plans.Facility (ice bucket is a tile)"] += 1


def _ice_bucket_2026_10_26():
    """The Ice bucket room: created when missing, after the showers. The rooms after it move down one place only while
    the orders are still exactly the seeded ones from before (a rearranged set is left alone)."""
    changed = Counter()
    _small_kitchenette(changed)
    if Facility.objects.filter(slug="ice-bucket").exists():
        return changed
    facilities = list(Facility.objects.all())
    if {f.slug: f.order for f in facilities} == PRE_ICE_BUCKET_ORDER:
        for facility in facilities:
            if facility.order >= 5:
                facility.order += 1
                facility.save()
    row = next(r for r in plans_seed.FACILITIES if r[0] == "ice-bucket")
    order = next(i for i, r in enumerate(plans_seed.FACILITIES, start=1) if r[0] == "ice-bucket")
    slug, name, line, description, alt = row
    Facility.objects.create(slug=slug, name=name, short_line=line, description=description, image_alt=alt, order=order,
                            **plans_seed.FACILITY_SPA_PAGE[slug])
    changed["plans.Facility (Ice bucket added)"] += 1
    return changed


def _spa_page():
    """The spa page data: facility fields, missing copy rows and three exact-wording fixes. Fills empty only."""
    changed = Counter()
    if _reorder_facilities():
        changed["plans.Facility (order: kitchenette after showers)"] += 1
    for facility in Facility.objects.all():
        seed = plans_seed.FACILITY_SPA_PAGE.get(facility.slug)
        touched = False
        if seed is not None:
            untouched = not facility.facts and not facility.image_name  # never backfilled or edited
            if untouched and facility.display != seed["display"]:
                facility.display, touched = seed["display"], True
            elif (facility.slug == "kitchenette" and facility.display == Facility.COMPANION and seed["display"] == Facility.TILE
                  and facility.image_name == seed["image_name"] and facility.facts == seed["facts"]):
                facility.display, touched = Facility.TILE, True  # 2026-10-23: kitchenette is a normal tile now
            if seed["image_name"] and not facility.image_name:
                facility.image_name, touched = seed["image_name"], True
            elif OLD_FACILITY_IMAGES.get(facility.slug) == facility.image_name:
                facility.image_name, touched = seed["image_name"], True
            if seed["image_focus"] != "50% 50%" and facility.image_focus in ("", "50% 50%"):
                facility.image_focus, touched = seed["image_focus"], True
            if untouched:  # empty facts can mean "show none" after an admin cleared them
                facility.facts, touched = list(seed["facts"]), True
        old_facts, new_facts = OLD_FACILITY_FACTS.get(facility.slug, (None, None))
        if old_facts is not None and list(facility.facts or []) == old_facts:
            facility.facts, touched = list(new_facts), True
        if facility.short_line == OLD_MASSAGE_LINE:
            facility.short_line, touched = "A quiet room for massage, part of your visit.", True
        elif facility.slug == "showers" and facility.short_line == OLD_SHOWERS_LINE:
            facility.short_line, touched = "Warm rain on cool stone, between rounds of heat.", True
        if touched:
            facility.save()
            changed["plans.Facility (the spa page fields)"] += 1

    page = Page.objects.filter(key="spa").first()
    if page is not None:
        _, _, sections = content_seed.PAGES["spa"]
        for order, (key, heading, body, cta_label, cta_url) in enumerate(sections, start=1):
            _, made = Section.objects.get_or_create(page=page, key=key, defaults={
                "heading": heading, "body": body, "cta_label": cta_label, "cta_url": cta_url, "order": order})
            if made:
                changed["content.Section (spa page rows)"] += 1
        fixed = 0
        for section in Section.objects.filter(page=page):  # saved one by one so the change is in the history
            if section.key == "intro" and section.body == OLD_SPA_INTRO:
                section.body = "{rooms} spaces, one quiet visit."
            elif section.key == "intro" and not section.cta_label and not section.cta_url:  # 2026-10-29: the hero button (fills an empty one only)
                section.cta_label, section.cta_url = "Tailor your membership", "/journey/"
            elif section.key == "next" and section.cta_label == "Explore your membership":
                section.cta_label = "Tailor your membership"
            else:
                continue
            section.save()
            fixed += 1
        if fixed:
            changed["content.Section (spa page wording)"] += fixed
    return changed


class Command(BaseCommand):
    help = "Fill gaps in existing rows after the data-not-code fixes. Use --dry-run to preview."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Show what would change; save nothing.")

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        with transaction.atomic():
            changed = backfill()
            if dry_run:
                transaction.set_rollback(True)
        prefix = "Would change" if dry_run else "Changed"
        if not any(not name.startswith(LEFT_ALONE) for name in changed):
            self.stdout.write("Nothing to change.")
        for name, count in sorted(changed.items()):
            if name.startswith(LEFT_ALONE):
                self.stdout.write(name)
            else:
                self.stdout.write(f"{prefix} {count} x {name}")
        if dry_run:
            self.stdout.write("Dry run: nothing was saved.")


# Screen 4 order before 2026-11-21 (the seed's numbers), and after: "In a few words" moves right under Industry.
_SCREEN_4_OLD = {"industry": 1, "property_link": 2, "property_size": 3, "property_law": 4, "heard_via": 5, "industry_other": 6, "heard_via_other": 7}
_SCREEN_4_NEW = {"industry": 1, "industry_other": 2, "property_link": 3, "property_size": 4, "property_law": 5, "heard_via": 6, "heard_via_other": 7}


def _industry_other_under_industry_2026_11_21():
    """Moishe 2026-11-21: "In a few words" shows right under Industry, above the property questions. Only when screen 4 still has
    exactly the old order (an order changed in Control is left alone). Its new "needed only when Other is the only industry"
    rule is in code (journey.services.required_now), so nothing else changes here."""
    changed = Counter()
    rows = {q.key: q for q in Question.objects.filter(key__in=_SCREEN_4_OLD, screen=4)}
    if {key: q.order for key, q in rows.items()} != _SCREEN_4_OLD:
        return changed
    for key, order in _SCREEN_4_NEW.items():
        if rows[key].order != order:
            rows[key].order = order
            rows[key].save()  # one by one, so history records it
            changed["journey.Question (In a few words moved under Industry)"] += 1
    changed.update(_other_box_context_2026_11_21())  # once, with the move: a line cleared later in Control stays cleared
    return changed


def _other_box_context_2026_11_21():
    """Moishe 2026-11-21: a small line above "In a few words" and "Where?" says which Other it is for. Only fills a blank help text."""
    changed = Counter()
    for key, text in (("industry_other", journey_seed.INDUSTRY_OTHER_HELP), ("heard_via_other", journey_seed.HEARD_VIA_OTHER_HELP)):
        question = Question.objects.filter(key=key, help_text="").first()
        if question is not None:
            question.help_text = text
            question.save()
            changed["journey.Question (line above the Other box)"] += 1
    return changed



OLD_SIGNIN_CAPTION = "Your own locker, every visit."


def _signin_caption_2026_11_27():
    """Moishe 2026-11-27: no "Your own locker, every visit." under the sign-in picture. Blanks that exact wording only (a caption typed in Control stays)."""
    changed = Counter()
    section = Section.objects.filter(page__key="signin", key="caption", body=OLD_SIGNIN_CAPTION).first()
    if section is not None:
        section.body = ""
        section.save()  # save, not update: keeps a history row like the other wording steps
        changed["content.Section (sign-in caption removed)"] += 1
    return changed


# (page key, field, old seeded text, new text) for the Page row. Exact old text only: a row edited in Control is left alone.
SEO_PAGE_TEXT = [
    ("home", "title", "Home", content_seed.HOME_TITLE),
    ("home", "meta_description", "Spa 99. A private spa for men in North London. Beyond Luxury. Opening {opening}.",
     content_seed.PAGES["home"][1]),
    ("spa", "title", "The spa", content_seed.PAGES["spa"][0]),
    ("spa", "meta_description", "Sauna, cold plunge, relaxing zone, massage room and gym at BML House, 99c Vale Road.",
     content_seed.PAGES["spa"][1]),
    ("tour", "meta_description",
     "Look around the lounge, the saunas, the relaxing zone and the gym at Spa 99, BML House, 99c Vale Road, London N4.",
     content_seed.PAGES["tour"][1]),
    ("memberships", "title", "Memberships", content_seed.PAGES["memberships"][0]),
    ("memberships", "meta_description", "Spa 99 memberships and single visits, with prices ex VAT and inc VAT.",
     content_seed.PAGES["memberships"][1]),
    ("book", "meta_description", "Booking at Spa 99 opens soon.", content_seed.PAGES["book"][1]),
    ("visit", "title", "Visit us", content_seed.PAGES["visit"][0]),
    ("visit", "meta_description", "Spa 99, BML House, 99c Vale Road, London N4 1PR.", content_seed.PAGES["visit"][1]),
]


def _seo_2026_11_30():
    """Moishe 2026-11-30 (docs/features/seo.md S1 and S3): new titles and descriptions, and the business details for Google."""
    changed = Counter()
    for page_key, field, old, new in SEO_PAGE_TEXT:
        page = Page.objects.filter(key=page_key, **{field: old}).first()
        if page is not None:
            setattr(page, field, new)
            page.save()  # save, not update: keeps a history row
            changed["content.Page (SEO title or description)"] += 1
    site = SiteSettings.load()
    empty = [name for name in plans_seed.BUSINESS_DETAILS if getattr(site, name) in ("", None)]
    for name in empty:
        setattr(site, name, plans_seed.BUSINESS_DETAILS[name])
    if empty:
        site.save(update_fields=[*empty, "updated_at"])
        changed["plans.SiteSettings (business details for Google)"] += 1
    return changed
