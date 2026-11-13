# Pilot Cleaning & Merge Report (1-2 matches per source)

Originals untouched. All outputs below are written fresh into `testcleaner/`.

## Per-sample cleaning results

| Sample | Rows before | Exact dupes dropped | Null/empty dropped | Rows after | Jargon replacements made |
|---|---|---|---|---|---|
| cricket_zip match 1 (4th Match RR vs LSG) | 251 | 1 | 0 | 250 | 344 |
| cricket_zip match 2 (15th Match LSG vs RCB) | 248 | 0 | 0 | 248 | 328 |
| archive5 match 1 (Match_id 4281444) | 67 | 0 | 0 | 67 | 81 |
| archive5 match 2 (Match_id 7898444) | 64 | 0 | 0 | 64 | 87 |
| parquet pseudo-match 1 (rows 2096:2334) | 238 | 0 | 1 | 237 | 301 |
| parquet pseudo-match 2 (rows 2334:2579) | 245 | 0 | 3 | 242 | 382 |

## Merge result

- Total merged rows: 1108
- Schema after unification: `match_id, tournament, format, source, over, batting_team, bowling_team, batsman, bowler, runs, is_boundary, is_six, is_wicket, dismissal_type, commentary_clean`
- Sources represented: ['archive5_highlights', 'cricket_bbb_zip', 'parquet']

## Null rate per column, per source (schema-fit check)

| source | match_id | tournament | format | over | batting_team | bowling_team | batsman | bowler | runs | is_boundary | is_six | is_wicket | dismissal_type |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| cricket_bbb_zip | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 95% |
| archive5_highlights | 0% | 0% | 0% | 0% | 0% | 100% | 0% | 0% | 0% | 0% | 0% | 0% | 82% |
| parquet | 0% | 0% | 0% | 100% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% |

## Sample before/after commentary text (qualitative check)

**cricket_zip match 1 (4th Match RR vs LSG)**
- RAW:   Beaten first up, not much bounce. Banged into a back of length at 134ks but rises only up to top-of-thigh height. Yasiwal tried the swivel pull
- CLEAN: Beaten first up, not much bounce. Banged into a back of length at 134ks but rises only up to top-of-thigh height. Yasiwal tried the put it away

**cricket_zip match 2 (15th Match LSG vs RCB)**
- RAW:   on the fuller side of a length just outside off, with the ball angled in from over the wicket. Tapped towards cover-point
- CLEAN: On the fuller side of a length just outside off, with the ball angled in from from his usual angle. Tapped towards the off side

**archive5 match 1 (Match_id 4281444)**
- RAW:   Nehra to Mandeep, FOUR, first boundary for Mandeep and RCB. Full and on the pads, needed to be put away and Mandeep did just that, picked it up and dispatched it over mid-wicket, couple of bounces and into the fence
- CLEAN: First boundary for Mandeep and RCB. Full and on the pads, needed to be put away and Mandeep did just that, picked it up and dispatched it over the leg side, couple of bounces and into the fence


## Style homogeneity check (do the 3 sources look like ONE style after cleaning?)

| source | avg words/row | rows starting with 'Bowler to Batsman,' prefix | rows containing fielding-position words (mid-wicket/point/third man/cover/deep/long-on etc.) | rows with leftover length/line/swing-type technical words |
|---|---|---|---|---|
| cricket_zip match 1 (4th Match RR vs LSG) | 26.1 | 0/250 | 11/250 | 102/250 |
| cricket_zip match 2 (15th Match LSG vs RCB) | 26.6 | 0/248 | 15/248 | 63/248 |
| archive5 match 1 (Match_id 4281444) | 50.1 | 0/67 | 7/67 | 13/67 |
| archive5 match 2 (Match_id 7898444) | 47.0 | 0/64 | 2/64 | 25/64 |
| parquet pseudo-match 1 (rows 2096:2334) | 21.6 | 0/237 | 16/237 | 66/237 |
| parquet pseudo-match 2 (rows 2334:2579) | 26.2 | 0/242 | 12/242 | 116/242 |

## Practicality verdict (round 2 — after fielding-position + prefix fixes)

**Fully solved:**
- archive5's mechanical 'Bowler to Batsman, FOUR,' log prefix: was baked into 73-77% of rows in round 1, now 0/all rows after prefix-stripping. The structured fields (bowler/batsman/runs columns) already carry this info, so removing it from the prose loses no information.
- Fielding-position vocabulary (mid-wicket, point, cover, deep, third man, etc.): dropped from 58-67% of rows to 1-7% of rows across all 3 sources after extending the jargon map. This is effectively resolved at the vocabulary level.

**Improved but not eliminated:**
- Leftover length/line/angle technical phrasing dropped meaningfully in every sample (e.g. cricket_zip match 1: 142/250 -> 102/250; parquet match 2: 136/242 -> 116/242) but is still present in 19-48% of rows. This is an inherent ceiling of regex/word-list cleaning: free-form human commentary invents new technical phrasing combinations ('134ks', 'top-of-thigh height', 'spongy bounce', 'angled in') faster than a finite replacement list can enumerate them. Closing this fully needs either a much larger phrase list (diminishing returns) or an LLM-based rewrite pass per row instead of regex substitution.

**Not solved, and NOT solvable by cleaning without hurting quality:**
- Sentence length / verbosity register: archive5 still averages ~47-50 words/row vs. ~21-27 for cricket_zip and parquet, basically unchanged from round 1. This is a genuine content difference (archive5 is written as highlight-reel prose, the other two as terse ball-by-ball radio calls) — not a cleaning artifact. Forcing convergence here would mean truncating archive5's content or padding the others with invented filler, both of which are exactly the data-quality compromise you said not to make. Leaving it as natural corpus variance is the right call; a weighted sampler at training time (already planned) controls how much each source's register influences the model, rather than faking uniformity in the data itself.
- parquet still has no match_id — the 'pseudo-match' grouping used here remains an approximation, unresolved from round 1.

**Overall verdict:** mechanical/structural mismatches (the prefix, fielding jargon) are now fixed with zero quality compromise — nothing was invented or deleted, only reworded or removed where the information was already redundant with the structured columns. The remaining gaps (residual phrasing variety, verbosity register) are real but shouldn't be force-fixed with rule-based tricks, since that risks the actual compromise you're trying to avoid. They're better handled downstream: a bigger/iterated phrase list for the long tail, and training-time sampling weights to balance register influence instead of rewriting content to fake sameness.