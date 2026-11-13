"""Fine-tune a pretrained MobileNetV3-Small into a 4-class pitch-reading
classifier (seam_friendly / batting_friendly / bowling_friendly / spin_friendly).

Transfer learning, not training from scratch: the ImageNet-pretrained
backbone is frozen (its general visual features are reused as-is) and only
a new small classification head is trained on our ~2,100 cleaned images.
This is deliberately the lighter, safer option — fewer parameters updated,
faster, lower overfitting risk on a dataset this size, and a trivial load
on the machine (a few hundred MB of memory, minutes of GPU time).

Usage:
    python3 train.py
"""

from pathlib import Path

import torch
from torch import nn
from torch.utils.data import DataLoader
from torchvision import datasets, models, transforms

DATASET_DIR = Path(__file__).resolve().parents[3] / "datas" / "pitch-classification-dataset"
DATA_DIR = DATASET_DIR / "data" / "pitch_classification_clean"
WEIGHTS_DIR = DATASET_DIR / "weights"
WEIGHTS_DIR.mkdir(parents=True, exist_ok=True)

CLASSES = ["batting_friendly", "bowling_friendly", "seam_friendly", "spin_friendly"]  # ImageFolder sorts alphabetically
BATCH_SIZE = 32
MAX_EPOCHS = 15
LEARNING_RATE = 1e-3
IMAGE_SIZE = 224

IMAGENET_MEAN = [0.485, 0.456, 0.406]
IMAGENET_STD = [0.229, 0.224, 0.225]


def build_model(num_classes: int) -> nn.Module:
    model = models.mobilenet_v3_small(weights=models.MobileNet_V3_Small_Weights.IMAGENET1K_V1)
    for param in model.parameters():
        param.requires_grad = False  # freeze the pretrained backbone

    in_features = model.classifier[-1].in_features
    model.classifier[-1] = nn.Linear(in_features, num_classes)  # new head, trainable by default
    return model


def build_loaders() -> tuple[DataLoader, DataLoader, DataLoader, list[int]]:
    train_tf = transforms.Compose(
        [
            transforms.RandomResizedCrop(IMAGE_SIZE, scale=(0.8, 1.0)),
            transforms.RandomHorizontalFlip(),
            transforms.ColorJitter(brightness=0.2, contrast=0.2, saturation=0.2),
            transforms.ToTensor(),
            transforms.Normalize(IMAGENET_MEAN, IMAGENET_STD),
        ]
    )
    eval_tf = transforms.Compose(
        [
            transforms.Resize(IMAGE_SIZE + 32),
            transforms.CenterCrop(IMAGE_SIZE),
            transforms.ToTensor(),
            transforms.Normalize(IMAGENET_MEAN, IMAGENET_STD),
        ]
    )

    train_ds = datasets.ImageFolder(DATA_DIR / "train", transform=train_tf)
    valid_ds = datasets.ImageFolder(DATA_DIR / "valid", transform=eval_tf)
    test_ds = datasets.ImageFolder(DATA_DIR / "test", transform=eval_tf)

    assert train_ds.classes == CLASSES, f"unexpected class order: {train_ds.classes}"

    # Inverse-frequency class weights so the under-represented spin_friendly
    # class (270 real images vs 500-700 for the others, after cleaning)
    # doesn't get drowned out during training.
    counts = [0] * len(CLASSES)
    for _, label in train_ds.samples:
        counts[label] += 1
    total = sum(counts)
    class_weights = torch.tensor([(total / c) ** 0.5 for c in counts], dtype=torch.float32)

    # num_workers=0 keeps this simple and avoids macOS multiprocessing
    # quirks — dataset is small enough that this isn't a speed bottleneck.
    train_loader = DataLoader(train_ds, batch_size=BATCH_SIZE, shuffle=True, num_workers=0)
    valid_loader = DataLoader(valid_ds, batch_size=BATCH_SIZE, shuffle=False, num_workers=0)
    test_loader = DataLoader(test_ds, batch_size=BATCH_SIZE, shuffle=False, num_workers=0)

    return train_loader, valid_loader, test_loader, class_weights


def run_epoch(model, loader, criterion, optimizer, device, train: bool) -> tuple[float, float]:
    model.train(train)
    total_loss, correct, total = 0.0, 0, 0
    with torch.set_grad_enabled(train):
        for images, labels in loader:
            images, labels = images.to(device), labels.to(device)
            outputs = model(images)
            loss = criterion(outputs, labels)

            if train:
                optimizer.zero_grad()
                loss.backward()
                optimizer.step()

            total_loss += loss.item() * images.size(0)
            correct += (outputs.argmax(1) == labels).sum().item()
            total += images.size(0)
    return total_loss / total, correct / total


def main() -> None:
    device = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
    print(f"device: {device}")

    train_loader, valid_loader, test_loader, class_weights = build_loaders()
    print(f"train/valid/test sizes: {len(train_loader.dataset)}/{len(valid_loader.dataset)}/{len(test_loader.dataset)}")
    print(f"class weights (inverse frequency): {dict(zip(CLASSES, class_weights.tolist()))}")

    model = build_model(num_classes=len(CLASSES)).to(device)
    criterion = nn.CrossEntropyLoss(weight=class_weights.to(device))
    # Only the new head has requires_grad=True, so this only ever updates
    # a small number of parameters — the frozen backbone is untouched.
    optimizer = torch.optim.AdamW(filter(lambda p: p.requires_grad, model.parameters()), lr=LEARNING_RATE)

    best_valid_acc = 0.0
    best_epoch = -1
    for epoch in range(1, MAX_EPOCHS + 1):
        train_loss, train_acc = run_epoch(model, train_loader, criterion, optimizer, device, train=True)
        valid_loss, valid_acc = run_epoch(model, valid_loader, criterion, optimizer, device, train=False)
        print(
            f"epoch {epoch:2d}/{MAX_EPOCHS}  "
            f"train_loss={train_loss:.4f} train_acc={train_acc:.3f}  "
            f"valid_loss={valid_loss:.4f} valid_acc={valid_acc:.3f}"
        )

        if valid_acc > best_valid_acc:
            best_valid_acc = valid_acc
            best_epoch = epoch
            torch.save(
                {"model_state": model.state_dict(), "classes": CLASSES},
                WEIGHTS_DIR / "pitch_classifier.pt",
            )

    print(f"\nbest validation accuracy: {best_valid_acc:.3f} (epoch {best_epoch})")
    print(f"saved to: {WEIGHTS_DIR / 'pitch_classifier.pt'}")

    checkpoint = torch.load(WEIGHTS_DIR / "pitch_classifier.pt", map_location=device, weights_only=True)
    model.load_state_dict(checkpoint["model_state"])
    test_loss, test_acc = run_epoch(model, test_loader, criterion, optimizer, device, train=False)
    print(f"test_loss={test_loss:.4f} test_acc={test_acc:.3f}  (best-checkpoint, held-out, never trained on)")

    # Per-class accuracy on the test set, since overall accuracy alone can
    # hide a model that's just always guessing the majority class.
    model.eval()
    class_correct = [0] * len(CLASSES)
    class_total = [0] * len(CLASSES)
    with torch.no_grad():
        for images, labels in test_loader:
            images, labels = images.to(device), labels.to(device)
            preds = model(images).argmax(1)
            for label, pred in zip(labels, preds):
                class_total[label.item()] += 1
                if label.item() == pred.item():
                    class_correct[label.item()] += 1
    print("\nper-class test accuracy:")
    for i, cls in enumerate(CLASSES):
        acc = class_correct[i] / class_total[i] if class_total[i] else float("nan")
        print(f"  {cls:18s} {class_correct[i]:3d}/{class_total[i]:3d}  ({acc:.3f})")


if __name__ == "__main__":
    main()
