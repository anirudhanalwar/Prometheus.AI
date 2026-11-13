# Commentary Storyteller — Dataset & Fine-Tuning Notes

Context for Agent 2 (Centre Patty / Cricket Storytelling SLM) from `research.md`'s burger
architecture. Covers the datasets evaluated for fine-tuning and the decisions made on how
to clean, combine, and train on them.

## Datasets evaluated (all currently sitting in `~/Downloads/pitch_classification/`, not yet in the repo)

1. **`archive (4).zip`** — Kaggle ball-by-ball (train/test/val CSVs). ~90k rows total. Test/ODI
   heavy (India/England/Sri Lanka). Clean-ish but ~9.6% rows have stray HTML tags, ~6% exact
   duplicate lines, severe class imbalance (dot balls ~54%, wickets ~2.7%, sixes ~1.8%).
2. **`train-00000-of-00001.parquet`** — **same underlying data as #1**, just pre-formatted into
   instruction/input/output SFT triples (91,679 rows) with a fixed system instruction. Do not
   use both #1 and #2 together — they're the same match data; using both duplicates everything.
   **Decision: use the parquet, not the raw CSV zip, as the base for this source.**
3. **`Cricket-Ball-By-Ball-Commentary-Datasets-main.zip`** — best source found. 155 full IPL
   2024 / T20 WC 2024 / Champions Trophy 2025 / Asia Cup 2025 matches, 40,332 balls, kept in
   true match/over order (unlike the others). Near-zero nulls/dupes/HTML. Much better class
   balance (wickets 5%, sixes 5.3%, fours 10.2%, dot ~38%) and more modern T20 style. Also
   carries momentum/stakes language ("This game has turned on its head", "Important wicket for
   RCB") not just ball mechanics. **Primary training corpus.**
4. **`archive (5).zip`** — `IPL_Match_Highlights_Commentary.csv`, IPL 2008–2020, 11,574 rows,
   201 matches, **highlights only** (48% fours, 23% sixes, 21% outs, only 1.5% dot balls). Not
   usable standalone — no "calm" baseline at all — but useful as a supplementary pool of
   high-emotion exemplars (highest stakes-language density of all four sources).

## Key finding: none of the 4 sources teach a pure "cinematic narrator" register

Measured stakes/narrative language (words like "crucial", "huge wicket", "momentum") vs.
technical ball-mechanics language (length, swing, shot type) across all sources:

| Source | technical % | stakes/narrative % |
|---|---|---|
| Kaggle/parquet | 44.2% | 0.3% |
| T20 Commentary zip | 50.9% | 0.4% |
| IPL Highlights | 36.6% | 3.1% |

All four are fundamentally technical ball-by-ball commentary with narrative drama layered on
top, not a standalone highlight-reel-voiceover style. Fine-tuning on this will produce a
"knowledgeable commentator who gets dramatic at big moments," not a jargon-free documentary
narrator. User said either style is acceptable.

## Critical risk identified: shot-type hallucination / mode collapse

None of the sources (nor Cricsheet-style structured data in general) record the actual shot
type (sweep, pull, cover drive, etc.) as a structured fact — it only ever exists as free text
written by a human watching the ball live. A model fine-tuned on this will necessarily invent
shot descriptions for every six/four, and if the training data happens to skew toward one shot
word for a given run value, the model can learn a spurious shortcut (e.g. "six → always say
swept") that reads as a confident, specific, and potentially wrong factual claim.

**Decision: generalize away from shot-type/bowling-variation specifics entirely, at two layers:**

1. **Data cleaning layer** — strip/replace shot-type and bowling-variation jargon (sweep, pull,
   cover drive, yorker, googly, inswinger, outswinger, etc.) in training targets with neutral
   phrasing ("sent it away for six" instead of "swept it for six") before fine-tuning. Removes
   the spurious pattern at the source.
2. **Decode-time safety net** — maintain a banned-word list for generation (e.g. HF
   `generate(bad_words_ids=...)`) covering the same jargon, so the fine-tuned model *cannot*
   emit these words even if its base pretrained knowledge tries to. This is the actual guarantee;
   data cleaning alone only reduces likelihood.

Drama/tone is preserved without asserting unverifiable specifics — "what a strike!", "he's gone
big!", "finds the gap and races away" carry emotion without claiming a specific mechanic.

## Agent 3 (fact verification) scoping decision

Agent 3 must be a **whitelist**, not a blacklist: only check runs, wickets, overs, player names,
and scores against the structured ledger (this already matches research.md's description). It
must never try to judge shot-type/line-length descriptive color as right or wrong — there is no
ground truth for that in any available data source, for cricket commentary in general. Trying to
"verify" embellishment would strip out the cinematic quality the project wants.

## Data pipeline plan (not yet built)

1. Unify sources #2, #3, #4 into one schema: `match_id, tournament, format, over, batting_team,
   bowling_team, batsman, bowler, runs, is_boundary, is_six, is_wicket, dismissal_type,
   commentary, source`.
2. Per-source cleanup: strip HTML (parquet ~5.3% of rows), drop nulls/exact-duplicate outputs,
   apply the jargon-generalization pass (see above) to all commentary text.
3. Balance classes without duplicating rows: downsample dot-ball-heavy buckets to ~3-4x the
   wicket count (not raw 10-20x ratio); use a weighted sampler (inverse-frequency, sqrt-scaled)
   at training time rather than physically duplicating text, to avoid memorizing repeated phrasing.
4. Enrich structured input with derivable-but-currently-absent context (innings phase, required
   run rate, partnership runs, batsman's running strike rate) so the model has more legitimate
   signal to vary tone by match situation, reducing blind invention.
5. **Open gap, not yet resolved**: none of the sources provide over-level or full-match-arc
   narrative (only ball-level). Two options discussed, no decision made yet:
   - Rule-based templated over-summaries (free, risks sounding robotic).
   - LLM-distilled over-summaries — feed each over's ball sequence to Cohere (the planned
     Agent 1 LLM) and have it write the over-summary as a training target. Higher quality,
     reuses planned infra, costs API calls across ~1,500+ overs.
6. Split train/val/test **by match_id**, not by row, to avoid leaking the same match's balls
   across splits.
7. Output format: instruction/input/output triples (matches the parquet's existing shape),
   compatible with HF `trl.SFTTrainer` + QLoRA as planned.

## Still open / not decided yet

- Over-summary generation approach (rule-based vs. LLM-distilled vs. defer to a later phase).
- Whether to actually start building the cleaning/merging pipeline script (pending this decision).
- Final target narration register (technically-grounded-with-drama vs. stripped documentary
  narrator) — user said either is fine, no strong preference stated.
