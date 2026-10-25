"""Inference wrapper around the trained pitch-classifier (MobileNetV3-Small,
fine-tuned head only — see pitch_vision_training/scripts/train.py). Loads
once at import time and serves predictions straight from the model: no LLM,
no generated commentary — just the class the model actually predicted and
its confidence.

Verified directly against this checkpoint before wiring it in (see
pitch_vision_training/scripts/predict.py for the same logic as a standalone
CLI tool): on the held-out Roboflow test set — close-up photos of bare pitch
surface, the domain it was trained on — it scores 56-100% per-class accuracy
and predictions spread across all 4 classes. Fed a wide-angle broadcast shot
(players/umpire in frame, pitch tiny and far away) it collapses to
predicting "spin_friendly" almost every time — that's an out-of-distribution
input problem, not the model always being broken. The photo matters: this
model needs a close-up of the bare pitch surface, not a shot of the match.
"""

from pathlib import Path

import torch
from PIL import Image
from torch import nn
from torchvision import models, transforms

WEIGHTS_PATH = Path(__file__).resolve().parent / "pitch_vision_training" / "weights" / "pitch_classifier.pt"
IMAGE_SIZE = 224
IMAGENET_MEAN = [0.485, 0.456, 0.406]
IMAGENET_STD = [0.229, 0.224, 0.225]

_EVAL_TF = transforms.Compose(
    [
        transforms.Resize(IMAGE_SIZE + 32),
        transforms.CenterCrop(IMAGE_SIZE),
        transforms.ToTensor(),
        transforms.Normalize(IMAGENET_MEAN, IMAGENET_STD),
    ]
)

_device = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
_model = None
_classes = None


def _build_model(num_classes: int) -> nn.Module:
    model = models.mobilenet_v3_small(weights=None)
    in_features = model.classifier[-1].in_features
    model.classifier[-1] = nn.Linear(in_features, num_classes)
    return model


def _load():
    global _model, _classes
    if _model is not None:
        return
    if not WEIGHTS_PATH.exists():
        raise RuntimeError(f"Pitch classifier weights not found at {WEIGHTS_PATH}")
    checkpoint = torch.load(WEIGHTS_PATH, map_location=_device, weights_only=True)
    classes = checkpoint["classes"]
    model = _build_model(num_classes=len(classes)).to(_device)
    model.load_state_dict(checkpoint["model_state"])
    model.eval()
    _model, _classes = model, classes


def predict_image(image: Image.Image) -> dict:
    _load()
    tensor = _EVAL_TF(image.convert("RGB")).unsqueeze(0).to(_device)
    with torch.no_grad():
        logits = _model(tensor)
        probs = torch.softmax(logits, dim=1).squeeze(0).tolist()
    probabilities = {cls: round(p, 4) for cls, p in zip(_classes, probs)}
    best_idx = max(range(len(probs)), key=lambda i: probs[i])
    return {
        "predicted_class": _classes[best_idx],
        "confidence": round(probs[best_idx], 4),
        "probabilities": probabilities,
    }


def decode_data_url(data_url: str) -> Image.Image:
    import base64
    import io

    header, _, encoded = data_url.partition(",")
    if not encoded:
        raise ValueError("Expected a data: URL with base64 image content")
    image_bytes = base64.b64decode(encoded)
    with Image.open(io.BytesIO(image_bytes)) as img:
        return img.convert("RGB")


def predict_data_url(data_url: str) -> dict:
    return predict_image(decode_data_url(data_url))
