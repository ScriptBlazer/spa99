# Feature: SEO (search engines and Google listing)

Branch `feature/seo`, opened 2026-11-29 after PR 46 merged. Builds on `website.md` ("SEO basics"). Outside the code, already done by Moishe: Search Console (both domains, change of address spa99.uk → spa99.co.uk on 2026-11-28) and the Google Business Profile "Spa 99" (Day spa, verified, 2026-11-29).

## Goal
When someone searches for a men's spa, sauna or steam room in North London, Google shows Spa 99 with the right pages, a clear title and description, and the business details (address, phone, map, Instagram).

## Principles
- Brand voice (`BRAND.md` section 6): short, calm, no hype. Keywords go in naturally, never stuffed.
- Copy stays in `content` rows. Changes on live go through `backfill_site_data` (guarded on the exact old text, dry run first), and `content/seed.py` for new installs. Never in migrations.
- No third-party scripts. No cookies. GA4 waits for paid ads (PROJECT.md 2026-11-28).
- Every new business detail is a System setting, not a constant.

## Moishe's rule (2026-11-30)
"Don't change the look of the website." Only tags, titles, descriptions, alt text and things Google reads. No visible text, layout or new links on the pages. Tech lead decides the details and tells Moishe afterwards what was done and why.

## S1. Titles and descriptions
Title row + " | Spa 99" (the base template adds the suffix; home is the exception and is whole). Descriptions never mention the opening date (Moishe 2026-11-29, Google listing; kept the same here).

| Page | Title | Description |
|---|---|---|
| home | Spa 99 \| Private Men's Spa in North London | Spa 99 is a private spa for men in North London, with wet and dry saunas, a cold plunge, a relaxing zone, a gym and a massage room. Beyond Luxury. |
| spa | Saunas, Cold Plunge and Gym in North London | Inside Spa 99: wet and dry saunas, a cold plunge and showers, a relaxing zone, a gym and a massage room. A private spa for men in London N4. |
| tour | (room name), virtual tour (unchanged pattern) | Take a virtual tour of Spa 99, a private spa for men in North London: the lounge, the saunas, the relaxing zone and the gym. |
| memberships | Memberships and Prices | Spa 99 memberships and single visits for men in North London. Compare the tiers, with prices shown ex VAT and inc VAT. |
| gold | Gold Card (unchanged) | unchanged |
| book | Book (unchanged) | Book your visit to Spa 99, a private spa for men in North London. Booking opens soon. |
| visit | Visit Us, 99c Vale Road, London N4 | Find Spa 99 at BML House, 99c Vale Road, London N4 1PR. A private spa for men in Harringay, North London. |
| privacy, terms | unchanged | unchanged |

## S2. Headlines
- Unchanged (no change to the look). Keywords go in titles, descriptions, alt text and the business details. No hidden text (Google penalises it).

## S3. Business details for Google (JSON-LD)
- `DaySpa` on every public page (not only home), from settings: name, description, url, logo, image, telephone, email, address, geo (latitude and longitude), `hasMap` (Google listing link), `sameAs` (Instagram, Google listing).
- Opening hours are left out of JSON-LD until the spa opens (Google uses the Business Profile's hours).
- New System settings: phone number, Instagram link, Google listing link, latitude, longitude. Empty = left out, never an error.
- Instagram (Moishe 2026-11-30): `https://www.instagram.com/bml.spa99/`, filled by `setup_live` and the backfill (not `seed_all`, so a fresh local install has none until set in System). Used only in the business details (no new visible link, per "don't change the look").

## S4. Which pages Google sees
- Sitemap adds each tour room URL and `lastmod` (from the page's last edit).
- `noindex` (and kept out of the sitemap) for pages that are steps, not content: register, sign in, password pages, journey, Gold apply, add-number, account.
- Control host gets the same `Disallow: /` robots.txt as Office and System.

## S5. Share and link previews
- `og:url`, Twitter title, description and image. One share image (`og.png`) for every page; per-page share images deferred (2026-11-30).
- `apple-touch-icon` (PNG) next to the SVG favicon.

## S6. Images
- Real alt text on every content image (no empty alt on meaningful images; decorative ones stay empty on purpose).
- Width and height on the tour room image (layout shift).

## S7. Google listing short link
- `spa99.co.uk/g` redirects (302) to the home page with `utm_source=google&utm_medium=organic&utm_campaign=business_profile`, so Google listing visits show in Office > Analytics without people seeing tags. Disallowed in robots.txt, not in the sitemap. Moishe then puts `https://spa99.co.uk/g` as the listing's website.

## Acceptance checks
- Each public page: one title, one description, one canonical (spa99.co.uk), one H1.
- Google's Rich Results Test passes for the business details.
- `noindex` pages are not in the sitemap; sitemap pages are never `noindex`.
- Tests cover: sitemap contents, robots lines, JSON-LD built from settings (empty settings left out), noindex pages, `/g` redirect.
- Lighthouse SEO 100 on mobile for home and the spa.

## As built (2026-11-30)
Nothing visible changed: no text, layout, CSS or links. H1s are as they were.

**Code**
- `common/seo.py`: `site_root()` (settings `SITE_URL`, which is `https://` + `DOMAIN`), `canonical_url()`, `business_schema()` (the DaySpa dict, empty values left out), `json_ld()` (escapes `<`, `>`, `&` so a value can never close the script tag), `NOINDEX_URL_NAMES`. Tags in `common/templatetags/seo_tags.py`.
- `common/templates/common/_head.html`: canonical and `og:url` use the public domain over https (not the request host; the staff hosts keep their own), `og:image` absolute on the public domain, `twitter:title`, `twitter:description`, `twitter:image`, `apple-touch-icon` (the existing 180x180 `common/img/app/apple-touch-icon.png`, nothing new made), and `<meta name="robots" content="noindex">` for the step pages.
- `common/templates/base.html`: the DaySpa JSON-LD block when the view sets `jsonld` (every content page in `pages.views.JSONLD_PAGES` plus each tour room; never journey, Gold apply, sign in, register, account). The hard-coded block on Home is gone. Home's whole title now comes from its Page row (`HOME_TITLE`, no second suffix).
- Noindex (meta) by URL name: login, register (and sent, verify), forgot and reset password, password change, journey, Gold apply, add-number (also header, as before), every account page. The old hand-written noindex tags on the journey and Gold apply templates were removed (one tag now).
- `pages/views.py`: sitemap lists the content pages, each tour room (`/tour/<slug>/`, not the lounge, which is `/tour/`) with `<lastmod>` = the latest edit of the Page row or any of its Sections; memberships still only while `memberships_public`. All `<loc>` and the robots `Sitemap:` line use the public domain. robots adds `Disallow: /g/`.
- `/g/` and `/g`: 302 to `/?utm_source=google&utm_medium=organic&utm_campaign=business_profile` (`pages.views.google_listing`). The analytics counter only counts 200 HTML pages, so the 302 is not a page view and the landing on `/` is counted once as campaign `google|organic|business_profile|` (tested end to end).
- Control host: `/robots.txt` with `Disallow: /` (as Office and System).
- Tour room photo: `width` and `height` from the image manifest (not for an uploaded replacement photo: its size is not stored). Gold page card picture gets the alt "The Spa 99 Gold Card". Every other empty alt is a decorative duplicate (hero end frame, kit tiles, preview thumbnails, 3D card art) and stays empty on purpose.

**Settings and migration**
- `plans` migration `0037_seo_business_details` (schema only): `SiteSettings.phone_number` (text, stored as typed with the country code, e.g. `+44 20 4538 4999`; given to Google as is), `instagram_url`, `google_maps_url` (https URLs), `latitude`, `longitude` (Decimal, 6 places, nullable). Edited in System > Settings, group "Business details for Google". All optional.
- No new env vars. The public domain is the existing `DOMAIN` / `SITE_URL`.
- Filled when empty, never overwritten: by `setup_live` (`SITE_SETTINGS`, from `plans.seed.BUSINESS_DETAILS`) and by `backfill_site_data`: phone `+44 20 4538 4999`, Instagram `https://www.instagram.com/bml.spa99/`, latitude `51.57614`, longitude `-0.08982` (postcode N4 1PR). `google_maps_url` stays empty for Moishe.

**Backfill entry** (`backfill_site_data`, `_seo_2026_11_30`, dry run lists it): Page title and description for home, spa, tour (description only), memberships, book (description only), visit change only while the row still holds the exact old seeded text; a row edited in Control is left alone. `content/seed.py` has the new text for new installs. Descriptions no longer use `{opening}` (the placeholder still works if someone types it).

**Tests** `pages/tests/test_seo.py`: titles (home whole, no double suffix), canonical and share tags, sitemap contents and switch, sitemap pages never noindex, robots lines incl. control, noindex steps, `/g/` redirect and analytics, JSON-LD from settings with empty fields left out and escaping, backfill guards.

**Not checked from here**: Google's Rich Results Test and Lighthouse (need the live site). Run both after deploy. Moishe still pastes the Google listing link into System > Settings.
