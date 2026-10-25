"""
Generates data1/manual_collection.md — the checklist of every Chepauk match
(2015-onward) that still needs a hand-collected pitch photo.

Every match needs a photo: the scraping engine could only get genuine
descriptive TEXT for 17 matches (Business Standard, 2024-2026) — its images
turned out to be reused generic thumbnails, not real pitch photos, confirmed
by visual inspection (see labels.csv `image_note`). So this list covers all
57 matches, not just the ones scraping couldn't reach.
"""
import csv
import urllib.parse
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[1]
LABELS_CSV = DATA_DIR / "labels.csv"
OUT_MD = DATA_DIR / "manual_collection.md"


def search_link(date, team1, team2):
    q = f"{team1} vs {team2} {date} chepauk pitch report"
    return f"https://www.google.com/search?q={urllib.parse.quote(q)}&tbm=isch"


def main():
    with open(LABELS_CSV, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    has_text = [r for r in rows if r["report_text_path"]]
    no_text = [r for r in rows if not r["report_text_path"]]

    lines = []
    lines.append("# Manual pitch-photo collection checklist\n")
    lines.append(
        "Every match below still needs a real pitch-condition photo "
        "(close-up of the strip — cracks, grass cover, dryness), placed in "
        "`data1/images/manual/`, filename pattern `<match_id>_<date>.jpg`.\n"
    )
    lines.append(
        "**Why all 57, not just the unscraped ones:** the scraping engine "
        "pulled genuine article text for 17 matches, but their featured "
        "images turned out to be reused generic thumbnails (confirmed by "
        "visual inspection), not real pitch photos. So every match needs a "
        "hand-collected image regardless.\n"
    )
    lines.append(
        "**How to use the search link:** click it, go to Images, look for a "
        "close-up shot of the actual square/strip (curator walking the "
        "pitch, dry/cracked surface, grass cover) — not a wide stadium shot, "
        "team graphic, or player photo. Save it, note the filename below.\n"
    )

    lines.append(f"\n## Matches with text already saved ({len(has_text)}) — just need the photo\n")
    lines.append("| Date | Season | Match | Saved text | Image search |")
    lines.append("|---|---|---|---|---|")
    for r in has_text:
        link = search_link(r["date"], r["team1"], r["team2"])
        lines.append(
            f"| {r['date']} | {r['season']} | {r['team1']} vs {r['team2']} "
            f"| `{r['report_text_path']}` | [search]({link}) |"
        )

    lines.append(f"\n## Matches needing both photo and description ({len(no_text)})\n")
    lines.append("| Date | Season | Match | Image search |")
    lines.append("|---|---|---|---|")
    for r in no_text:
        link = search_link(r["date"], r["team1"], r["team2"])
        lines.append(
            f"| {r['date']} | {r['season']} | {r['team1']} vs {r['team2']} "
            f"| [search]({link}) |"
        )

    lines.append(f"\n---\nTotal matches: {len(rows)}. Text saved: {len(has_text)}. "
                  f"Photos saved so far: 0.\n")

    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {OUT_MD} — {len(rows)} matches listed")


if __name__ == "__main__":
    main()
