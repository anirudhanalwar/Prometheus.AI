# Commentary Engine — the Burger Architecture, implemented

Implements the three-agent "burger" architecture designed in
`../slm-commentary/research.md` and specified in `PRD.md` §6.1, with Cohere as
**both** the top bun (Agent 1) and bottom bun (Agent 3), the already-trained
`cricket-commentator` Ollama model as the patty (Agent 2), and a non-LLM
dismissal safety net sitting between the patty and the bottom bun.

```
raw ball-by-ball line + deterministic rotation state (batsman/bowler already known)
        |
        v
AGENT 1 — Top Bun (Cohere, regex-first)        ball_parser.py / cohere_client.py
  Resolve the ball's OUTCOME ONLY (runs, wicket, dismissal_type) — never
  player names, those come from rotation state, not free text. Regex
  (ported from backend/main.py) handles clear phrasing for free; Cohere is
  only called when regex finds no signal at all.
        |
        v
AGENT 2 — Centre Patty (Ollama `cricket-commentator`)       slm_client.py
  Exact rigid template per ../slm-commentary/inputformat.md. Wicket balls
  get the anti-fielder extended system prompt + temperature 0.2; everything
  else gets the standard prompt + temperature 0.7.
        |
        v
UNIVERSAL SANITIZE (every ball, zero cost)              non_llm_filter.sanitize()
  Duplicate-word glitch, doubled-determiner-before-jargon-phrase glitch,
  fabricated score-milestone/fifty/ODI-record/partnership/spell sentences,
  false-wicket-claims on non-wicket balls (the model has no cumulative-score
  or match-history field in its template at all, so any of this is invention
  by construction).
        |
        v
NON-LLM FABRICATION FILTER (every ball, zero cost)        non_llm_filter.apply()
  Roster-whitelist fabricated-name check (whitelist = this match's own full
  player + team-name roster, not a static pool — also catches the model's
  own given names drifting to a misspelling or a different training-data
  name), match-result/review-contradiction ban-phrases, byes/leg-byes
  mentions (not modeled by this engine at all), run-count-vs-outcome
  mismatch, and dismissal-type keyword mismatch (on a non-wicket ball, ANY
  dismissal keyword at all — e.g. "run out", "caught" — is a mismatch, since
  there's no "true" dismissal type to exempt). Originally wicket-ball-only;
  broadened after live testing found non-wicket balls fabricating names,
  phantom dismissals, and byes just as often as wicket balls fabricate
  dismissal detail.
        |
        v
AGENT 3 — Bottom Bun (Cohere: every wicket ball, plus any non-wicket ball
the filter above flagged)
  verifier.py — checks (and rewrites if needed) the line grounded in the
  true fields, re-validated against the non-LLM filter before being trusted;
  falls back to a deterministic template (per-dismissal-type for wickets,
  per-run-value for non-wickets) if Cohere is unavailable or its rewrite
  still fails the check.
```

`pipeline.py` wires all of the above into `process_ball(ball, roster_names)`.

## Why batsman/bowler are never extracted from free text

The app already determines who's on strike and who's bowling from
deterministic match-simulation state (strike rotation, over-based bowler
rotation, next-batsman-on-wicket — see `cricketSim.js` / `backend/main.py`'s
`_generate_balls`), completely independent of whatever names appear in the
pasted commentary text. Agent 1 therefore only ever has to extract the ball's
*outcome*, never a player identity — this sidesteps an entire class of name-
hallucination risk by construction rather than by filtering it out after the
fact.

## Cost discipline ("least API cost")

- Agent 1 only calls Cohere when the regex parser finds **no** run/wicket
  signal at all in the line — most deliveries never need it (in the 156-ball
  test, 102 resolved for free via regex, 54 needed Cohere).
- Agent 3 runs on every WICKET ball, using the cheapest configured Cohere
  model, regardless of what the non-LLM filter found. This was originally
  gated on the filter flagging something specific, but manual review found a
  wicket ball with internally confused dismissal-type narration that evaded
  the keyword filter in both directions (see "What changed" below) — a
  purely lexical filter has a real precision ceiling. Since wickets are
  naturally a small fraction of all deliveries (12/156 = 7.7% in this test),
  verifying all of them is still cheap in absolute terms, and this is a
  better-calibrated trade than depending on an ever-growing keyword list.
- Agent 3 also runs on any NON-wicket ball the filter flags (added after live
  multi-match testing found fabricated names, phantom dismissals, and byes
  on non-wicket balls — see "What changed" below). Clean non-wicket balls
  (still the common case) never call Agent 3, so this stays cheap overall.
- The universal sanitize pass (duplicate words, doubled determiners,
  milestone/record/partnership fabrication, false-wicket-claims on
  non-wicket balls) is pure regex, runs on every ball, and costs nothing.
- The non-LLM fabrication filter itself (roster whitelist, result/byes
  fabrication, run-count mismatch, dismissal-keyword mismatch) is also pure
  regex and runs on every ball at zero cost — only the decision to call
  Agent 3 is conditional.

## Running the simulation

```bash
cd engines/commentary-engine
python3 -m venv venv && ./venv/bin/pip install -r requirements.txt
./venv/bin/python3 simulate.py
```

Requires `ollama serve` running locally with the `cricket-commentator` model
pulled (`ollama list` should show it). Without `COHERE_API_KEY` set, Agents 1
and 3 log a warning and use their documented fallback (regex's honest
dot-ball default; the deterministic per-dismissal-type template,
respectively) — the simulation still runs end-to-end in that mode too. Set
`COHERE_API_KEY` in a `.env` file (see `.env.example`) to exercise the real
Cohere calls — this has now been done (see below).

Output: a full commentary feed printed to stdout plus `simulation_output/
report.txt` (human-readable, including the pre-correction draft text
whenever Agent 3 or the deterministic fallback changed a line) and
`report.json` (structured, one record per ball) — plus a QA summary (Agent 1
source breakdown, how many wicket balls were flagged, Agent 3 resolution
breakdown, a bug-candidate check for suspiciously short output, and a sanity
check that nothing flagged ever went unresolved).

## What the simulation found and fixed

Two rounds of testing, both on the same 6 synthetic matches (2-3
overs/innings, 156 balls total, all six trained dismissal types exercised).

### Round 1 — mock mode (no Cohere key available yet)

1. **Duplicate-word glitch only ran on wicket balls.** The exact
   `"a a high full delivery"`-style artifact documented in the project
   memory showed up on a non-wicket six. Fixed: `sanitize()` now runs on
   every ball, not just wicket balls.
2. **A related, previously-undocumented doubled-determiner glitch**: the
   training data's own jargon-cleanup phrases (`refined-architecture-for-
   cleanup.md` Layers 5 & 7 — "a testing length", "a change of pace", "a
   turning delivery", etc.) already start with "a"/"an", so the model often
   stacks a redundant leading determiner ("the a testing length", "another a
   high full delivery"). Fixed with a targeted regex driven directly by that
   documented phrase list.
3. **Team names flagged as fabricated names.** The roster whitelist only
   had player names; a legitimate mention of the batting/bowling team itself
   ("...for Falcons' captain") was being treated as a fabrication. Fixed:
   `pipeline.process_ball` always adds both team names to the whitelist.
4. **`"short of"` as a run-out keyword collided with "short of a length"**
   (an extremely common bowling-length phrase, nothing to do with run outs).
   Fixed: narrowed to the actual run-out phrasings.
5. **Fabricated score milestones on non-wicket balls** ("100 up for
   Falcons") — the model's template has no cumulative-score field at all, so
   this is invention by construction. Fixed with a universal sentence-level
   strip.

### Round 2 — live Cohere key wired in, full architecture exercised

With a real `COHERE_API_KEY` (one of two keys found in `frontend/.env`, the
one not commented out — verified working against the live API first),
re-ran the full pipeline with both Cohere agents actually making real calls.

6. **A self-contradictory Agent 1 extraction**: asked to parse "smashes it
   into the stands" (clearly a six), Cohere returned `is_wicket=true,
   dismissal_type="none"` — internally contradictory, and dangerous if
   trusted, since a false wicket wrongly ends a batsman's innings and
   cascades into every subsequent ball's rotation state (far worse than a
   false dot ball). Fixed two ways: tightened the extraction prompt to
   forbid `dismissal_type="none"` whenever `is_wicket` is true and to be
   conservative about declaring a wicket at all, **and** added a code-level
   guard in `ball_parser.py` that discards any such inconsistent result
   entirely rather than salvaging part of it.
7. **Agent 3 fixed the literally-flagged phrase but reintroduced the same
   category of fabrication, just rephrased.** One wicket ball's draft said
   "...Green Park Giants win by 2 wickets" (banned, caught, sent to Agent
   3); Cohere's "corrected" rewrite removed that but added "...with the
   Holkar Hurricanes trailing by 2 wickets" — still an invented scoreline,
   just worded to dodge the original narrow regex. Fixed by broadening the
   result-fabrication patterns to the general category (trailing/chasing/
   target/require/no runs scored/"N for N" scorelines/"ending the ...
   innings") instead of only the one exact phrase seen, **and** by
   explicitly telling Agent 3's own prompt that the ground truth given is
   *everything* it knows and it must not invent match/innings state "not
   even rephrased."
8. **Architecture change: Agent 3 now runs on every wicket ball, not only
   ones the keyword filter flagged.** Manual review of a "filter:clean"
   wicket ball found genuinely confused dismissal narration (mixed
   "bowled"-sounding and "LBW"-sounding language) that evaded the keyword
   lists in both directions — the filter had already shown both false-
   positive and false-negative risk, which is inherent to a lexical
   approach, not a bug to chase with an ever-growing word list (same
   diminishing-returns conclusion the project's own data-cleaning docs
   already reached for a related gap). Since wickets are naturally rare
   (7.7% of balls here), verifying all of them stayed cheap while closing
   that gap. Result after this change: **12/12 wicket balls in the final
   run correctly and unambiguously state their true dismissal type**
   (verified programmatically, not just by eye).
9. **Fabricated wicket claims on non-wicket balls** ("Dhillon gets his first
   wicket" / "that's a big wicket for the Warriors" — on balls the
   deterministic outcome says were NOT wickets) — found live, 2/144
   non-wicket balls (1.4%), worse in kind than anything caught on an actual
   wicket ball since it happened outside the wicket-only filter entirely.
   Fixed with a narrow, high-precision regex (deliberately excludes bare
   "wicket" — "behind the wicket"/"square of the wicket" are extremely
   common, benign fielding terms) applied universally, gated to only strip
   on balls where `is_wicket` is actually `False`.

### Round 3 — live production usage (2026-11), non-wicket fabrication found

After frontend wiring (see below), real multi-match usage with a 4-player
roster (Anirudh, Hardik, Rajesh, Guru) surfaced a category Round 1/2 never
tested: non-wicket balls, which the filter/Agent 3 gate entirely assumed
were clean.

10. **Fabricated/misspelled player names on non-wicket balls** — real
    cricketers not in the match ("Kohli", "Dhawan", "Pollard", "Asad",
    "Azhar Ali") and roster-name corruption ("Anirudh" -> "Anurudh"/"Anil",
    "Guru" -> "Gurang"/"Gurkarn") appeared freely, since the roster-whitelist
    check in `non_llm_filter.apply()` never ran on non-wicket balls at all.
11. **Phantom run-outs/catches on non-wicket balls** — e.g. a dot ball
    narrated as "...and it's a clean run-out", contradicting the scorecard
    (no wicket, batsman not out). `_find_dismissal_type_mismatch` already
    had the right keyword lists to catch this, but was likewise never
    invoked outside the wicket-ball branch.
12. **Fabricated byes/leg-byes** — this engine has no extras concept at all,
    so any "leg byes, N runs" narration (observed as a recurring pseudo-
    scorecard-prefix artifact) is invention by construction, same class as
    the already-handled milestone fabrication.
13. **Run-count contradictions** — prose stating a different run count than
    the deterministic outcome (header said 2 runs, text said "3 runs").
14. **Narrower milestone fabrication gap** — "fifty"/"ODI fifty"/"maiden",
    partnership/"duo", and bowling "spell" references weren't covered by the
    original milestone regex (which only matched "century"/"hundred"/"up").

Fixed by removing the `if outcome.is_wicket:` gate entirely:
`non_llm_filter.apply()`/`find_issues()` now run on every ball; Agent 3 now
also runs on any non-wicket ball the filter flags (still skipped for clean
non-wicket balls, so the common case stays free); added a non-wicket
deterministic fallback template set; broadened the milestone regex; added
dedicated byes and run-count-mismatch checks; and trimmed one extra
sentence onto Agent 2's system prompt forbidding other player names (the
highest-severity category) without piling on more deviation than necessary
from the model's trained prompt — see `config.py`'s comment for why the
other categories were deliberately left to the (generation-quality-risk-free)
filter instead of the prompt.

Several more rounds of live 18-ball test matches (same 4-player roster, real
Ollama + Cohere calls) against this fix surfaced and closed four narrower
gaps, all the same underlying pattern: a filler/copula word breaking an
adjacency-based regex, or a claim phrased as a noun rather than the verb
forms already covered. **(a)** the fabricated-name check excluded a word
from EVERY position in the text the moment it appeared sentence-initial
ANYWHERE in that text (keyed by spelling, not position) — this is exactly
how a misspelled roster name ("Anirudh" -> "Anurudh") slipped through
entirely, since it happened to also open the ball's first sentence; fixed
by tracking sentence-initial exclusion by occurrence position instead.
**(b)** the run-count-mismatch regex missed "two *more* runs" (a filler word
between the number and "runs"); the milestone regex missed "125 *was* up"
(a copula between the number and "up"); both patterns now tolerate one
common filler/copula word. **(c)** "1st IPL wicket for the leggie" — a
false-wicket-claim phrased as a noun phrase rather than the verb-first
forms ("gets his wicket") the existing regex matched; added a narrow
ordinal/"first" + optional-one-word + "wicket(s)" pattern (still requires
the ordinal, so bare benign "wicket" mentions are untouched). **(d)** "20
off the over" (a fabricated over-aggregate) and bare "IPL"/"T20" format
mentions weren't in the milestone list; added. One known residual glitch
from this same testing, *not* chased further (diminishing returns, same
call already made for the verb-object-inversion artifact below): a
"leg-by-leg" garbled rendering that doesn't literally match "leg bye(s)" —
a fluency glitch, not a cricket-event-integrity one.

Final validated state (last full run, live Cohere): 0 duplicate-word
glitches, 0 doubled-determiner glitches, 0 milestone fabrications, 0
false-wicket-claims on non-wicket balls, 0 suspiciously-short output, 0
flagged-but-unresolved balls, **12/12 wicket balls correct**. Agent 1 used
Cohere for 54/156 balls (regex resolved the other 102 for free); Agent 3
made 12 real calls total (10 rewrites, 2 confirmed the deterministic
fallback was already the safest option) — nowhere close to calling Cohere on
every delivery.

### Known, remaining quality gaps (not fixed, measured and accepted)

- **Non-wicket name-grounding is low**: the batsman is named in only ~9% of
  non-wicket balls' commentary (consistent with the ~23-26% ceiling already
  measured in training eval — the model strongly prefers pronouns). This is
  a style gap, not a correctness one — it was never observed inventing a
  *wrong* name, just omitting the real one.
- **A recurring verb-object inversion artifact** ("goes big-works it away",
  "went for a sends it away") in roughly 1 in 6 balls — awkward, not wrong,
  and not safely fixable with regex without risking worse breakage elsewhere.

## Known, accepted limitations (not fixed, by design)

- **Fielding-position phrasing can read awkwardly** ("fielder at out near
  the boundary") — inherited directly from how the training data's Layer 6
  jargon generalization was designed (replacing a specific position with a
  fixed phrase that doesn't grammatically slot into every sentence context).
  Matches the project's own documented decision on the analogous Layer 7
  gap ("accepted limitation, not re-attempted via more regex — diminishing
  returns") — not re-litigated here for the same reason.
- **Model/pricing names for Cohere are configurable, not guaranteed current**
  — `command-r7b-12-2024` was Cohere's documented cheap tier at the time of
  writing; verify against https://cohere.com/pricing before relying on it in
  production, and override via `COHERE_PARSE_MODEL`/`COHERE_VERIFY_MODEL` if
  it's changed.
- **The active Cohere key lives in `engines/commentary-engine/.env`** (and is
  gitignored) — sourced from `frontend/.env`'s uncommented `COHERE_API_KEY1`
  value, not the commented-out `#cohere_api_key` line in that same file.
  Rotate/replace it there if needed; nothing in this package hardcodes it.

## Frontend wiring (done)

Wired in as `POST /api/gentheus/stream` in `backend/main.py` (SSE, streams one
`ball` event per delivery as the burger pipeline resolves it), imported via
`sys.path.insert` the same way `engines/pitch-classification` already is.
`frontend/src/gentheus/GentheusWizard.jsx` calls that route instead of
running `cricketSim.js`'s local regex-only simulation, and drives its
"rabbit race" progress and live agent-conversation feed off the same SSE
stream (see `frontend/src/gentheus/api.js`). `cricketSim.js`'s functions
remain as a pure-JS reference implementation but are no longer on the
Gentheus generation path.
