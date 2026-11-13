# Prometheus.AI

A cricket app for viewers and local-league players, built around two trained ML assets:

1. **Commentary & Scorecard Generator** — paste human-written ball-by-ball text for a match and
   get back a full scorecard plus AI-generated ball-by-ball commentary, produced by a fine-tuned
   SLM (Qwen2.5-1.5B-Instruct + LoRA). Shareable to the social feed.
2. **Pitch Classifier** — upload a pitch photo and get CNN/YOLOv8-based insights on how the
   pitch is likely to play.
3. **Community & Social Feed** — profiles, a cricket-focused social feed, and invite-based
   communities with real-time chat. Tag `@Prometheus` anywhere (feed or community chat) and the
   AI responds in-thread.

See `plan.md` for the full architecture and build checklist.

## Repo layout

Exactly 4 top-level folders — every doc/dataset/plan lives inside whichever one it's actually
about, nothing floats at the top level except this README and `plan.md`.

- `frontend/` — React + Vite app (Firebase auth, all pages/components).
- `backend/` — FastAPI app: routing, squad/photo-matching logic, and the agents code
  (`@Prometheus` tagging, etc.) as it gets built.
- `engines/` — the ML code we've written, as standalone units the backend calls into:
  - `engines/pitch-classification/` — the YOLOv8 pitch detector + MobileNetV3 pitch classifier
    (inference code + training scripts + `plan.md`).
  - `engines/slm-commentary/` — the ball-by-ball commentary SLM (Qwen2.5-1.5B-Instruct + LoRA):
    `finetune_qwen_lora.py` (the actual training script), `training_run_results.md` (what the
    real run on Kaggle produced), `inputformat.md` (the exact input contract this model needs),
    `research.md` (the broader multi-agent storytelling architecture this engine is part of).
- `datas/` — every dataset, split by what it feeds:
  - `pitch-classification-dataset/` — training images, weights, and training-run output for
    the pitch engine.
  - `commentary-dataset/` — the cleaned/validated ball-by-ball commentary dataset
    (`testcleaner/` pilot output, plus `refined-architecture-for-cleanup.md` and
    `commentary-storyteller-notes.md` documenting how it was built).
  - `agents-dataset/` — raw ball-by-ball match data (`IPL.csv`) and a legacy pitch-report
    collection, both potential fuel for future agent tools.
  - `player-reference-dataset/` — player-photo and squad reference CSVs used by the backend.