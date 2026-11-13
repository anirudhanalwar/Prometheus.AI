import csv
import difflib
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DATASET_DIR = REPO_ROOT / "datas" / "player-reference-dataset" / "archive (1)"
PRIMARY_CSV = DATASET_DIR / "players_data_with_all_info.csv"
SECONDARY_CSV = DATASET_DIR / "players_info.csv"

_MATCH_CUTOFF = 0.90
_FIRST_TOKEN_CUTOFF = 0.80

_index: dict[str, tuple[str, str, str | None]] = {}
_loaded = False


def normalize_name(name: str) -> str:
    name = name.lower().strip()
    name = re.sub(r"[^a-z0-9\s]", "", name)
    name = re.sub(r"\s+", " ", name)
    return name


def _load_index() -> None:
    global _loaded
    if _loaded:
        return

    if PRIMARY_CSV.exists():
        with open(PRIMARY_CSV, encoding="utf-8", errors="replace") as f:
            for row in csv.DictReader(f):
                fullname = (row.get("fullname") or "").strip()
                image_path = (row.get("image_path") or "").strip()
                country_name = (row.get("country_name") or "").strip() or None
                if not fullname or not image_path:
                    continue
                key = normalize_name(fullname)
                if key and key not in _index:
                    _index[key] = (fullname, image_path, country_name)

    if SECONDARY_CSV.exists():
        with open(SECONDARY_CSV, encoding="utf-8", errors="replace") as f:
            for row in csv.DictReader(f):
                player_name = (row.get("player_name") or "").strip()
                image_url = (row.get("image_url") or "").strip()
                if not player_name or not image_url:
                    continue
                key = normalize_name(player_name)
                if key and key not in _index:
                    _index[key] = (player_name, image_url, None)

    _loaded = True


def _first_token_ratio(a: str, b: str) -> float:
    ta, tb = a.split(), b.split()
    if not ta or not tb:
        return 0.0
    return difflib.SequenceMatcher(None, ta[0], tb[0]).ratio()


def _match(query_name: str) -> tuple[str | None, str | None, str | None]:
    """Return (canonical_name, photo_url, country_name) for the best match,
    or (None, None, None).

    A high overall-similarity cutoff alone isn't enough — names like
    "Kartik Sharma" vs "Karn Sharma" score 0.83 (above a loose cutoff)
    despite being different people. Requiring the first name/initial to
    also match closely rules out same-surname mismatches like that.
    """
    _load_index()
    if not query_name or not query_name.strip():
        return None, None, None

    key = normalize_name(query_name)
    if key in _index:
        return _index[key]

    candidates = difflib.get_close_matches(key, _index.keys(), n=5, cutoff=_MATCH_CUTOFF)
    for candidate in candidates:
        if _first_token_ratio(key, candidate) >= _FIRST_TOKEN_CUTOFF:
            return _index[candidate]

    return None, None, None


def match_player_photo(query_name: str) -> tuple[str | None, str | None]:
    """Return (canonical_name, photo_url) for the best match, or (None, None)."""
    canonical_name, photo_url, _country = _match(query_name)
    return canonical_name, photo_url


def is_overseas_player(query_name: str) -> bool:
    """True only when the reference dataset confidently identifies the
    player as non-Indian. False (not "unknown") for no-match or India —
    callers should OR this with the user's explicit toggle, never replace
    it, so an unrecognized domestic player isn't silently miscategorized.
    """
    _canonical_name, _photo_url, country_name = _match(query_name)
    return bool(country_name) and country_name != "India"
