# Feature: SEO (search engines and Google listing)

Branch `feature/seo`, opened 2026-11-29 after PR 46 merged. Builds on `website.md` ("SEO basics"). Outside the code, already done by Moishe: Search Console (both domains, change of address spa99.uk → spa99.co.uk on 2026-11-28) and the Google Business Profile "Spa 99" (Day spa, verified, 2026-11-29).

## Goal
When someone searches for a men's spa, sauna or steam room in North London, Google shows Spa 99 with the right pages, a clear title and description, and the business details (address, phone, map, Instagram).

## Principles
- Brand voice (`BRAND.md` section 6): short, calm, no hype. Keywords go in naturally, never stuffed.
- Copy stays in `content` rows. Changes on live go through `backfill_site_data` (guarded on the exact old text, dry run first), and `content/seed.py` for new installs. Never in migrations.
- No third-party scripts. No cookies. GA4 waits for paid ads (PROJECT.md 2026-11-28).
- Every new business detail is a System setting, not a constant.

## S1. Titles and descriptions (copy for Moishe to approve first)
- Every public page gets a keyword-led title (under 60 characters) and description (120 to 155 characters): home, the spa, tour (and each room), memberships, Gold Card, book, visit, privacy, terms.
- Home title stays brand-first ("Spa 99 | ..."), moved from the template into the `Page` row.

## S2. Headlines
- Proposed: keep the big brand headings ("Beyond Luxury.", "The spa.") and add a small keyword line as the page's H1 (for example "Private men's spa, North London"). Waiting on Moishe.

## S3. Business details for Google (JSON-LD)
- `DaySpa` on every public page (not only home), from settings: name, description, url, logo, image, telephone, email, address, geo (latitude and longitude), `hasMap` (Google listing link), `sameAs` (Instagram, Google listing).
- Opening hours are left out of JSON-LD until the spa opens (Google uses the Business Profile's hours).
- New System settings: phone number, Instagram link, Google listing link, latitude, longitude. Empty = left out, never an error.
- Instagram (Moishe 2026-11-30): `https://www.instagram.com/bml.spa99/`, filled by the backfill and the seed. Also shown as an Instagram link in the site footer and on Visit us.

## S4. Which pages Google sees
- Sitemap adds each tour room URL and `lastmod` (from the page's last edit).
- `noindex` (and kept out of the sitemap) for pages that are steps, not content: register, sign in, password pages, journey, Gold apply, add-number, account.
- Control host gets the same `Disallow: /` robots.txt as Office and System.

## S5. Share and link previews
- `og:url`, Twitter title, description and image. Per-page share image where a page has a hero image, else the default.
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
