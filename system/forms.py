from django import forms
from django.core.exceptions import FieldDoesNotExist, ValidationError
from django.utils import timezone

from common.jsonshape import has_non_ascii_digit
from common.validators import validate_sensible_year
from notifications import emailsettings
from plans.models import FINAL_POTENTIAL_CHOICES, SiteSettings, normalise_whatsapp_number

from . import services

TOKEN = "row_token"  # the hidden field every System form for an existing row carries (the row's version when the page was made)
DIGITS_MESSAGE = "Use the digits 0-9."


def add_model_error(form, error):
    """Show a model ValidationError on a form without ever crashing. A message for a field the form has goes on that field;
    anything else (a rule for the whole row, or a field that is not on this form) becomes a form-level error that names the field."""
    if not hasattr(error, "error_dict"):
        form.add_error(None, error)
        return
    for name, errors in error.error_dict.items():
        for item in errors:
            if name in form.fields:
                form.add_error(name, item)
                continue
            try:
                label = str(form._meta.model._meta.get_field(name).verbose_name)
                label = label[:1].upper() + label[1:]
            except FieldDoesNotExist:  # NON_FIELD_ERRORS or an unknown name
                label = ""
            for message in item.messages:
                form.add_error(None, f"{label}: {message}" if label else message)


class TokenField(forms.CharField):
    """The version token: never counts as a changed field (so it is never saved or listed)."""

    def __init__(self):
        super().__init__(required=False, widget=forms.HiddenInput)

    def has_changed(self, initial, data):
        return False


class VersionedForm(forms.ModelForm):
    """Base of every System form that edits a row.

    1. Version token. A form for an existing row carries `row_token`, the services.row_fingerprint of the row's fields as
       the page rendered them. Validation fails with STALE_MESSAGE when the row has changed since (nothing is saved;
       `form.stale` is set so the view answers 409). A POST without a token (a script, a test) is not checked: every
       page the System renders carries one. Works without a request, so the code view can validate through it too.
    2. Digits. Number and money inputs accept only 0-9 (Django would take Arabic-Indic digits and save them as ASCII)."""

    stale = False

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if isinstance(field, forms.IntegerField):  # also Decimal and Float
                field.to_python = self._ascii_only(field.to_python)
        if not self.instance._state.adding:
            self.fields[TOKEN] = TokenField()
            self.initial[TOKEN] = self.fingerprint(self.instance)

    @staticmethod
    def _ascii_only(original):
        def to_python(value):
            if has_non_ascii_digit(value):
                raise ValidationError(DIGITS_MESSAGE, code="invalid")
            return original(value)
        return to_python

    def version_fields(self):
        names = {f.name for f in self.instance._meta.concrete_fields}
        return [name for name in self.fields if name in names]

    def fingerprint(self, row):
        """The row's version (a form with extra parts, like a many-to-many, adds them here)."""
        return services.row_fingerprint(row, self.version_fields())

    def ensure_current(self, lock=False):
        """Raise ValidationError(STALE_MESSAGE) unless the row still has the version this form was made from."""
        token = self.cleaned_data.get(TOKEN) if TOKEN in self.fields else ""
        if not token:
            return
        row = services.current_row(self.instance, lock=lock)
        if row is None or self.fingerprint(row) != token:
            self.stale = True
            raise ValidationError(services.STALE_MESSAGE, code="stale")

    def clean(self):
        data = super().clean()
        self.ensure_current()
        return data


class EmailsForm(VersionedForm):
    class Meta:
        model = SiteSettings
        fields = ["gold_approver_cc", "voicemail_email_to", "contact_email", "lead_next_morning_on", "lead_next_morning_at", "lead_next_morning_min_hours"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("lead_next_morning_at", "lead_next_morning_min_hours"):
            self.fields[name].required = False  # a post without them (older forms, scripts) keeps the saved value

    def clean_voicemail_email_to(self):
        if "voicemail_email_to" not in self.data:  # a post without it (older forms, scripts) keeps the saved list; an empty box clears it on purpose
            return self.instance.voicemail_email_to
        return self.cleaned_data.get("voicemail_email_to", "")

    def clean_lead_next_morning_at(self):
        return self.cleaned_data.get("lead_next_morning_at") or self.instance.lead_next_morning_at

    def clean_lead_next_morning_min_hours(self):
        value = self.cleaned_data.get("lead_next_morning_min_hours")
        return self.instance.lead_next_morning_min_hours if value is None else value

    def clean(self):
        data = super().clean()
        data["contact_email"] = self._single(data.get("contact_email", ""))
        return data

    @staticmethod
    def _single(value):
        from common.validators import split_emails

        if len(split_emails(value)) > 1:
            raise forms.ValidationError({"contact_email": "Enter one address."})
        return value


class FooterForm(VersionedForm):
    """System > Emails > Footer: the three lines under every email. A blank line is left out; placeholders are checked."""

    class Meta:
        model = SiteSettings
        fields = list(emailsettings.LINE_FIELDS)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.required = False

    def clean(self):
        data = super().clean()
        for name, problems in emailsettings.validate_lines(data).items():
            for problem in problems:
                self.add_error(name, problem)
        return data


class ApprovalForm(VersionedForm):
    """System > Approval: the final approval switch and which potentials wait for it. Ticks are stored as "low,medium"."""

    final_approval_potentials = forms.MultipleChoiceField(
        label="Potentials that wait", choices=FINAL_POTENTIAL_CHOICES, required=False, widget=forms.CheckboxSelectMultiple)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.initial["final_approval_potentials"] = self.instance.final_potential_list
        self.fields["final_approval_on"].label = "Final approval"

    def clean_final_approval_potentials(self):
        chosen = set(self.cleaned_data["final_approval_potentials"])
        return ",".join(value for value, _ in FINAL_POTENTIAL_CHOICES if value in chosen)

    class Meta:
        model = SiteSettings
        fields = ["final_approval_on", "final_approval_potentials"]


LAUNCH_HELP = {
    "opening_date": "Shown as the month and year of opening. Leave empty until fixed.",
    "date_format": "How calendars in the Office and System show dates.",
    "opening_text": "Shown as the opening time while there is no opening date, e.g. January 2027.",
    "register_interest_open": "People can register their interest.",
    "journey_email_gate": "Ask for an email at the end of the questionnaire.",
    "memberships_public": "Shows the Memberships page and prices. Off for the soft launch.",
    "booking_open": "Marks booking as live: hides the \"booking not open yet\" line and tells the assistant. The booking system itself comes later.",
}


class RevenueForm(VersionedForm):
    """System > Revenue: when Revenue assumes members start paying (until the real opening date is set), and the two assumptions behind its "With your assumptions" figure.
    The page explains each setting itself (system/revenue.html), so the fields carry no help text. The date uses the shared calendar, one day (common/static/common/js/date-picker.js)."""

    PERCENT_MESSAGE = "Type a number from 0 to 100."
    LABELS = {"revenue_start_date": "Assumed start date", "revenue_paying_percent": "How many actually pay", "revenue_dropoff_percent": "Monthly drop-off"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, label in self.LABELS.items():
            self.fields[name].label, self.fields[name].help_text = label, ""
        date_field = self.fields["revenue_start_date"]
        date_field.error_messages.update(required="Choose a date.", invalid="Choose a date.")
        date_field.widget.attrs.update({"data-date-picker": True, "data-mode": "single", "data-format": self.instance.flatpickr_date_format, "data-empty": "Choose a date"})
        for name in ("revenue_paying_percent", "revenue_dropoff_percent"):
            field = self.fields[name]
            field.widget.attrs.update({"min": 0, "max": 100, "step": "0.01"})
            field.min_value, field.max_value = 0, 100
            field.error_messages.update({key: self.PERCENT_MESSAGE for key in ("required", "invalid", "max_digits", "max_decimal_places", "max_whole_digits")})

    def _percent(self, name):
        value = self.cleaned_data.get(name)
        if value is not None and not 0 <= value <= 100:
            raise forms.ValidationError(self.PERCENT_MESSAGE)
        return value

    def clean_revenue_start_date(self):
        value = self.cleaned_data.get("revenue_start_date")
        return value if value == self.instance.revenue_start_date else validate_sensible_year(value)  # a date already saved never blocks saving the other fields

    def clean_revenue_paying_percent(self):
        return self._percent("revenue_paying_percent")

    def clean_revenue_dropoff_percent(self):
        return self._percent("revenue_dropoff_percent")

    class Meta:
        model = SiteSettings
        fields = ["revenue_start_date", "revenue_paying_percent", "revenue_dropoff_percent"]
        widgets = {"revenue_start_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}


class WhatsappNumberField(forms.CharField):
    """Accepts '+44 7441 919990' or '07441 919990' and keeps 447441919990 (the model's 8 to 15 digits rule then applies)."""

    def to_python(self, value):
        return normalise_whatsapp_number(super().to_python(value))


class SettingsForm(VersionedForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["register_interest_open"].label = "Registration open"
        self.fields["memberships_public"].label = "Memberships page public"
        self.fields["journey_email_gate"].label = "Journey asks for an email"
        # One-line help for the Launch group, set here so the model's own help_text (and so a migration) stays as it is.
        for name, help_text in LAUNCH_HELP.items():
            self.fields[name].help_text = help_text
        self.fields["whatsapp_number"].widget.attrs.update({"placeholder": "447441919990", "inputmode": "tel", "autocomplete": "off"})
        self.fields["whatsapp_number"].help_text = ("Digits only, starting with the country code and no +, e.g. 447441919990 (UK 07441 919990). "
                                                     "If you type +44 or a leading 0 it is tidied for you. Empty = the WhatsApp buttons are hidden.")
        self.fields["whatsapp_message"].required = False  # empty = the link opens the chat with no message ready
        self.fields["whatsapp_rate_message"].required = False  # empty = the general message is used
        self.fields["date_format"].required = False  # a post without it keeps the saved format
        self.fields["code_theme_default"].required = False  # a post without it (older forms, scripts) keeps the saved theme
        for name, low, high in (("lock_idle_minutes", 1, 240), ("max_sign_in_hours", 1, 72)):
            self.fields[name].widget.attrs.update({"min": low, "max": high})
            self.fields[name].min_value, self.fields[name].max_value = low, high

    def clean_opening_date(self):
        """A new date cannot be in the past; a past date already saved never blocks saving the other fields."""
        value = self.cleaned_data.get("opening_date")
        if value and value != self.instance.opening_date and value < timezone.localdate():
            raise forms.ValidationError("The opening date cannot be in the past.")
        return value if value == self.instance.opening_date else validate_sensible_year(value)

    def clean_date_format(self):
        return self.cleaned_data.get("date_format") or self.instance.date_format

    def clean_code_theme_default(self):
        return self.cleaned_data.get("code_theme_default") or self.instance.code_theme_default

    def clean_vat_rate(self):
        rate = self.cleaned_data["vat_rate"]
        if rate < 0 or rate > 100:
            raise forms.ValidationError("Enter a rate between 0 and 100.")
        return rate

    class Meta:
        model = SiteSettings
        fields = ["opening_date", "date_format", "opening_text", "register_interest_open", "memberships_public", "journey_email_gate", "booking_open",  # subscribe_open hidden until card payments (Moishe 2026-10-29)
                  "join_wording", "show_leil_shishi", "vat_rate", "whatsapp_number", "whatsapp_message", "whatsapp_rate_message", "outreach_list_name", "lock_idle_minutes", "max_sign_in_hours", "code_theme_default",
                  "phone_number", "instagram_url", "google_maps_url", "latitude", "longitude"]
        widgets = {"opening_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}
        field_classes = {"whatsapp_number": WhatsappNumberField}
