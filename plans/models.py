"""Plans, site settings, opening hours and facilities. Everything here is data edited in Spa 99 Control.
Nothing in this file is a rule: values come from rows (see docs/SPA99_RULES.md "Rules will change")."""
import datetime
import re
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator, URLValidator
from django.db import models
from django.utils import timezone
from simple_history.models import HistoricalRecords

from common import emaildefaults
from common.models import BaseModel
from common.validators import split_emails, validate_email_list, validate_pdf, validate_sender_domain


def gold_guide_path(instance, filename):
    return f"gold/guide/{filename}"


def plan_image_path(instance, filename):
    return f"plans/{instance.slug}/{filename}"


def default_voicemail_to():
    """New installs: the site address (the address inside DEFAULT_FROM_EMAIL), so no domain is hard-coded and it follows the .env."""
    from email.utils import parseaddr

    from django.conf import settings

    return parseaddr(settings.DEFAULT_FROM_EMAIL)[1].strip()


class Plan(BaseModel):
    """One purchasable or applied-for plan: Tier 1/2/3, Gold Card or the single visit. Plans are rows, not code."""

    MONTHLY = "monthly"
    FREE_BY_APPLICATION = "free_by_application"
    ONE_OFF = "one_off"
    KIND_CHOICES = [
        (MONTHLY, "Monthly membership"),
        (FREE_BY_APPLICATION, "Free, by application"),
        (ONE_OFF, "One-off purchase"),
    ]
    DAYTIME_ONLY = "daytime"
    ANY_TIME = "any"
    HOURS_CHOICES = [(DAYTIME_ONLY, "Off-peak only"), (ANY_TIME, "Any time")]

    slug = models.SlugField(unique=True, help_text="Stable key used by the journey and rules, e.g. tier-2. Do not rename.")
    name = models.CharField(max_length=60)
    kind = models.CharField(max_length=20, choices=KIND_CHOICES, default=MONTHLY)
    price_ex_vat = models.DecimalField(
        "price ex VAT", max_digits=8, decimal_places=2, validators=[MinValueValidator(Decimal("0"))],
        help_text="Per month for memberships, per visit for the single visit. VAT is added from Site settings.",
    )
    visits_per_month = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MaxValueValidator(100)], help_text="Empty means unlimited.")
    hours = models.CharField(max_length=10, choices=HOURS_CHOICES, default=ANY_TIME)
    booking_window_days = models.PositiveSmallIntegerField(default=1, validators=[MaxValueValidator(365)], help_text="Spa days ahead: 3 means today + 3.")
    upcoming_limit = models.PositiveSmallIntegerField(default=1, validators=[MaxValueValidator(50)], help_text="Upcoming bookings at once.")
    cancel_hours = models.PositiveSmallIntegerField(default=10, validators=[MaxValueValidator(720)], help_text="Cancel up to this many hours before the slot.")
    guests_per_month = models.PositiveSmallIntegerField(default=0, validators=[MaxValueValidator(50)])
    no_show_result = models.CharField(max_length=160, blank=True, help_text="Plain words, shown to staff.")
    perks = models.JSONField(
        default=list, blank=True,
        help_text='List of {"key": "merch", "label": "Merch", "value": "Buy", "phrase": "Each merch release"}. '
                  'Flexible: add any perk. "phrase" is the short line on the Gold Card page (empty = the label). '
                  '"pill" is the short chip on the memberships page (empty = no chip).',
    )
    annual_fee = models.DecimalField(
        "annual fee ex VAT", max_digits=8, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(Decimal("0"))],
        help_text="Gold Card only, per year. Empty = not decided: the compare table says 'By application'. Set it and it shows 'a year'.")
    short_description = models.CharField(max_length=200, blank=True)
    tagline = models.CharField(
        max_length=80, blank=True, help_text="One calm line under the name. Empty = Off-peak / Any time / Unlimited.")
    image = models.FileField(
        upload_to=plan_image_path, blank=True, help_text="Picture on the memberships page. Wins over the render.")  # default storage: S3 on live
    render = models.CharField(
        max_length=40, blank=True,
        help_text="Name of a built render (content image manifest), used when no picture is uploaded.")
    image_alt = models.CharField(max_length=200, blank=True, help_text="Describes the picture. Empty = decorative.")
    highlight = models.BooleanField(default=False, help_text="Shown as the recommended plan (Tier 2).")
    order = models.PositiveSmallIntegerField(default=0, validators=[MaxValueValidator(1000)])
    visible = models.BooleanField("visible on site", default=True)

    history = HistoricalRecords()

    class Meta:
        ordering = ["order", "price_ex_vat"]

    def __str__(self):
        return self.name

    @property
    def is_daytime_only(self):
        return self.hours == self.DAYTIME_ONLY

    @property
    def interest_allowed(self):
        """Can a person register interest in this plan? Visible monthly memberships only (not Gold, which is by
        application, and not the single visit). Templates use this to hide the 'Register' action."""
        return self.visible and self.kind == self.MONTHLY

    @property
    def is_unlimited(self):
        return self.visits_per_month is None

    def perk(self, key):
        """The value of one perk, or None."""
        for item in self.perks or []:
            if item.get("key") == key:
                return item.get("value")
        return None


FINAL_POTENTIAL_CHOICES = [("low", "Low"), ("medium", "Medium"), ("high", "High")]


def validate_final_potentials(value):
    """A comma separated list of low / medium / high (each at most once); empty = none."""
    parts = [p for p in (value or "").split(",") if p]
    if any(p not in dict(FINAL_POTENTIAL_CHOICES) for p in parts) or len(set(parts)) != len(parts):
        raise ValidationError("Use only low, medium and high, each once.")


DEFAULT_WHATSAPP_MESSAGE = "Hi, I'd love to find out more about Spa 99."
DEFAULT_WHATSAPP_RATE_MESSAGE = "Hi, I'd like to discuss better prices for Spa 99."


def normalise_whatsapp_number(value):
    """'+44 7441 919990' or '07441 919990' becomes '447441919990' (digits, international, no '+'). A UK leading 0 becomes 44; a leading
    00 is dropped. Anything with letters or other symbols is returned as typed, so validation refuses it."""
    text = (value or "").strip()
    if re.search(r"[^\d\s()+.\-]", text):
        return text
    text = re.sub(r"^(\+|00)?\s*(\d{1,3})\s*\(0\)", r"\1\2", text)  # "+44 (0)7441 ..." : the (0) after the country code is not dialled
    digits = re.sub(r"\D", "", text)
    if digits.startswith("00"):
        digits = digits[2:]
    elif digits.startswith("0"):
        digits = "44" + digits[1:]
    return digits


validate_whatsapp_number = RegexValidator(r"^\d{8,15}$", "Enter 8 to 15 digits, with the country code (for example 447441919990).")


class SiteSettings(BaseModel):
    """One row for the whole site (singleton). Use SiteSettings.load()."""

    INTEREST = "register_interest"
    JOIN = "join"
    WORDING_CHOICES = [(INTEREST, "Register"), (JOIN, "Join")]

    singleton_key = models.CharField(max_length=10, default="site", unique=True, editable=False)
    vat_rate = models.DecimalField(
        "VAT rate (%)", max_digits=5, decimal_places=2, default=Decimal("20.00"),
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("100"))])
    capacity = models.PositiveSmallIntegerField(default=25, validators=[MinValueValidator(1), MaxValueValidator(500)], help_text="Places in the spa at once (BK-03).")
    slot_length_minutes = models.PositiveSmallIntegerField(default=120, validators=[MinValueValidator(1), MaxValueValidator(1440)])
    slot_step_minutes = models.PositiveSmallIntegerField(default=30, validators=[MinValueValidator(1), MaxValueValidator(1440)])
    booking_notice_minutes = models.PositiveSmallIntegerField(default=10, validators=[MaxValueValidator(1440)])
    opening_date = models.DateField(null=True, blank=True, help_text="Leave empty until fixed.")
    revenue_start_date = models.DateField(
        default=datetime.date(2027, 1, 1),
        help_text="The date Revenue assumes members start paying until the real opening date is set; never shown publicly.")
    revenue_paying_percent = models.DecimalField(
        "Paying (%)", max_digits=5, decimal_places=2, default=Decimal("100"), validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("100"))],
        help_text="Of the people Revenue counts, the share you expect to become paying members. Only used for the 'With your assumptions' figure.")
    revenue_dropoff_percent = models.DecimalField(
        "Leaving each month (%)", max_digits=5, decimal_places=2, default=Decimal("0"), validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("100"))],
        help_text="Of those paying, the share you expect to leave each month. Only used for the 'With your assumptions' figure.")
    DATE_DMY, DATE_MDY, DATE_YMD = "dd/mm/yyyy", "mm/dd/yyyy", "yyyy-mm-dd"
    DATE_FORMATS = {DATE_DMY: ("d/m/Y", "%d/%m/%Y"), DATE_MDY: ("m/d/Y", "%m/%d/%Y"), DATE_YMD: ("Y-m-d", "%Y-%m-%d")}  # value -> (flatpickr, strftime)
    date_format = models.CharField(
        max_length=10, choices=[(value, value) for value in DATE_FORMATS], default=DATE_DMY,
        help_text="How calendars in the Office and System show dates.")
    opening_text = models.CharField(
        max_length=60, default="January 2027", blank=True,
        help_text='Shown as the opening time while the opening date is empty, e.g. "January 2027". Used by the {opening} placeholder in site copy.',
    )
    address_street = models.CharField(max_length=120, default="BML House, 99c Vale Road")
    address_town = models.CharField(max_length=80, default="London")
    address_postcode = models.CharField(max_length=12, default="N4 1PR")
    # Business details for Google (docs/features/seo.md S3): read only by the DaySpa JSON-LD. Empty = left out, never an error.
    phone_number = models.CharField(
        max_length=30, blank=True, default="",
        help_text="With the country code, e.g. +44 20 4538 4999. Given to Google as the spa's telephone number (not shown on the site).")
    instagram_url = models.URLField("Instagram link", max_length=300, blank=True, default="", validators=[URLValidator(schemes=["https"])],
                                    help_text="The spa's Instagram page. Given to Google only (no link on the site).")
    google_maps_url = models.URLField("Google listing link", max_length=500, blank=True, default="", validators=[URLValidator(schemes=["https"])],
                                      help_text="The Google Business Profile or Google Maps link for the spa. Given to Google only.")
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True, validators=[MinValueValidator(Decimal("-90")), MaxValueValidator(Decimal("90"))],
                                   help_text="The spa's position for Google, e.g. 51.57614.")
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True, validators=[MinValueValidator(Decimal("-180")), MaxValueValidator(Decimal("180"))],
                                    help_text="e.g. -0.08982.")

    show_leil_shishi = models.BooleanField(
        "show Leil Shishi", default=False,
        help_text="Off for now (Moishe, 2026-10-26): Leil Shishi is hidden on the cards, the compare table, Register and the Gold Card page. Nothing is deleted; turn on to show it again.")

    register_interest_open = models.BooleanField(default=True, help_text="Stage A: accounts and Gold applications.")
    memberships_public = models.BooleanField(
        default=False,
        help_text="Off until opening: the Memberships page and its links are hidden and the journey is the way in (the journey asks for an email "
                  "first). Team members can still open the page to check it.")
    journey_email_gate = models.BooleanField(
        default=True,
        help_text="On: the journey asks for an email before showing the suggested membership. Off: straight to the suggestion and price, "
                  "and anyone who has reached the result can open the Memberships page.")
    subscribe_open = models.BooleanField(default=False, help_text="Stage B: checkout (Phase 2).")
    booking_open = models.BooleanField(default=False, help_text="Stage C: bookings (Phase 3).")
    notify_booking_open = models.BooleanField(
        default=False, help_text='Turn on only once we really send the "booking is open" email. Changes the line on Book a visit.')
    join_wording = models.CharField(
        "wording", max_length=20, choices=WORDING_CHOICES, default=INTEREST,
        help_text='"Register" now; "Join" when payments open.',
    )

    # Recipients: edited by developers in System > Emails (never in env, never hard-coded). Blank = nothing is sent / the
    # From address is used.
    gold_approver_emails = models.CharField(
        max_length=500, blank=True, validators=[validate_email_list],
        help_text="DEPRECATED, no longer used for sending: approvers are the team members picked in System > Approval. Kept until the old addresses are imported (manage.py import_approvers_from_emails).")
    gold_approver_cc = models.CharField(
        max_length=500, blank=True, validators=[validate_email_list], help_text="Comma separated. Copied on each Gold application email.")
    voicemail_email_to = models.CharField(
        "Voicemail email to", max_length=500, blank=True, default=default_voicemail_to, db_default="", validators=[validate_email_list],
        help_text="Comma separated. Who is emailed when someone leaves a voicemail (a link to it in the Office, no recording attached). Empty = nobody is emailed.")
    contact_email = models.CharField(
        max_length=254, blank=True, validators=[validate_email_list],
        help_text="Shown on the site and used as Reply-To. Empty = the address inside DEFAULT_FROM_EMAIL.")

    privacy_version = models.CharField(
        max_length=20, default="2026-11-05",
        help_text="Recorded on each person who accepts the privacy notice. Change it (and the notice's Last updated row) "
                  "whenever the notice changes in a way people should accept again."
    )

    # System security (edited in System > Settings > Security; the settings constants are only the fallback defaults).
    lock_idle_minutes = models.PositiveSmallIntegerField(
        "Lock after idle minutes", default=15, validators=[MinValueValidator(1), MaxValueValidator(240)],
        help_text="System asks for the password again after this many minutes without activity (1 to 240).")
    max_sign_in_hours = models.PositiveSmallIntegerField(
        "Longest sign-in (hours)", default=12, validators=[MinValueValidator(1), MaxValueValidator(72)],
        help_text="A System sign-in ends after this many hours, however active the person is (1 to 72).")

    code_theme_default = models.CharField(
        "Code view theme", max_length=5, choices=[("dark", "Dark"), ("light", "Light")], default="dark",
        help_text="The look of the System code view for people who have not picked their own (the toggle in the code view remembers their choice).")

    discount_contact_url = models.URLField(
        "Discount contact link (WhatsApp)", max_length=300, blank=True, validators=[URLValidator(schemes=["https"])],
        help_text="Deprecated: no longer used. The WhatsApp number and message below build the link.")
    whatsapp_number = models.CharField(
        "WhatsApp number", max_length=15, blank=True, default="", db_default="", validators=[validate_whatsapp_number],
        help_text="The spa's WhatsApp number with the country code, e.g. +44 7441 919990. Empty = the WhatsApp buttons are hidden.")
    whatsapp_message = models.CharField(
        "WhatsApp message", max_length=300, blank=True, default=DEFAULT_WHATSAPP_MESSAGE, db_default=DEFAULT_WHATSAPP_MESSAGE,
        help_text="The message that is ready to send when someone taps a WhatsApp button.")
    whatsapp_rate_message = models.CharField(
        "WhatsApp message (better prices)", max_length=300, blank=True, default=DEFAULT_WHATSAPP_RATE_MESSAGE, db_default=DEFAULT_WHATSAPP_RATE_MESSAGE,
        help_text="Used on sign-up and membership 'better rate' buttons and when the assistant offers WhatsApp.")

    final_approval_on = models.BooleanField(
        "final approval", default=False,
        help_text="Off: approvals go straight through. On: approvals for the ticked potentials wait for a final approver.")
    final_approval_potentials = models.CharField(
        "potentials that wait for final approval", max_length=20, blank=True, default="low", validators=[validate_final_potentials],
        help_text="Comma separated: low, medium, high. Only used while final approval is on.")

    gold_guide = models.FileField(
        "Gold Card guide (PDF)", upload_to=gold_guide_path, blank=True, max_length=200, db_default="", validators=[validate_pdf],
        help_text="Emailed to a Gold applicant by Send guide in the Office. PDF, up to 5 MB. Replace it any time.")  # default storage: S3 on live
    outreach_list_name = models.CharField(
        "Approach list name", max_length=60, blank=True, default="", db_default="",
        help_text='The name of the Office list of people to approach. Empty = "Approach list".')

    # Round 2 of the office outreach (docs/features/office-outreach.md R7): the next-morning email to new leads, from a person.
    auto_email_from_name = models.CharField(
        "Automatic emails sender name", max_length=80, blank=True, default="", db_default="",
        help_text="The name on automatic emails that come from a person, e.g. Barry Lobenstein. Empty = Spa 99.")
    auto_email_from_address = models.EmailField(
        "Automatic emails sender address", max_length=254, blank=True, default="", db_default="", validators=[validate_sender_domain],
        help_text="e.g. name@ followed by the sending domain. Must be on the same domain as the site's sending address. Replies go to this address.")
    lead_next_morning_on = models.BooleanField(
        "Send the next-morning email to new leads", default=False, db_default=False,
        help_text="Off by default. On: each new lead gets one email at 10:00 the next morning (London time), from the sender above. Only leads who give their email after this is turned on are emailed.")
    lead_next_morning_at = models.TimeField(
        "Next-morning email: send at", default=datetime.time(10, 0), db_default=datetime.time(10, 0),
        help_text="The time of day (London time) the email goes out, e.g. 10:00.")
    lead_next_morning_min_hours = models.PositiveSmallIntegerField(
        "Next-morning email: at least this many hours after sign-up", default=8, db_default=8, validators=[MaxValueValidator(48)],
        help_text="0 to 48. A lead who gives his email less than this long before the send time is emailed the next day instead.")
    # System > Emails > Footer (docs/features/office-outreach.md, Email flexibility E1): the three lines under every email. Blank = left out.
    footer_brand_line = models.CharField(
        "Footer: brand line", max_length=emaildefaults.FOOTER_LINE_MAX, blank=True, default=emaildefaults.FOOTER_BRAND, db_default=emaildefaults.FOOTER_BRAND,
        help_text="The first line under every email. Empty = left out.")
    footer_address_line = models.CharField(
        "Footer: address line", max_length=emaildefaults.FOOTER_LINE_MAX, blank=True, default=emaildefaults.FOOTER_ADDRESS, db_default=emaildefaults.FOOTER_ADDRESS,
        help_text="May use {site_name}, {address} and {contact_email}. Empty = left out.")
    footer_contact_line = models.CharField(
        "Footer: contact line", max_length=emaildefaults.FOOTER_LINE_MAX, blank=True, default=emaildefaults.FOOTER_CONTACT, db_default=emaildefaults.FOOTER_CONTACT,
        help_text="May use {site_name}, {address} and {contact_email}. Empty = left out.")
    lead_next_morning_since = models.DateTimeField(null=True, blank=True, editable=False, help_text="When the switch was last turned on (set automatically).")

    # System > Launch (docs/features/office-outreach.md, Launch button): set once by the Launch button, never edited by hand.
    launched_at = models.DateTimeField(null=True, blank=True, editable=False, help_text="When Launch Spa 99 was pressed (set by System > Launch).")
    launched_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, editable=False, on_delete=models.SET_NULL, related_name="+",
        help_text="Who pressed Launch (set by System > Launch).")

    history = HistoricalRecords()

    class Meta:
        verbose_name = "site settings"
        verbose_name_plural = "site settings"

    def __str__(self):
        return "Site settings"

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._was_next_morning_on = instance.lead_next_morning_on if "lead_next_morning_on" in field_names else None
        return instance

    def save(self, *args, **kwargs):
        """Turning the next-morning switch on stamps `lead_next_morning_since`: only leads who give their email after that are emailed
        (the leads already on the list are never mass-emailed)."""
        if self.lead_next_morning_on and getattr(self, "_was_next_morning_on", False) is not True:
            self.lead_next_morning_since = timezone.now()
            if kwargs.get("update_fields") is not None:
                kwargs["update_fields"] = {*kwargs["update_fields"], "lead_next_morning_since"}
        super().save(*args, **kwargs)
        self._was_next_morning_on = self.lead_next_morning_on

    def clean(self):
        """Cross-field rules (forms, undo and the code view all go through full_clean): a slot is at least as long as the step."""
        if self.slot_length_minutes and self.slot_step_minutes and self.slot_length_minutes < self.slot_step_minutes:
            raise ValidationError({"slot_length_minutes": "A slot cannot be shorter than the step between slots."})

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(singleton_key="site")
        return obj

    @property
    def auto_sender(self):
        """'Jane Smith <jane@example.com>' for automatic emails from a person, or '' while no address is set."""
        from email.utils import formataddr

        address = (self.auto_email_from_address or "").strip()
        name = " ".join((self.auto_email_from_name or "").split())  # never a line break in a header
        return formataddr((name or "Spa 99", address)) if address else ""

    @property
    def outreach_title(self):
        return (self.outreach_list_name or "").strip() or "Approach list"

    @property
    def contact_address(self):
        """What the site shows and Reply-To uses: the stored contact email, else the address inside DEFAULT_FROM_EMAIL."""
        from email.utils import parseaddr

        from django.conf import settings

        return (split_emails(self.contact_email) or [parseaddr(settings.DEFAULT_FROM_EMAIL)[1]])[0]

    @property
    def final_potential_list(self):
        """The potentials that wait for final approval (only meaningful while final_approval_on), in low/medium/high order."""
        chosen = set((self.final_approval_potentials or "").split(","))
        return [value for value, _ in FINAL_POTENTIAL_CHOICES if value in chosen]

    @property
    def approver_cc_list(self):
        return split_emails(self.gold_approver_cc)

    @property
    def voicemail_to_list(self):
        return split_emails(self.voicemail_email_to)

    @property
    def wording(self):
        return self.get_join_wording_display()

    @property
    def address_one_line(self):
        """'BML House, 99c Vale Road, London N4 1PR'."""
        town_line = " ".join(part for part in (self.address_town, self.address_postcode) if part)
        return ", ".join(part for part in (self.address_street, town_line) if part)

    @property
    def flatpickr_date_format(self):
        """The calendar library's format string for `date_format` (d/m/Y, m/d/Y or Y-m-d)."""
        return self.DATE_FORMATS.get(self.date_format, self.DATE_FORMATS[self.DATE_DMY])[0]

    @property
    def strftime_date_format(self):
        """The same format for Python's strftime."""
        return self.DATE_FORMATS.get(self.date_format, self.DATE_FORMATS[self.DATE_DMY])[1]

    @property
    def opening_label(self):
        """'January 2027': the opening date as month and year if it is set, otherwise the opening text."""
        if self.opening_date:
            return f"{self.opening_date:%B %Y}"
        return self.opening_text


class OpeningRule(BaseModel):
    """Data for the opening hours (SPA99_RULES section 03). Used by the site now, by bookings later.
    Times are Europe/London wall-clock times. Shabbos/Yom Tov times come from candle-lighting data in
    Phase 3 (Hebcal sync); here only the offsets are stored."""

    PERIOD = "period"
    DAILY_CLOSURE = "daily_closure"
    CLOSE_BEFORE_CANDLES = "close_before_candles"
    OPEN_AFTER_NIGHTFALL = "open_after_end"
    KIND_CHOICES = [
        (PERIOD, "Open period (off-peak, peak)"),
        (DAILY_CLOSURE, "Cleaning hours (every day)"),
        (CLOSE_BEFORE_CANDLES, "Close before candle lighting (Friday, Yom Tov)"),
        (OPEN_AFTER_NIGHTFALL, "Open after Shabbos / Yom Tov ends"),
    ]

    key = models.SlugField(unique=True)
    label = models.CharField(max_length=80)
    kind = models.CharField(max_length=24, choices=KIND_CHOICES)
    start_time = models.TimeField(null=True, blank=True, help_text="Periods and daily closure. May run past midnight.")
    end_time = models.TimeField(null=True, blank=True)
    offset_minutes = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MaxValueValidator(720)], help_text="Shabbos / Yom Tov rules only.")
    public_title = models.CharField(
        max_length=80, blank=True, help_text="Heading for the public hours list (closure rules). Empty = the label."
    )
    public_note = models.CharField(
        max_length=200, blank=True,
        help_text='Plain words shown on the site for a Shabbos / Yom Tov rule, e.g. "Closed from Friday afternoon until Saturday night". Empty = not listed.',
    )
    active = models.BooleanField(default=True)
    order = models.PositiveSmallIntegerField(default=0, validators=[MaxValueValidator(1000)])

    history = HistoricalRecords()

    class Meta:
        ordering = ["order", "key"]

    def __str__(self):
        return self.label

    def clean(self):
        """What each kind of rule needs (forms, undo and the code view all go through full_clean)."""
        errors = {}
        if self.kind in (self.PERIOD, self.DAILY_CLOSURE):
            for name in ("start_time", "end_time"):
                if getattr(self, name) is None:
                    errors[name] = "Enter a time."
            if self.start_time is not None and self.start_time == self.end_time:
                errors["end_time"] = "Start and end cannot be the same time."
        elif self.kind in (self.CLOSE_BEFORE_CANDLES, self.OPEN_AFTER_NIGHTFALL) and self.offset_minutes is None:
            errors["offset_minutes"] = "Enter the number of minutes."
        if errors:
            raise ValidationError(errors)


class Closure(BaseModel):
    """A one-off closure (maintenance, private hire, a Yom Tov that needs listing by hand)."""

    name = models.CharField(max_length=120)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    public_note = models.CharField(max_length=200, blank=True)
    active = models.BooleanField(default=True)

    history = HistoricalRecords()

    class Meta:
        ordering = ["starts_at"]

    def __str__(self):
        return self.name

    def clean(self):
        if self.starts_at and self.ends_at and self.ends_at <= self.starts_at:
            raise ValidationError({"ends_at": "The end must be after the start."})


def facility_image_path(instance, filename):
    return f"facilities/{instance.slug}/{filename}"


class Facility(BaseModel):
    name = models.CharField(max_length=80)
    slug = models.SlugField(unique=True)
    short_line = models.CharField(max_length=160, blank=True)
    description = models.TextField(blank=True)
    image = models.FileField(upload_to=facility_image_path, blank=True)  # default storage: S3 on live
    image_alt = models.CharField(max_length=200, blank=True, help_text="Describes the picture for people who cannot see it. Empty = the name.")
    FEATURE = "feature"
    TILE = "tile"
    COMPANION = "companion"
    COMPACT = "compact"
    DISPLAY_CHOICES = [
        (FEATURE, "Feature (large picture, own section)"),
        (TILE, "Tile (small portrait, in a row)"),
        (COMPANION, "Companion (small, beside the feature before it)"),
        (COMPACT, "Compact (one smaller picture, own short section)"),
    ]
    FACTS_MAX = 4
    FACT_MAX_LENGTH = 32

    display = models.CharField(
        max_length=10, choices=DISPLAY_CHOICES, default=TILE,
        help_text="How the room is shown on The spa page. The page adjusts if a room is hidden or moved.")
    image_name = models.CharField(
        max_length=40, blank=True,
        help_text="Name of a built render (content image manifest). Used when no picture is uploaded; empty = the brand tile.")
    image_focus = models.CharField(
        max_length=20, blank=True, default="50% 50%", help_text='Which part of the picture stays in view when cropped, e.g. "40% 60%".')
    detail_image = models.FileField(
        upload_to=facility_image_path, blank=True, help_text="Optional small second picture for a feature room. Wins over the render name.")
    detail_image_name = models.CharField(max_length=40, blank=True, help_text="Built render for the small picture, when none is uploaded.")
    detail_alt = models.CharField(max_length=200, blank=True, help_text="Describes the small picture. Empty = decorative.")
    facts = models.JSONField(
        default=list, blank=True,
        help_text='Short facts shown as small pills, e.g. ["Loungers", "Low light"]. Up to 4 of 32 characters. Leave empty to show none.')
    order = models.PositiveSmallIntegerField(default=0)
    visible = models.BooleanField(default=True)

    history = HistoricalRecords()

    class Meta:
        ordering = ["order", "name"]
        verbose_name_plural = "facilities"

    def _saved_with(self, field, value):
        """True when this row is already saved with this value (the gym's picture is named before it is built)."""
        return bool(self.pk) and Facility.objects.filter(pk=self.pk, **{field: value}).exists()

    def clean(self):
        from content import images  # local: keeps this module free of the content app at import time

        errors = {}
        facts = self.facts if self.facts is not None else []
        if not isinstance(facts, list) or not all(isinstance(f, str) for f in facts):
            errors["facts"] = "Facts must be a list of short texts."
        elif len(facts) > self.FACTS_MAX:
            errors["facts"] = f"At most {self.FACTS_MAX} facts."
        elif any(not f.strip() or len(f) > self.FACT_MAX_LENGTH for f in facts):
            errors["facts"] = f"Each fact must be 1 to {self.FACT_MAX_LENGTH} characters."
        for field in ("image_name", "detail_image_name"):
            name = getattr(self, field)
            if name and not images.has_image(name) and not self._saved_with(field, name):  # an unchanged name never blocks a save
                errors[field] = "No built render with this name."
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return self.name


class Sale(BaseModel):
    """A limited-time sale (System > Sales): a percentage off some plans, for the people who register while it is live.
    Only one sale is live at a time. The window is starts_at to `window_end` (ended_early_at when End now was used, else ends_at).
    A person's kept price is a snapshot on their InterestRegistration (users app), so editing or deleting a sale never changes it.
    Lives in the plans app because it is pricing data for Plan rows."""

    MAX_PERCENT = 90
    MAX_MONTHS = 36

    name = models.CharField(max_length=80, help_text='Shown on the site bar, e.g. "Christmas sale".')
    percent_off = models.PositiveSmallIntegerField(
        "% off", validators=[MinValueValidator(1), MaxValueValidator(MAX_PERCENT)], help_text="1 to 90. Changing it applies to new sign-ups only; people who registered keep theirs.")
    plans = models.ManyToManyField(Plan, related_name="sales")
    starts_at = models.DateTimeField(db_index=True, help_text="London time.")
    ends_at = models.DateTimeField(db_index=True, help_text="London time.")
    months_at_price = models.PositiveSmallIntegerField(
        "months at the sale price", validators=[MinValueValidator(1), MaxValueValidator(MAX_MONTHS)],
        help_text="How long a person who registers during the sale keeps the sale price once billing starts. Changing it applies to new sign-ups only.")
    ended_early_at = models.DateTimeField(null=True, blank=True, help_text="Set by End now.")
    created_by = models.ForeignKey("users.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    history = HistoricalRecords()

    class Meta:
        ordering = ["-starts_at"]
        indexes = [models.Index(fields=["starts_at", "ends_at"])]

    def __str__(self):
        return self.name

    # ---- the window ----

    @property
    def window_end(self):
        return self.ended_early_at or self.ends_at

    def status(self, now=None):
        """"upcoming", "live" or "ended" (ended early, or its end time has passed)."""
        now = now or timezone.now()
        if self.ended_early_at is not None and (self.ended_early_at <= now or self.ended_early_at <= self.starts_at):
            return "ended"  # ended early (an upcoming sale ended early never runs)
        if now >= self.ends_at:
            return "ended"
        return "upcoming" if now < self.starts_at else "live"

    @classmethod
    def overlapping(cls, starts_at, ends_at, exclude_pk=None):
        """Other sales whose live window shares time with [starts_at, ends_at). A sale ended early frees the rest of its time; one
        that was ended before it started has no window at all."""
        queryset = cls.objects.filter(starts_at__lt=ends_at).filter(
            models.Q(ended_early_at__isnull=True, ends_at__gt=starts_at) | models.Q(ended_early_at__gt=starts_at)
        ).exclude(ended_early_at__lte=models.F("starts_at"))
        return queryset.exclude(pk=exclude_pk) if exclude_pk else queryset

    # ---- rules ----

    def clean(self):
        super().clean()
        errors = {}
        if self.starts_at and self.ends_at and self.ends_at <= self.starts_at:
            errors["ends_at"] = "The sale must end after it starts."
        if self.ended_early_at and self.ends_at and self.ended_early_at > self.ends_at:
            errors["ended_early_at"] = "A sale cannot be ended after its end time."
        if not errors and self.starts_at and self.ends_at:
            other = self.overlapping(self.starts_at, self.window_end, self.pk if not self._state.adding else None).first()
            if other is not None and self.window_end > self.starts_at:
                errors["starts_at"] = f"This overlaps {other.name}. Only one sale can be live at a time."
        if not self._state.adding:
            stored = type(self).objects.filter(pk=self.pk).first()
            if stored is not None:
                self._clean_against_stored(stored, errors)
                if not self.plans.exists():
                    errors["plans"] = "Choose at least one plan."
        if errors:
            raise ValidationError(errors)

    def _clean_against_stored(self, stored, errors):
        """A live sale's start is locked (it has begun). Name, % off, months and the end can change: people who already registered keep
        the snapshot they were given, so an edit only applies to new sign-ups. An ended-early sale can only be put back while its
        original end is still in the future."""
        if stored.status() == "live":
            for name in ("starts_at",):
                now_value, was = getattr(self, name), getattr(stored, name)
                if name == "starts_at":  # forms drop microseconds
                    now_value, was = now_value.replace(microsecond=0), was.replace(microsecond=0)
                if now_value != was:
                    errors[name] = "The start cannot change once the sale has started."
            if self.ends_at <= timezone.now() and self.ended_early_at is None:
                errors["ends_at"] = "Use End now to end a live sale."
        if stored.ended_early_at and self.ended_early_at is None and self.ends_at <= timezone.now():
            errors["ended_early_at"] = "The original end time has passed, so this sale cannot be put back."


# ---------- Payment window (docs/features/payment-window.md) ----------

class PaymentWindow(BaseModel):
    """The time, after Spa 99 opens, in which registered members set up their paid membership (and keep a launch price).
    Opened by hand from System > Payments (now or scheduled). Only one window is active (scheduled or open) at a time: the
    conditional unique constraint on `is_active` makes the database refuse a second one, whatever two clicks do."""

    DRAFT, SCHEDULED, OPEN, CLOSED, CANCELLED = "draft", "scheduled", "open", "closed", "cancelled"
    STATUS_CHOICES = [(DRAFT, "Draft"), (SCHEDULED, "Scheduled"), (OPEN, "Open"), (CLOSED, "Closed"), (CANCELLED, "Cancelled")]
    ACTIVE = (SCHEDULED, OPEN)

    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=DRAFT, db_index=True)
    is_active = models.BooleanField(default=False, editable=False, help_text="True while scheduled or open (kept in step by save()).")
    scheduled_for = models.DateTimeField(null=True, blank=True)
    opened_at = models.DateTimeField(null=True, blank=True)
    closes_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    window_days = models.PositiveSmallIntegerField(null=True, blank=True, help_text="Length used when it opened (from System > Defaults at that time).")
    opened_by = models.ForeignKey("users.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    reminder_sent_at = models.DateTimeField(null=True, blank=True, help_text="When the reminder round was started (once per window).")
    confirmed_count = models.PositiveIntegerField(null=True, blank=True, help_text="Members the person confirmed when scheduling. If more are eligible when the time comes, payments do not open.")
    note = models.CharField(max_length=300, blank=True, help_text="Why a scheduled opening did not happen (shown on System > Payments).")

    history = HistoricalRecords()

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["is_active"], condition=models.Q(is_active=True), name="one_active_payment_window")]

    def __str__(self):
        return f"Payment window ({self.status})"

    def save(self, *args, **kwargs):
        self.is_active = self.status in self.ACTIVE
        fields = kwargs.get("update_fields")
        if fields is not None and "status" in fields:
            kwargs["update_fields"] = list({*fields, "is_active"})
        super().save(*args, **kwargs)


class PaymentNotice(BaseModel):
    """One email owed to one member in one window. Unique per (window, member, kind): the database makes "at most once" true,
    and the claim (queued to sending, a conditional update) makes two workers safe. Doubles as the send queue."""

    INVITE, REMINDER = "invite", "reminder"
    KIND_CHOICES = [(INVITE, "Payments are open"), (REMINDER, "Reminder")]
    QUEUED, SENDING, SENT, SKIPPED, FAILED = "queued", "sending", "sent", "skipped", "failed"
    STATUS_CHOICES = [(QUEUED, "Queued"), (SENDING, "Sending"), (SENT, "Sent"), (SKIPPED, "Skipped"), (FAILED, "Failed")]

    window = models.ForeignKey(PaymentWindow, on_delete=models.CASCADE, related_name="notices")
    registration = models.ForeignKey("users.InterestRegistration", on_delete=models.CASCADE, related_name="payment_notices")
    kind = models.CharField(max_length=10, choices=KIND_CHOICES)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=QUEUED, db_index=True)
    reason = models.CharField(max_length=200, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [models.UniqueConstraint(fields=["window", "registration", "kind"], name="one_payment_notice_per_member_kind")]

    def __str__(self):
        return f"{self.kind} {self.status}"


class PaymentMark(BaseModel):
    """The idempotency record of "this member has paid / is set up" (plans.payments.mark_paid). The key is unique: a Stripe webhook
    delivered twice, or a double click, finds the row and changes nothing."""

    registration = models.ForeignKey("users.InterestRegistration", on_delete=models.CASCADE, related_name="payment_marks")
    source = models.CharField(max_length=20)
    idempotency_key = models.CharField(max_length=120, unique=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.source} {self.idempotency_key}"


class Subscription(BaseModel):
    """A member's paid membership. Today only `source=manual` (set up in the Office for people who pay directly, outside the
    website: the agreed price is for the record and invoicing, nothing is charged). The Stripe phase uses the same table
    (`source=stripe`, `external_id` unique when set). One active subscription per member, enforced by the database."""

    MANUAL, STRIPE = "manual", "stripe"
    SOURCE_CHOICES = [(MANUAL, "Set up manually"), (STRIPE, "Online (Stripe)")]
    ACTIVE, CANCELLED = "active", "cancelled"
    STATUS_CHOICES = [(ACTIVE, "Active"), (CANCELLED, "Cancelled")]

    registration = models.ForeignKey("users.InterestRegistration", on_delete=models.CASCADE, related_name="subscriptions")
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT, related_name="+")
    source = models.CharField(max_length=10, choices=SOURCE_CHOICES, default=MANUAL)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=ACTIVE, db_index=True)
    start_date = models.DateField()
    agreed_price_ex_vat = models.DecimalField(
        "agreed price ex VAT", max_digits=8, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(Decimal("0"))],
        help_text="Per month, for the record and invoicing. It may differ from the list price. No payment is taken by the website.")
    agreed_months = models.PositiveSmallIntegerField(
        "months at the agreed price", null=True, blank=True, validators=[MinValueValidator(1)],
        help_text="How many months the agreed price lasts, then the plan's price (John: 20% off for 6 months is 6). Empty: the agreed price has no end.")
    billing_note = models.TextField(blank=True)
    external_id = models.CharField(max_length=100, null=True, blank=True, unique=True, help_text="Stripe subscription id (later).")
    created_by = models.ForeignKey("users.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = models.ForeignKey("users.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    history = HistoricalRecords()

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["registration"], condition=models.Q(status="active"), name="one_active_subscription_per_member")]

    def __str__(self):
        return f"{self.source} subscription ({self.status})"


class PaymentStaffAlert(BaseModel):
    """One row per window and day: the staff were warned that sale holders are about to lose their launch price. The unique
    constraint makes "once a day" true even if the job runs twice."""

    window = models.ForeignKey(PaymentWindow, on_delete=models.CASCADE, related_name="staff_alerts")
    day = models.DateField()
    at_risk = models.PositiveIntegerField(default=0)
    emailed = models.PositiveSmallIntegerField(default=0, help_text="Staff emailed.")

    class Meta:
        ordering = ["-day"]
        constraints = [models.UniqueConstraint(fields=["window", "day"], name="one_staff_alert_per_day")]

    def __str__(self):
        return f"{self.day}: {self.at_risk} at risk"
