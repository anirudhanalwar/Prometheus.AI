# Altered Plan — Cricket Coach Analysis Pipeline

## Context / Why "Altered"
Original idea was: fine-tune an LLM on bulk cricket data to make it "more efficient" at analysis in general, plus a separate RAG for player analysis. After analysis, that idea was reframed because:
- Fine-tuning is good at teaching **style/voice**, not **facts**. Injecting facts (venue stats, player records) into model weights via a small dataset risks overfitting/hallucination and can't be updated without retraining.
- Facts should live in **RAG** (retrieval), which is accurate, cheap to update, and doesn't require training at all.
- Fine-tuning should be reserved for a narrow, well-suited task: giving the output a consistent **cricket coach tone**.

## Hardware Constraint
- MacBook, Apple M5 Pro chip, 16GB unified memory (macOS).
- Full fine-tuning or pretraining a model from scratch: not feasible on this hardware regardless of chip speed (memory ceiling, not compute).
- LoRA / QLoRA fine-tuning of a **small local model (1B–3B params)**: feasible and the right scope for this hardware.
- RAG (embeddings + vector store + inference on a quantized local model): comfortably feasible, lightweight on this machine.

## System Overview
Two separate concerns, kept clean and independent:
1. **Venue/player fact analysis pipeline** → produces a full match report (PDF).
2. **Per-report RAG chatbot** ("right side agent") → answers follow-up questions scoped only to that specific report.

Two models total in the whole system:
- **Cohere API** (cloud, never trained) — used only for its existing capability via API calls.
- **One local fine-tuned model** (1–3B, LoRA, trained on-device via MLX-LM on Apple Silicon) — the only model that is ever trained.

## Report Generation Pipeline ("burger" architecture)
Sequential pipeline, run as an **async job** (not live chat — user waits for the full report, not a real-time turn):

1. **Bottom bun — Cohere (generate):** Produces the full match analysis using structured facts (ball-by-ball data, venue stats, player-at-venue stats pulled from Cricsheet-derived data + RAG). Plain, fact-dense, accurate but not "coach voiced."
2. **Patty — Local fine-tuned model (restyle):** Takes Cohere's plain analysis and rewrites it in cricket-coach tone. Instructed (and trained) to preserve every number/name/score exactly — only tone, structure, and phrasing change.
3. **Top bun — Cohere (fact-check & fix):** Compares the coach-toned rewrite against the original fact-accurate text. Fixes only factual deviations introduced during restyling, without altering the tone. Reuses Cohere rather than training a third model, since fact-verification needs strong reasoning and Cohere already holds the ground-truth text from step 1.

Guardrails for step 3:
- Run a **cheap deterministic check first** (regex/NER diff of numbers, names, scores between step 1 and step 2 output). Only invoke the Cohere fact-check LLM call if a mismatch is actually flagged — saves cost/latency, and gives the LLM precise mismatches to fix instead of blind re-scanning.
- One correction pass only — no iterative refinement loops.
- LLM-as-verifier is not a 100% guarantee; the deterministic pre-check is the real safety net.

Output of the pipeline: a full match "simulational analysis" report, rendered as a PDF.

## Right-Side RAG Chatbot (per-report agent)
- Simple RAG chatbot shown alongside the finished report, for clarifying/doubtful questions.
- **Scope:** restricted to that specific report — indexed on (a) the report's text chunks and (b) the underlying structured match data/stats that fed into generating it. Not the broader player-analysis RAG, not general cricket knowledge.
- **Guardrail:** explicit system prompt to refuse/redirect questions outside the retrieved context — must not fall back on general pretrained cricket knowledge and break the "grounded only in this report" guarantee.
- **Model:** reuses the same local fine-tuned coach model (not a third model) — keeps voice consistent between the report and the follow-up chat, and fits easily in the hardware budget since per-session context is small (one report's data, not a large corpus).
- **Scaling note:** as reports accumulate, use one vector store with a `report_id` metadata filter rather than a separate index per report.

## Separate: Player Analysis RAG
- Kept as its own distinct knowledge base/index, separate from the per-report chatbot and separate from the venue-specific data used in report generation. Clean separation as originally intended.

## Fine-Tuning Data Pipeline (for the local coach model)
The constraint "how do I get all the data of how a coach speaks" was reframed: bulk raw coach speech isn't the right fuel, since the task is **style-transfer** (plain fact text → coach-toned text, same facts), which needs **paired** training examples, not unpaired raw text.

Steps to build the training set:
1. **Voice anchor:** Curate a small set (20–50) of real coach-voice reference examples (press conference transcripts, commentary/coaching show snippets). Distill these into a written **style guide** (typical openers, vocabulary, how risk/technique is framed, tone/pacing) rather than just keeping raw quotes. Keep 5–10 of the best raw quotes as few-shot examples too.
2. **Generate plain analysis inputs:** Pull varied plain, fact-dense match-analysis paragraphs from real stats/RAG data across different match shapes (close chases, collapses, dominant bowling spells, etc.) — variety matters more than volume.
3. **Generate coach-toned targets:** For each plain input, call Cohere with the plain text + style guide + few-shot anchor examples + explicit instruction to preserve every fact exactly and change only tone/phrasing. This produces the paired target/label text.
4. **Filter the synthetic pairs:** Run the same deterministic fact-check used in production on every generated pair; discard/regenerate any pair where the synthetic rewrite itself drifted facts. Skipping this step poisons the fine-tune with the exact failure mode being prevented.
5. **Format and split:** Structure surviving pairs as instruction records (instruction / plain input / coach-toned output), stored as JSONL. Hold out ~10% as validation.

## Fine-Tuning Execution (local, on-device)
- **Base model:** small open instruction-tuned model — Llama-3.2-3B-Instruct, Qwen2.5-3B-Instruct, or Phi-3.5-mini.
- **Method:** LoRA (or 4-bit QLoRA) — freezes the base model, trains only small low-rank adapter matrices. This is what makes it fit in 16GB unified memory; full fine-tuning of even a 3B model would not.
- **Tooling:** MLX-LM (Apple Silicon-native), which has a built-in LoRA fine-tuning command ingesting the JSONL dataset against the frozen base model, checkpointing adapter weights.
- **Scale:** hundreds to low-thousands of pairs is enough; training time is minutes to a couple hours on the M5 Pro, not multi-day.
- **Evaluation:** on held-out validation pairs, check (a) fact-check pass rate (numbers/names preserved) and (b) tone adherence (manual spot-check or Cohere-scored against the style guide). Iterate on data if either check fails — more fact-preservation emphasis in Step 3 of data generation if facts drift; stronger/more varied anchor examples if tone is weak.
- **Deployment:** the LoRA adapter is a small delta loaded on top of the frozen base model at inference time — this is the "patty" step in the report pipeline, and also powers the right-side RAG chatbot.

## Future Flywheel (not yet built)
Once live, real usage logs (good coach-toned outputs, user corrections) can become additional/better fine-tuning data for future adapter versions, rather than relying solely on the initial synthetic dataset.
