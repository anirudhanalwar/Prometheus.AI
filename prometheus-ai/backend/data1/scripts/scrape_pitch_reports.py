"""
Scraping engine for the Chepauk pitch-image dataset.

Only targets URLs listed in data1/scrape_targets.json — each one was manually
resolved and confirmed to be a dedicated "pitch report" article with robots.txt
permission for its path. This script does not discover or guess URLs; it only
fetches known-good ones, downloads the article's featured image, saves the
article text, and merges everything with the match facts from matches.csv
into data1/labels.csv.

Matches with no entry in scrape_targets.json are left for manual collection
(see data1/manual_collection.md) and are still written into labels.csv with
source="manual_needed" so the dataset manifest stays complete.
"""
import csv
import json
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup

DATA_DIR = Path(__file__).resolve().parents[1]
MATCHES_CSV = DATA_DIR / "matches.csv"
TARGETS_JSON = DATA_DIR / "scrape_targets.json"
IMAGES_DIR = DATA_DIR / "images"
REPORTS_DIR = DATA_DIR / "reports"
LABELS_CSV = DATA_DIR / "labels.csv"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
    )
}


def fetch_article(url: str) -> tuple[str | None, str | None]:
    """Returns (image_url, article_text) or (None, None) on failure."""
    resp = requests.get(url, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    og_image = soup.find("meta", property="og:image")
    image_url = og_image["content"] if og_image else None

    body = soup.select_one("div.storycontent")
    text = body.get_text(separator=" ", strip=True) if body else None

    return image_url, text


def download_image(image_url: str, dest: Path) -> bool:
    resp = requests.get(image_url, headers=HEADERS, timeout=20)
    if resp.status_code != 200:
        return False
    dest.write_bytes(resp.content)
    return True


def main():
    with open(TARGETS_JSON) as f:
        targets = json.load(f)

    with open(MATCHES_CSV, newline="", encoding="utf-8") as f:
        matches = list(csv.DictReader(f))

    rows = []
    scraped, failed, manual = 0, 0, 0

    for m in matches:
        date = m["date"]
        match_id = m["match_id"]
        url = targets.get(date)

        row = dict(m)
        row["source_url"] = url or ""
        row["image_path"] = ""
        row["report_text_path"] = ""
        row["source"] = "manual_needed"

        if url:
            try:
                image_url, text = fetch_article(url)
                ok_image = False
                if image_url:
                    img_name = f"{match_id}_{date}.jpg"
                    img_dest = IMAGES_DIR / img_name
                    ok_image = download_image(image_url, img_dest)
                    if ok_image:
                        row["image_path"] = f"images/{img_name}"

                if text:
                    txt_name = f"{match_id}_{date}.txt"
                    txt_dest = REPORTS_DIR / txt_name
                    txt_dest.write_text(text, encoding="utf-8")
                    row["report_text_path"] = f"reports/{txt_name}"

                if ok_image or text:
                    row["source"] = "scraped"
                    scraped += 1
                    print(f"[ok]   {date}  {m['team1']} vs {m['team2']}")
                else:
                    row["source"] = "scrape_failed"
                    failed += 1
                    print(f"[fail] {date}  no image/text found on page")
            except requests.RequestException as e:
                row["source"] = "scrape_failed"
                failed += 1
                print(f"[fail] {date}  {e}")

            time.sleep(1.5)  # be polite between requests
        else:
            manual += 1

        rows.append(row)

    fieldnames = list(rows[0].keys())
    with open(LABELS_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"\nDone. scraped={scraped} failed={failed} manual_needed={manual} total={len(rows)}")
    print(f"Wrote {LABELS_CSV}")


if __name__ == "__main__":
    main()
