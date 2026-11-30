"""Template tags for what search engines read (common.seo). Nothing here is visible on a page."""
from django import template
from django.utils.html import format_html

from common import seo
from plans.models import SiteSettings

register = template.Library()


@register.simple_tag(takes_context=True)
def canonical_url(context):
    return seo.canonical_url(context.get("request"))


@register.simple_tag
def share_image_url():
    return seo.absolute_static("common/img/og.png")


@register.simple_tag(takes_context=True)
def robots_meta(context):
    """<meta name="robots" content="noindex"> on the step pages (sign in, register, journey, account ...)."""
    return format_html('<meta name="robots" content="noindex">') if seo.is_noindex(context.get("request")) else ""


@register.simple_tag
def business_jsonld():
    """The DaySpa business details as a JSON-LD script, built from System settings (docs/features/seo.md S3)."""
    from content import services as content

    data = seo.business_schema(SiteSettings.load(), content.page_meta("home")["meta_description"])
    return format_html('<script type="application/ld+json">{}</script>', seo.json_ld(data))
