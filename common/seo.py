"""What search engines read (docs/features/seo.md): canonical URLs, the DaySpa business details and the pages that must not be indexed.
Nothing here changes how a page looks."""
import json

from django.conf import settings
from django.templatetags.static import static
from django.utils.safestring import mark_safe

PUBLIC_URLCONF = "config.urls"

# Steps and private pages (url names): never indexed, never in the sitemap. The sign-in and password pages, the journey, the Gold application,
# the account and the add-number page are steps, not content.
NOINDEX_URL_NAMES = {
    "login", "register", "register_sent", "verify_email", "forgot_password", "reset_password", "password_change", "password_change_old",
    "journey", "journey_page", "gold_apply", "gold_apply_step", "add_number", "unsubscribe", "invite_link", "invite_setup", "account_delete",
    "account", "account_book", "account_membership", "account_you", "account_emails", "account_interest",
}


def is_public(request):
    """True on the public website host (the staff hosts keep their own look-ups and are never indexed)."""
    return getattr(request, "urlconf", PUBLIC_URLCONF) == PUBLIC_URLCONF


def site_root():
    """The public domain over https, from settings (SITE_URL, built from DOMAIN)."""
    return settings.SITE_URL.rstrip("/")


def absolute_static(path):
    url = static(path)
    return url if url.startswith(("http://", "https://")) else f"{site_root()}{url}"


def canonical_url(request):
    """The page's address on the public domain, never the host it was reached on. Staff hosts keep their own host."""
    if request is None:
        return ""
    if is_public(request):
        return f"{site_root()}{request.path}"
    return f"{request.scheme}://{request.get_host()}{request.path}"


def is_noindex(request):
    match = getattr(request, "resolver_match", None)
    return bool(match and match.url_name in NOINDEX_URL_NAMES and is_public(request))


def business_schema(site, description=""):
    """The DaySpa business details for Google, from System settings. Empty values are left out, never an error."""
    root = site_root()
    address = {"@type": "PostalAddress", "streetAddress": site.address_street, "addressLocality": site.address_town,
               "postalCode": site.address_postcode, "addressCountry": "GB"}
    data = {
        "@context": "https://schema.org", "@type": "DaySpa", "name": "Spa 99", "description": description, "url": f"{root}/",
        "logo": absolute_static("common/img/app/icon-512.png"), "image": absolute_static("common/img/og.png"),
        "telephone": site.phone_number, "email": site.contact_address,
        "address": {key: value for key, value in address.items() if value},
        "hasMap": site.google_maps_url,
        "sameAs": [url for url in (site.instagram_url, site.google_maps_url) if url],
    }
    if site.latitude is not None and site.longitude is not None:
        data["geo"] = {"@type": "GeoCoordinates", "latitude": float(site.latitude), "longitude": float(site.longitude)}
    return {key: value for key, value in data.items() if value not in ("", [], {}, None)}


def json_ld(data):
    """JSON for a <script type="application/ld+json"> block: < > & are escaped, so no value can close the tag."""
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return mark_safe(text.replace("<", "\\u003C").replace(">", "\\u003E").replace("&", "\\u0026"))
