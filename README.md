# noahark369-site

Website of **noahark369.com**, hosted on Cloudflare Pages (migrated from Webador, Dec 2026).

- raw/ — one-time capture of the live Webador pages (main content), images and manifest.json.
- build.py — converts the captured Webador element tree into clean HTML with the new design and writes dist/.
- site.json — navigation, page sources, redirects (301 for removed duplicate pages), noindex list, contact details.
- templates/, assets/, pages/ — layout, design system, JS, and hand-written pages (/admin, 404).

Cloudflare Pages settings: build command python3 build.py, output directory dist.
Account, activation, checkout and admin features call the Supabase Edge Functions (account, admin).
