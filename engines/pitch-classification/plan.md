# Pitch classifier — fixing the spin_friendly imbalance

## Context

`datas/pitch-classification-dataset/weights/pitch_classifier.pt` is a MobileNetV3-Small (frozen
backbone, fine-tuned linear head) trained on
`datas/pitch-classification-dataset/data/pitch_classification_clean/` to predict one of 4
classes from a pitch photo: `batting_friendly`, `bowling_friendly`, `seam_friendly`,
`spin_friendly`.

It's wired into the backend (`engines/pitch-classification/pitch_model.py` → `POST
/api/pitch-analysis` in `backend/main.py`, used by `frontend/src/prometheus/Prometheus.jsx`) and
the Cohere LLM approach that was tried first has been removed — this is the real model now,
giving its own raw prediction (class + confidence + per-class probabilities), no LLM text.

## Diagnosed problem

Tested directly (`scripts/predict.py`, plus a full
held-out-test-set eval) against:
- The model's own test set (close-up pitch-surface photos, in-distribution):
  56–100% per-class accuracy, predictions spread across all 4 classes —
  not broken.
- Real uploaded photos (wide broadcast shots — players/umpire in frame,
  pitch small and far away) and synthetic solid-color controls: collapses
  to predicting `spin_friendly` almost every time, 63–90% confidence.

Root cause: `train.py` weights the training loss by raw inverse class
frequency (`total / count`). Current train-split counts:

| class | train count | current weight (`total/count`) |
|---|---|---|
| bowling_friendly | 505 | 3.05 |
| batting_friendly | 443 | 3.47 |
| seam_friendly | 395 | 3.90 |
| spin_friendly | **196** | **7.85** |

spin_friendly's weight is 2.58x the lowest class — misclassifying it costs
the model far more loss than any other class, so on ambiguous/
out-of-distribution inputs the model is biased toward guessing it as a
"safe default." This explains the in-distribution/out-of-distribution
split in the test results above.

## Fix — two changes, combined

### 1. Fold spin_friendly's valid+test images into its train split

Exact current counts:

| split | spin_friendly count |
|---|---|
| train | 196 |
| valid | 49 |
| test | 25 |
| **merged into train** | **270** (+38%) |

Only spin_friendly moves — leave batting/bowling/seam's train/valid/test
splits exactly as they are now.

**Before moving the files:** manually set aside ~8-10 spin_friendly images
from valid/test into a separate folder outside the dataset (e.g.
`../../datas/pitch-classification-dataset/data/spin_manual_holdout/`) — not used for training,
just kept so there's still *some* sanity check for this class after
retraining, since the formal test split for it will be gone.

Then move the rest of spin_friendly's valid/ and test/ images into
spin_friendly's train/ folder.

New train counts after the merge: batting 443, bowling 505, seam 395,
spin **270**. New total = 1613.

### 2. Soften the class-weight formula in `train.py`

Current (line ~78 area):

```python
class_weights = torch.tensor([total / c for c in counts], dtype=torch.float32)
```

Change to:

```python
class_weights = torch.tensor([(total / c) ** 0.5 for c in counts], dtype=torch.float32)
```

Combined effect (merge + sqrt) on the weight ratio:

| class | weight now | after merge only | after merge + sqrt |
|---|---|---|---|
| bowling_friendly | 3.05 | 3.19 | 1.79 |
| batting_friendly | 3.47 | 3.64 | 1.91 |
| seam_friendly | 3.90 | 4.08 | 2.02 |
| spin_friendly | 7.85 | 5.97 | **2.44** |

Ratio spin/lowest drops from 2.58x → ~1.36x.

### 3. Also worth doing while touching `train.py`

Select the "best" checkpoint by macro/balanced validation accuracy instead
of raw overall `valid_acc` — right now a model that's quietly biased toward
the heavily-weighted class can still win on overall accuracy. (Not yet
scoped in detail — decide exact implementation when doing this step.)

## After retraining

- `train.py`'s automated test-set report will show spin_friendly as
  undefined (no held-out examples for it anymore) — expected, not a bug.
- Manually check the held-aside spin images (step 1) plus real match
  photos you test with directly, by eye.
- Report new per-class accuracy for the other 3 classes, and spot-check
  spin qualitatively.

## Not in scope here (separate, bigger problem)

The out-of-distribution issue — wide match-broadcast photos vs. the
close-up pitch-surface photos this model is trained on — is a different
gap from the class imbalance above. More data of any of the 4 existing
classes won't fix it. If it's worth tackling later: a 5th "not a pitch
close-up" class trained on negative examples (the wide match screenshots,
plus the already-flagged-unusable thumbnails in `backend/data1/images/
scraped_unusable_thumbnails/`).

## Status

Nothing in this plan has been implemented yet — this file was written to
hand off to a fresh conversation. No files moved, no retraining run.
