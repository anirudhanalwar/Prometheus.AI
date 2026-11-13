"""Inference wrapper around the trained pitch-detector (YOLOv8-nano, single
class "Cricket_pitch" — see scripts/train_detector.py).

Stage 1 of the pitch-analysis pipeline: locates the pitch in a wide
broadcast-style photo and crops down to it, so stage 2 (the MobileNetV3
classifier in pitch_model.py, which only works on close-up pitch-surface
photos) receives the kind of input it was actually trained on.

Raises NoPitchDetectedError when no pitch is found above the confidence
threshold — the caller should surface that as an error to the user, not
fall back to classifying the raw (wrong-domain) photo.
"""

from pathlib import Path

from PIL import Image
from ultralytics import YOLO

REPO_ROOT = Path(__file__).resolve().parents[2]
WEIGHTS_PATH = REPO_ROOT / "datas" / "pitch-classification-dataset" / "weights" / "pitch_detector.pt"
CONFIDENCE_THRESHOLD = 0.4

_model = None


class NoPitchDetectedError(Exception):
    pass


def _load() -> YOLO:
    global _model
    if _model is None:
        if not WEIGHTS_PATH.exists():
            raise RuntimeError(f"Pitch detector weights not found at {WEIGHTS_PATH}")
        _model = YOLO(WEIGHTS_PATH)
    return _model


def assert_pitch_present(image: Image.Image) -> None:
    """Raise NoPitchDetectedError if no pitch is found in the photo.

    Used as a gate only — not to crop. pitch_classifier.pt was trained on
    full broadcast-framed photos (pitch + players + scoreboard in frame),
    not tight close-up crops, so cropping to just the detected box actually
    pushes the image further out of the classifier's training distribution
    (verified: same photo went from a reasonable bowling/spin split
    uncropped to a false 94%-confident spin_friendly once cropped). Keep
    the detector for presence-checking only until the classifier is
    retrained on detector-cropped images, if that's ever worth doing.
    """
    model = _load()
    results = model.predict(image, conf=CONFIDENCE_THRESHOLD, verbose=False)[0]
    if len(results.boxes) == 0:
        raise NoPitchDetectedError("No pitch detected in this photo.")
