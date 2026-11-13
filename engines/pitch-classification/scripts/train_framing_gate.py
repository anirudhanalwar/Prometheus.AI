"""Trains the framing-gate classifier: YOLOv8n-cls fine-tuned on
datas/pitch-classification-dataset/data/framing_gate/ (built by
build_framing_gate_dataset.py) to tell a close-up bare-pitch photo apart
from anything else (wide broadcast shots, unusable scraped thumbnails,
unrelated photos) — a gate, not a judgment of pitch type.

Usage:
    python3 build_framing_gate_dataset.py   # once, or whenever source data changes
    python3 train_framing_gate.py
"""

import time
from pathlib import Path

from ultralytics import YOLO

REPO_ROOT = Path(__file__).resolve().parents[3]
DATASET_DIR = REPO_ROOT / "datas" / "pitch-classification-dataset" / "data" / "framing_gate"
RUNS_DIR = REPO_ROOT / "datas" / "pitch-classification-dataset" / "runs"
WEIGHTS_DIR = REPO_ROOT / "datas" / "pitch-classification-dataset" / "weights"

# Deliberately conservative: CPU-only (keeps this off the GPU/MPS thermal
# path entirely), small batch, few epochs, and a cooldown pause between
# epochs — this is a tiny frozen-backbone linear-probe job on ~2600 images,
# it doesn't need to run hot or fast.
EPOCHS = 8
BATCH_SIZE = 8
COOLDOWN_SECONDS = 8


def _cooldown_callback(trainer):
    print(f"[cooldown] pausing {COOLDOWN_SECONDS}s before next epoch...")
    time.sleep(COOLDOWN_SECONDS)


def main() -> None:
    model = YOLO("yolov8n-cls.pt")
    model.add_callback("on_train_epoch_end", _cooldown_callback)
    model.train(
        data=str(DATASET_DIR),
        epochs=EPOCHS,
        batch=BATCH_SIZE,
        imgsz=224,
        device="cpu",
        workers=0,
        project=str(RUNS_DIR),
        name="framing_gate",
        exist_ok=True,
        verbose=True,
    )

    best = RUNS_DIR / "framing_gate" / "weights" / "best.pt"
    dest = WEIGHTS_DIR / "framing_gate.pt"
    dest.write_bytes(best.read_bytes())
    print(f"\ncopied best checkpoint -> {dest}")


if __name__ == "__main__":
    main()
