# Chepauk pitch dataset — status

Scope: all Chepauk T20 (IPL) matches from 2015 onward (post red-soil-renovation era) — 57 matches, derived directly from `prometheus-ai/public/IPL.csv`.

## Folder layout

- `matches.csv` — canonical 57-match list with per-match facts pulled from ball-by-ball data (scores, toss, result). Zero scraping involved; regenerate anytime with `scripts/build_match_list.py`.
- `scrape_targets.json` — the 17 Business Standard article URLs that were manually confirmed (not guessed) to be dedicated "pitch report" pieces, robots.txt-permitted.
- `scripts/scrape_pitch_reports.py` — the scraping engine. Only fetches URLs listed in `scrape_targets.json`; never discovers/guesses URLs.
- `reports/` — 16 genuine article-text files (one match's AMP page used a different layout and didn't extract — `2024-04-23`, still listed as text-missing in the manual checklist).
- `images/scraped_unusable_thumbnails/` — the 17 images the scraper downloaded. **Confirmed by visual inspection to be reused generic thumbnails** (wide stadium shot + player cutouts + text overlay, templated across articles — one even carried "VIVO IPL 2021" branding on a 2024 article). Not real pitch photos. Kept here, clearly labeled, instead of deleted, so nothing is silently lost — but **do not use these for training**.
- `images/manual/` — empty, waiting for hand-collected photos. Filename pattern: `<match_id>_<date>.jpg` (IDs/dates come from `matches.csv`/`labels.csv`).
- `manual_collection.md` — the checklist of all 57 matches still needing a real pitch photo, with a pre-built image-search link per match. 16 of them already have real descriptive text saved (linked in the checklist) — those just need the photo added.
- `labels.csv` — the master manifest: one row per match, joining `matches.csv` facts with scrape results (`source`, `report_text_path`, `image_path`, `image_usable`, `image_note`).

## Current state

- 57/57 matches have real statistical facts (score, toss, result) — done, zero manual work needed.
- 16/57 have genuine scraped descriptive text.
- 0/57 have a usable pitch-condition photo yet — this is the only remaining gap, and it's a manual-collection job (see `manual_collection.md`).

## Why no image source could be fully automated

Checked three sources directly before settling on this approach:
- ESPNcricinfo ground-archive page — hard-blocked (403, Akamai bot protection), not scrapable at all.
- Business Standard — robots.txt-permitted and text-scrapable, but its featured image is a reused template graphic, not a real pitch photo (confirmed by opening the downloaded files, not assumed).
- No source was found that reliably publishes a genuine close-up pitch photo per match in a scrapable way — this is why the image side of this dataset is fundamentally a manual-collection task, not an engineering gap to solve with a better scraper.
