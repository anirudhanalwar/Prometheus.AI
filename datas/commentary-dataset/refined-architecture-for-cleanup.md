# Refined Data Cleaning Architecture — Commentary Storyteller SLM

Reusable reference for running the cleaning/merge pipeline on the **full** datasets
(not just the 1-2 match pilot sample validated in `testcleaner/`). Supersedes the
draft pipeline sketch in `commentary-storyteller-notes.md` — this is the version
actually built and validated.

## 1. Final dataset decision

| Source | Role | Why |
|---|---|---|
| `archive (4).zip` | **Excluded** | Same underlying match data as the parquet, just unformatted. Using both duplicates every row. |
| `train-00000-of-00001.parquet` | Volume source | ~90k rows, Test/ODI-heavy, broadest variety of match situations. Needs full cleaning (HTML, dedup, balancing). |
| `Cricket-Ball-By-Ball-Commentary-Datasets-main.zip` | Primary backbone | 40,332 balls, true match/over order preserved, near-zero nulls/dupes/HTML, best natural class balance. |
| `archive (5).zip` (`IPL_Match_Highlights_Commentary.csv`) | **Real training contributor for the cinematic/animated register** — not just a booster | Highlights-only, high-drama phrasing is exactly the "animatic cinematic" voice wanted. Must be proportion-controlled (see §6) since it has almost no calm/dot-ball baseline (1.5%) — fed in undiluted it teaches the model to be dramatic about *every* ball. |

## 2. Per-source raw schema (confirmed by direct inspection)

- **cricket_zip** (one `.xlsx` per match): `matchID, matchNo, match, homeTeam, currentInning, inningID, over, runningOver, runs, batsmanRuns, batsmanBall, bowlerRuns, shortText, batsmanPlayerID, batsmanName, bowlerPlayerID, bowlerName, isBoundary, isWide, isNoBall, isLegBye, isBye, isWicket, isBowlerWicket, wicketText, wktBatsmanName, wktBowlerName, wktBatsmanRuns, wktbatsmanBalls, commentary`.
  **Full-scale gotcha (found during full-ingestion audit, invisible at 1-2-match pilot scale):** the zip ships 155 genuine per-match files (40,332 rows total — this is where the "40,332 balls" figure comes from) **plus 4 tournament-level rollup files** — `IPL24_All_Matches_Dataset.xlsx`, `T20_WC_24_All_Matches_Dataset.xlsx`, `ICC_CT_25_All_Matches_Dataset.xlsx`, `ICC_AC_25_All_Matches_Dataset.xlsx` — that re-cover the *exact same 155 matchIDs* at a different, finer commentary-line granularity (91,641 rows for the same matches, confirmed by `matchID` overlap and identical opening commentary text). These are not byte-identical rows (so Layer 3's exact-text dedup won't fully catch them), just heavily overlapping content on the same deliveries. **Layer 0 must explicitly exclude the 4 rollup files** (glob pattern: skip any filename ending in `_All_Matches_Dataset.xlsx`) and ingest only the 155 per-match files, or `cricket_zip` silently balloons ~3.3x with duplicated-but-not-deduplicatable match coverage.
  `tournament` and `format` are not raw columns — derive `tournament` from the parent folder name (e.g. `"IPL 2024 Commentary Datasets"` → `"IPL 2024"`) and `format` from a small folder→format map (IPL → T20 league, Asia Cup/T20 WC/Champions Trophy → international T20I/ODI per tournament).
- **archive5** (`IPL_Match_Highlights_Commentary.csv`): `Match_id, Team, Over_num, Commentary, batsman ("Bowler to Batsman"), score (NO RUN/ONE/.../FOUR/SIX/OUT/WIDE)`. Confirmed class skew: FOUR 5548, SIX 2679, OUT 2419, ONE 557, NO RUN 175 (1.5%), TWO 158, WIDE 17, THREE 17, FIVE 4 — matches the "almost no calm baseline" claim in §1.
  **Previously-missed fix:** the same zip also ships `IPL_SCHEDULE_2008_2020.csv` (`Match_id, IPL_year, Match_Info, Match_Date, Match_Team ("TEAM A vs TEAM B"), Match_Result, Match_Cricbuzz_URL, Stadium, Location, Highlights_available`), joinable on `Match_id`. The pilot's null-rate table showed `bowling_team` at 100% null for this source and the doc accepted that as a gap — it isn't one. Layer 0 for archive5 must join this schedule file on `Match_id` to resolve `bowling_team` (the team in `Match_Team` that isn't the batting team) instead of leaving it null, and can also pull a canonical `IPL_year`/stadium from it.
- **parquet**: only 3 columns — `instruction, input, output`. All structured facts (teams, bowler, batsman, runs, dismissal) are packed as text inside `input` via a fixed template: `"play type description is X batting team is Y bowling team is Z total runs on delivery is N bowler name is A batsman name is B over runs is C dismissal is D dismissal type is E dismissal text is F innings wickets is G"`. **No match_id field exists at all** — this is a real, unresolved gap (see §7). **Also no over-number field at all** (not just a match_id approximation gap): the template's "over runs" is cumulative runs scored so far in the current over, not an over index — there is nothing in parquet's raw text to regex out an `over` value from. This is a second, separate accepted limitation alongside match_id (see §6/§7): the unified schema's `over` column is structurally unobtainable for parquet, not just approximate.

## 3. Unified target schema

```
match_id, tournament, format, source, over, batting_team, bowling_team,
batsman, bowler, runs, is_boundary, is_six, is_wicket, dismissal_type,
commentary_clean
```

## 4. Cleaning pipeline — layers, in order

**Layer 0 — Per-source structural parsing into the unified schema**
- cricket_zip: first filter the file list to exclude the 4 `*_All_Matches_Dataset.xlsx` rollups (see §2); direct column rename on the remaining 155 per-match files; `bowling_team` derived from the `match` field minus `batting_team`; `tournament`/`format` derived from parent folder name via the folder→format map.
- archive5: `batsman` field split on `" to "` into `bowler`/`batsman`; `score` word mapped to numeric `runs` via a fixed dict (`FOUR→4, SIX→6, OUT→0, ...`); `is_wicket = score == "OUT"`; join `IPL_SCHEDULE_2008_2020.csv` on `Match_id` to resolve `bowling_team` (and canonical year/stadium) instead of leaving it null.
- parquet: regex-parsed out of the `input` string (pattern above) into real columns; `over` is left null for every row (structurally absent in the source, not a parsing failure — see §2/§6).

**Layer 1 — HTML strip**
Regex `<[^>]+>` removed from all commentary text (parquet carries ~5.3% HTML-contaminated rows per earlier audit).

**Layer 2 — Null/empty drop**
Drop rows with null or empty-after-strip commentary text.

**Layer 3 — Exact-duplicate drop**
Drop rows with identical commentary text, within each source (cross-source dedup also checked at merge time — none found between these 3 sources).

**Layer 4 — Mechanical-prefix strip (archive5-specific, but applied generically)**
Regex strips a leading `"<Bowler> to <Batsman>, <SCOREWORD>,"` log-style prefix before the free-text commentary begins. Safe to remove because that info already lives in the structured `bowler`/`batsman`/`runs` columns — removing it from the prose is not a quality loss.
```
ANNOUNCER_PREFIX_RE = r"^\s*\S.*? to \S.*?,\s*(?:FOUR|SIX|OUT|WIDE|NO RUN|ONE|TWO|THREE|FIVE)\s*,?\s*"
```
Result: prefix presence went from 73-77% of archive5 rows to 0%.

**Layer 5 — Shot-type / bowling-variation jargon generalization**
Neutralizes language that risks shot-type hallucination (no source records true shot type as structured fact — it's always free text, so a model can learn spurious shortcuts like "six → always say swept").
```
cover drive(s/d) -> "sent it away"          drove -> "sent it away"          driven -> "sent away"
swept -> "worked away"                      sweep(s/ing) -> "working it away"
reverse sweep -> "an improvised shot away"  paddle(d) -> "worked away fine"
pulled/pull shot -> "put away"              hook(ed) -> "put away high"
flick(ed) -> "worked away"                  lofted/slog(ged) -> "went big"
glance(d) -> "guided fine"                  cut shot -> "guided away"
square cut -> "guided away square"          late cut -> "guided away late"
yorker -> "a full-length delivery"          googly/doosra -> "a turning delivery"
inswinger/outswinger -> "a moving delivery" swing(ing) -> "movement"
bouncer -> "a rising delivery"              full toss -> "a high full delivery"
slower ball/off-cutter/leg-cutter -> "a change of pace"
swivel pull -> "put it away"
```

**Layer 6 — Fielding-position generalization (new; closes round-1 gap)**
```
deep mid-wicket/mid-on/mid-off/cover/point/square leg/fine leg/extra cover -> "out near the boundary"
mid-wicket/mid-on -> "the leg side"         long-on/long-off -> "down the ground"
mid-off/cover-point/extra cover/backward point/short point/cover -> "the off side"
third man -> "the off side, behind the wicket"
fine leg -> "the leg side, behind the wicket"    square leg -> "the leg side"
gully -> "the off side, close in"                slip(s) -> "close behind the batter"
deep -> "out near the boundary"
```
Result: fielding-jargon row presence went from 58-67% to 1-7% across all 3 sources.

**Layer 7 — Length/line/angle generalization (new; closes round-1 gap, partially)**
```
back of a length/short of a length -> "a testing length"
full-length -> "a fuller ball"              length ball -> "a well-pitched ball"
over the wicket -> "from his usual angle"   around the wicket -> "from a different angle"
back foot -> "staying back"                 front foot -> "stepping forward"
```
Result: reduced leftover-technical-phrase rows in every sample (e.g. 142/250 → 102/250), but **does not fully close the gap** — residual 19-48% of rows still carry free-form technical description (e.g. "134ks", "spongy bounce", "top-of-thigh height") that no finite word list fully enumerates. Documented as an accepted limitation, not re-attempted via more regex (diminishing returns) — see §7.

**Layer 8 — Cross-source dedup**
After unification, re-check for duplicate commentary text across sources (guards against the same real match appearing in more than one source).

**Layer 9 — Class balancing (no row duplication)**
Compute dot/four/six/wicket frequencies. Downsample dot-ball-heavy rows to ~3-4x the wicket count. Use a weighted inverse-frequency, sqrt-scaled sampler **at training time**, not by physically copying rows (avoids memorized repeated phrasing).

**Layer 10 — archive5 proportion control (new, see §6)**
archive5 enters the weighted sampler at a controlled, boosted-for-boundaries/throttled-for-dot-balls ratio — full volume for fours/sixes/wickets (its real strength), heavily downweighted for the (rare, highlights-only) dot-ball rows it has, so it teaches "go cinematic when it's actually a big moment" rather than "always be cinematic."

**Layer 11 — Train/val/test split by `match_id`**
Group-split at the match level (80/10/10), never by row. **Blocked for the parquet source** until §7 is resolved.

**Layer 12 — Output formatting**
Final instruction/input/output triples per row (matches the parquet's existing shape), written to `.jsonl`/`.parquet` per split for `trl.SFTTrainer` + QLoRA.

**Layer 13 — Decode-time safety net (not a data-cleaning layer, but required alongside it)**
Maintain the same jargon word list from Layers 5-7 as a `bad_words_ids` ban at generation time. This is the actual hallucination guarantee — training-data cleaning only reduces likelihood, it can't eliminate it (per the residual gap in Layer 7).

## 5. Validation methodology (how to confirm the pipeline worked, at any scale)

Run these checks on the output of Layer 12, per source and on the merged set:
1. **Before/after text sampling** — manually read a handful of raw vs. cleaned rows per source.
2. **Null-rate-per-column-per-source table** — confirms schema-fit without assuming every field is always populated.
3. **Style homogeneity check** — avg words/row, % rows matching the announcer-prefix pattern, % rows containing fielding-position words, % rows containing leftover length/line words. This is the real signal for "do the sources sound like one narrator" and should be re-run after every change to the jargon maps.

## 6. Known residual limitations (not fixed, by design)

- **Leftover technical-phrase long tail (19-48% of rows)**: inherent ceiling of regex/word-list cleaning against free-form prose. Mitigated, not solved, by Layer 13's decode-time ban list.
- **Verbosity/register variance** (archive5 ~47-50 words/row vs ~21-27 for the other two): genuine content difference, not a cleaning artifact. **Deliberately not forced to converge** — truncating or padding would be the data-quality compromise explicitly ruled out. Handled via Layer 10's sampling weights instead, and is arguably a desirable property (model learns to vary length by match stakes).
- **parquet has no match_id**: the pilot used contiguous same-team-pair row blocks as a pseudo-match boundary, which is not reliable at full scale (same two teams can appear across many real matches). **Must be resolved before Layer 11 can run on the parquet source** — options: (a) treat parquet as match-agnostic and accept row-level (not match-level) splitting for this source only, with a clear note that it has weaker leak protection than the other two sources, or (b) drop parquet from the val/test sets entirely and use it only in train. Not yet decided.
- **parquet has no `over` field at all** (confirmed by direct inspection of the raw `input` template — see §2): unlike match_id, there is no pseudo-signal to approximate this with. `over` is left null for every parquet row in the unified schema. **Decision for Layer 12:** drop `over` from the final instruction/input/output text template entirely (rather than including it only for 2 of 3 sources), so the model doesn't learn "over number present" as a spurious source-identity signal. `over` stays in the intermediate unified table (useful for grouping/ordering within cricket_zip and archive5) but is not surfaced in the text fed to the model.

## 7. Validated on

1-2 real matches per source (`testcleaner/` in this repo), originals untouched. Confirmed: schema unification works mechanically with zero crashes; Layers 4-6 measurably closed the structural/vocabulary gaps found in round 1; Layer 7 improved but did not eliminate the technical-phrase tail; verbosity variance is unaffected by any of the above (expected, per §6).

## 8. Full-scale run (2026-11-02) — bugs found that the pilot couldn't surface

Ran the complete engine (`build_dataset.py`) over all 3 full raw files, originals untouched, output in `cleaned_full/`. Two real defects only became visible at full scale, both fixed before accepting the output:

1. **parquet is actually two different `input` formats, not one.** ~45% of its 91,679 rows (41,496) don't follow the "play type description is..." template at all — `input` is a bare outcome tag instead (`"FOUR runs"`, `"1 run"`, `"OUT"`, `"1 wide"`, `"(no ball) SIX runs"`, 61 distinct variants total). The `output` commentary text is fine for these rows; only `input` is sparse. The regex correctly returned null for team/player fields on these rows, but the initial `runs` fallback (`fillna(0)`) was silently mislabeling fours/sixes/wickets as dot balls. Fixed with a small second parser (`parse_bare_outcome`) that recovers `runs`/`is_wicket` from the bare tag and leaves team/player/dismissal fields honestly null (not fabricated) for these rows. This also means §2's "no match_id" and §6's new "no over field" gaps for parquet are joined by a third, worse one: **batting_team/bowling_team/batsman/bowler/dismissal_type are null for ~49% of parquet rows**, not just approximated — accept as a fourth documented limitation.
2. **Layer 7's `"back foot"/"front foot"` mapping produces nonsense in the dominant real phrasing.** The doc's verb-clause replacement (`"back foot" → "staying back"`) only reads correctly when the phrase is used as a standalone clause. The far more common real form, `"off the back foot"`, became `"off the staying back"` — grammatically broken. Fixed by matching the prepositional form first (`"off (the/his/her) back/front foot"` → `"off the back/front leg"`) before falling back to the verb-clause mapping for the remaining cases.

Also confirmed at full scale (not bugs, just resolved unknowns): the `cricket_zip` rollup-file exclusion (§2/§4 fix) works as intended — 155 per-match files, 40,332 rows, matches the original "40,332 balls" figure exactly once the 4 tournament-rollup files are excluded. The archive5↔schedule join resolves `bowling_team` for all archive5 rows (0% null, down from 100%).

**Final output:** 118,089 rows after Layer 8 cross-source dedup + Layer 9 dot-ball downsampling (cricket_zip 34,502 / parquet 72,435 / archive5 11,152) → 95,209 train / 11,015 val / 11,865 test, written as `train.jsonl` / `val.jsonl` / `test.jsonl` plus `full_merged.parquet`, `jargon_ban_wordlist.json` (Layer 13), and `full_scale_report.md` (Section 5 checks, re-run at full scale).
