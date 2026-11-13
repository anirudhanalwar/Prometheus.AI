"""Inference wrapper around the framing-gate classifier (YOLOv8n-cls,
scripts/train_framing_gate.py) — a gate, not a judgment of pitch type.

Checks whether an uploaded photo looks like the kind of photo the 4-class
pitch classifier (pitch_model.py) was actually trained on. Both this
classifier's training images AND the out-of-distribution ones are
broadcast-style shots with players/umpire/scoreboard overlays in frame —
despite pitch_model.py's docstring describing the former as a "close-up of
bare pitch surface", a visual check of the actual training images found
players and overlays in essentially all of them. The real, learnable
distinction (confirmed by this classifier generalizing correctly to unseen
photos from both sides) is ZOOM LEVEL: a tight, pitch-focused shot where the
pitch strip fills most of the frame (trained on) vs. a wider shot where more
outfield/stadium surrounds a relatively smaller pitch (not trained on, and
it's the input that made the 4-class classifier collapse to spin_friendly —
see plan.md).

If the gate flags a photo, running it through the 4-class classifier anyway
produces an unreliable, falsely-confident result — this lets the caller
catch that case and ask for a better-framed photo instead, rather than
return a number that looks precise but isn't grounded.

Validated at 98.9% top-1 validation accuracy.
"""

from pathlib import Path

from PIL import Image
from ultralytics import YOLO

REPO_ROOT = Path(__file__).resolve().parents[2]
WEIGHTS_PATH = REPO_ROOT / "datas" / "pitch-classification-dataset" / "weights" / "framing_gate.pt"
POSITIVE_CLASS = "closeup_pitch"

_model = None


def _load() -> YOLO:
    global _model
    if _model is None:
        if not WEIGHTS_PATH.exists():
            raise RuntimeError(f"Framing-gate weights not found at {WEIGHTS_PATH}")
        _model = YOLO(WEIGHTS_PATH)
    return _model


def check_framing(image: Image.Image) -> dict:
    """Returns {"is_closeup": bool, "predicted_class": str, "confidence": float}."""
    model = _load()
    result = model.predict(image.convert("RGB"), verbose=False)[0]
    top1_idx = int(result.probs.top1)
    predicted_class = result.names[top1_idx]
    confidence = round(float(result.probs.top1conf), 4)
    return {
        "is_closeup": predicted_class == POSITIVE_CLASS,
        "predicted_class": predicted_class,
        "confidence": confidence,
    }
