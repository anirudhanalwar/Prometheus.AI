# Fine-tuning run results — `cricket-commentator` (Qwen2.5-1.5B + LoRA)

Actual result of running `finetune_qwen_lora.py` on Kaggle, 2026-11-02, single T4.
See `../../datas/commentary-dataset/` for how the input dataset was built, and
`inputformat.md` for the exact input contract the resulting model needs.

## Setup

- Base model: `unsloth/Qwen2.5-1.5B-Instruct-bnb-4bit`, 4-bit QLoRA.
- LoRA: rank 16, alpha 16, target modules = all attention + MLP projections.
  18,464,768 trainable params — 1.18% of the 1.56B base.
- Data: 66,479 train / 7,432 val / 8,419 test rows.
- 2 epochs, batch size 8 x grad-accum 2 (effective 16), cosine LR schedule, 2e-4 peak LR.
- `completion_only_loss=True` — loss computed only on the assistant's commentary tokens,
  not the repeated boilerplate system/input prompt.

## Outcome

- 8,310 steps, ~7h07m wall time on one T4.
- Training loss: 0.6834 (step 300) → 0.4314 (step 8,310).
- Eval loss: 0.6682 (step 300) → 0.4916 (step 8,310), monotonically decreasing — no
  overfitting signal within 2 epochs.
- Final `train_loss`: 0.5354 (mean over the full run).
- Adapter saved as `lora_adapter/` (LoRA weights only, a few tens of MB — not the merged
  base model).

## Grounding check (does it actually use the names it's given?)

Measured by swapping the batsman name across otherwise-identical inputs and checking
whether the generated commentary mentions the given name (vs. a frequent training name
like Kohli) — same methodology used to measure the raw dataset's own rate (~38% of rows
named the batsman at all).

**Result: 23.5% name-grounding match rate on a 200-row held-out sample — below the ~38%
target.** No case of a *different*, specific player being named instead (the failure mode
is omission — pronouns instead of the name — not hallucinated substitution), consistent
with the ~26–31% batsman / ~10–18% bowler reference rates noted in `inputformat.md`. This
is a known, measured limitation of this adapter, not a hidden one: the model under-uses
given names more often than the raw data does, but doesn't invent wrong ones.
