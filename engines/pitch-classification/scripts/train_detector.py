"""Fine-tune YOLOv8-nano into a single-class pitch detector (Cricket_pitch).

This is the missing first stage for wide broadcast-shot inputs: the existing
pitch_classifier.pt (see train.py) only works on close-up photos of bare
pitch surface, and collapses to predicting spin_friendly on a wide shot
where the pitch is small and far away (out-of-distribution input, not a
broken model).

This detector locates and crops just the pitch region out of a wide shot,
so that crop — not the raw wide photo — is what gets handed to the
classifier. Dataset: Roboflow "cricket-pitch" v2, 951 broadcast-framed
images (IPL/CPL footage) with Cricket_pitch bounding boxes.

Usage:
    python3 train_detector.py
"""

from pathlib import Path

import torch
from ultralytics import YOLO

DATASET_DIR = Path(__file__).resolve().parents[3] / "datas" / "pitch-classification-dataset"
DATA_YAML = DATASET_DIR / "data" / "pitch_detection" / "data.yaml"
WEIGHTS_DIR = DATASET_DIR / "weights"
WEIGHTS_DIR.mkdir(parents=True, exist_ok=True)

IMAGE_SIZE = 640
MAX_EPOCHS = 80
PATIENCE = 15  # stop early if val mAP hasn't improved in this many epochs
BATCH_SIZE = 16


def main() -> None:
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    print(f"device: {device}")

    model = YOLO(str(WEIGHTS_DIR / "yolov8n.pt"))  # COCO-pretrained nano detector
    results = model.train(
        data=str(DATA_YAML),
        imgsz=IMAGE_SIZE,
        epochs=MAX_EPOCHS,
        patience=PATIENCE,
        batch=BATCH_SIZE,
        device=device,
        project=str(DATASET_DIR / "runs"),
        name="pitch_detector",
        exist_ok=True,
    )

    best = Path(results.save_dir) / "weights" / "best.pt"
    dest = WEIGHTS_DIR / "pitch_detector.pt"
    dest.write_bytes(best.read_bytes())
    print(f"\nsaved best checkpoint to: {dest}")

    print("\nevaluating on held-out test split...")
    test_model = YOLO(dest)
    metrics = test_model.val(data=str(DATA_YAML), split="test", device=device)
    print(f"test mAP50: {metrics.box.map50:.3f}  test mAP50-95: {metrics.box.map:.3f}")


if __name__ == "__main__":
    main()
