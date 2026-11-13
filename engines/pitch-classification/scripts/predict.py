"""Load the trained MobileNetV3-Small pitch classifier and run inference on
a single image. Mirrors the exact architecture + eval transform used in
train.py so the loaded weights line up.

Usage (CLI smoke test):
    python3 predict.py <image_path> [<image_path> ...]
"""

import sys
from pathlib import Path

import torch
from PIL import Image
from torch import nn
from torchvision import models, transforms

WEIGHTS_PATH = Path(__file__).resolve().parents[3] / "datas" / "pitch-classification-dataset" / "weights" / "pitch_classifier.pt"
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

_model = None
_classes = None
_device = torch.device("mps" if torch.backends.mps.is_available() else "cpu")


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
        raise FileNotFoundError(f"No trained weights at {WEIGHTS_PATH}")
    checkpoint = torch.load(WEIGHTS_PATH, map_location=_device, weights_only=True)
    classes = checkpoint["classes"]
    model = _build_model(num_classes=len(classes)).to(_device)
    model.load_state_dict(checkpoint["model_state"])
    model.eval()
    _model, _classes = model, classes


def predict(image: Image.Image) -> dict:
    """Returns {"predicted_class": str, "confidence": float, "probabilities": {cls: float}}."""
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


def predict_path(path: str) -> dict:
    with Image.open(path) as img:
        return predict(img)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python3 predict.py <image_path> [<image_path> ...]")
        sys.exit(1)
    for p in sys.argv[1:]:
        result = predict_path(p)
        print(f"{p}")
        print(f"  predicted: {result['predicted_class']}  (confidence {result['confidence']})")
        print(f"  probabilities: {result['probabilities']}")
