"""Clean the raw Roboflow 'pitch_classification' download.

Source dataset (not committed, lives outside the repo): a Roboflow community
export with 4 classes (seam_friendly / batting_friendly / bowling_friendly /
spin_friendly) across train/valid/test folders. Verified by direct hashing
that the raw export has real problems: exact-duplicate images crossing
train/valid/test (inflates any reported accuracy via memorization) and
exact-duplicate images filed under two different class labels (contradicts
itself — can't both be right).

This script only removes what's objectively provable from file content
(identical bytes), never guesses which of two conflicting labels is
"correct" — a contradictory image is dropped entirely rather than kept
under either label, same principle as the deterministic fact-check already
used elsewhere in this project (alteredplan.md): don't train on a signal
you can't trust.

Usage:
    python3 clean_pitch_classification.py <raw_dataset_dir> <output_dir>
"""

import hashlib
import random
import shutil
import sys
from collections import defaultdict
from pathlib import Path

from PIL import Image, UnidentifiedImageError

SPLITS = ["train", "valid", "test"]
CLASSES = ["seam_friendly", "batting_friendly", "bowling_friendly", "spin_friendly"]
SPLIT_RATIOS = {"train": 0.727, "valid": 0.181, "test": 0.092}  # matches raw export's overall ratio
SEED = 42


def file_hash(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


def main(raw_dir: Path, out_dir: Path) -> None:
    hash_locations: dict[str, list[tuple[str, Path]]] = defaultdict(list)

    for split in SPLITS:
        for cls in CLASSES:
            cls_dir = raw_dir / split / cls
            if not cls_dir.is_dir():
                continue
            for path in cls_dir.iterdir():
                if not path.is_file():
                    continue
                hash_locations[file_hash(path)].append((cls, path))

    total_files = sum(len(v) for v in hash_locations.values())

    # Drop any hash that appears under more than one class label — can't
    # trust either label for an image the dataset itself disagrees about.
    contradictory = {h: locs for h, locs in hash_locations.items() if len({c for c, _ in locs}) > 1}
    clean_hashes = {h: locs for h, locs in hash_locations.items() if h not in contradictory}

    # One canonical file per remaining hash (first path, sorted, for determinism).
    canonical: dict[str, tuple[str, Path]] = {}
    corrupt = 0
    for h, locs in clean_hashes.items():
        cls, path = sorted(locs, key=lambda cp: str(cp[1]))[0]
        try:
            with Image.open(path) as img:
                img.verify()
        except (UnidentifiedImageError, OSError):
            corrupt += 1
            continue
        canonical[h] = (cls, path)

    # Re-split from scratch, per class, so the cleaned set has zero
    # cross-split duplicates by construction (each hash appears exactly once).
    by_class: dict[str, list[tuple[str, Path]]] = defaultdict(list)
    for h, (cls, path) in canonical.items():
        by_class[cls].append((h, path))

    rng = random.Random(SEED)
    if out_dir.exists():
        shutil.rmtree(out_dir)
    for split in SPLITS:
        for cls in CLASSES:
            (out_dir / split / cls).mkdir(parents=True, exist_ok=True)

    final_counts: dict[str, dict[str, int]] = {s: {} for s in SPLITS}
    for cls, items in by_class.items():
        rng.shuffle(items)
        n = len(items)
        n_train = round(n * SPLIT_RATIOS["train"])
        n_valid = round(n * SPLIT_RATIOS["valid"])
        split_slices = {
            "train": items[:n_train],
            "valid": items[n_train : n_train + n_valid],
            "test": items[n_train + n_valid :],
        }
        for split, slice_items in split_slices.items():
            final_counts[split][cls] = len(slice_items)
            for h, path in slice_items:
                dest = out_dir / split / cls / f"{h}{path.suffix.lower()}"
                shutil.copy2(path, dest)

    print(f"raw files scanned:            {total_files}")
    print(f"unique content hashes:        {len(hash_locations)}")
    print(f"dropped (contradictory label): {len(contradictory)}")
    print(f"dropped (corrupt/unreadable): {corrupt}")
    print(f"kept (clean, unique, valid):  {len(canonical)}")
    print()
    for split in SPLITS:
        row = final_counts[split]
        print(f"{split:6s} " + "  ".join(f"{c}={row.get(c, 0)}" for c in CLASSES) + f"  total={sum(row.values())}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Usage: python3 clean_pitch_classification.py <raw_dataset_dir> <output_dir>")
        sys.exit(1)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
