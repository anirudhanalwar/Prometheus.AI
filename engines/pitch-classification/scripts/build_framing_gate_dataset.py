"""Builds the dataset for the framing-gate classifier: a binary "does this
photo look like the kind of photo our 4-class pitch classifier was trained
on" check, not a judgment of pitch type.

positive (closeup_pitch): every image across all 4 classes/splits of
  pitch_classification_clean — the exact training distribution the 4-class
  classifier (pitch_model.py) expects. Note: despite that classifier's own
  docstring calling this "close-up of bare pitch surface", a visual check
  found these are still broadcast-style shots with players/umpire/overlays
  in frame — the real property shared across this set is zoom level: the
  pitch strip fills most of the frame.
negative (not_closeup): wide match-broadcast photos (pitch_detection's
  images — same broadcast style, but more outfield/stadium around a
  relatively smaller pitch) plus the already-flagged-unusable scraped
  thumbnails. This wider framing is the out-of-distribution input that made
  the 4-class classifier collapse to spin_friendly (see plan.md) — framing
  this as its own binary gate means the 4-class classifier never has to see
  it at all.

Builds datas/pitch-classification-dataset/data/framing_gate/{train,val}/
{closeup_pitch,not_closeup}/ as symlinks into the existing, already-tracked
image files (no duplication of ~90MB of binary content) with a deterministic
85/15 split per class.

Usage:
    python3 build_framing_gate_dataset.py
"""

import random
from pathlib import Path

SEED = 42
VAL_FRACTION = 0.15

REPO_ROOT = Path(__file__).resolve().parents[3]
PITCH_DATASET_DIR = REPO_ROOT / "datas" / "pitch-classification-dataset" / "data"
POSITIVE_SOURCE_DIRS = [
    PITCH_DATASET_DIR / "pitch_classification_clean" / split / cls
    for split in ("train", "valid", "test")
    for cls in ("batting_friendly", "bowling_friendly", "seam_friendly", "spin_friendly")
]
NEGATIVE_SOURCE_DIRS = [
    PITCH_DATASET_DIR / "pitch_detection" / split / "images" for split in ("train", "valid", "test")
] + [REPO_ROOT / "datas" / "agents-dataset" / "chepauk-pitch-reports-legacy" / "images" / "scraped_unusable_thumbnails"]

OUT_DIR = PITCH_DATASET_DIR / "framing_gate"
IMAGE_EXTS = {".jpg", ".jpeg", ".png"}


def _collect(dirs: list[Path]) -> list[Path]:
    paths = []
    for d in dirs:
        if not d.exists():
            continue
        paths.extend(p for p in d.iterdir() if p.suffix.lower() in IMAGE_EXTS)
    return paths


def _link_split(paths: list[Path], class_name: str, source_tag: str) -> None:
    rng = random.Random(SEED)
    shuffled = sorted(paths)  # sort first so shuffle is reproducible regardless of os.listdir order
    rng.shuffle(shuffled)
    n_val = max(1, round(len(shuffled) * VAL_FRACTION))
    val_paths, train_paths = shuffled[:n_val], shuffled[n_val:]

    for split_name, split_paths in (("train", train_paths), ("val", val_paths)):
        dest_dir = OUT_DIR / split_name / class_name
        dest_dir.mkdir(parents=True, exist_ok=True)
        for src in split_paths:
            # Prefix with a short source tag since different source folders
            # can repeat the same basename (e.g. hashed filenames).
            dest = dest_dir / f"{source_tag}_{src.name}"
            if dest.exists() or dest.is_symlink():
                continue
            dest.symlink_to(src.resolve())


def main() -> None:
    positive = _collect(POSITIVE_SOURCE_DIRS)
    negative = _collect(NEGATIVE_SOURCE_DIRS)
    print(f"positive (closeup_pitch): {len(positive)} images")
    print(f"negative (not_closeup):   {len(negative)} images")

    _link_split(positive, "closeup_pitch", "pos")
    _link_split(negative, "not_closeup", "neg")

    for split in ("train", "val"):
        for cls in ("closeup_pitch", "not_closeup"):
            d = OUT_DIR / split / cls
            print(f"{split}/{cls}: {len(list(d.iterdir())) if d.exists() else 0}")


if __name__ == "__main__":
    main()
