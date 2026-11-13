"""The non-LLM fabrication/consistency safety net.

Originally built against wicket-ball failure modes only (see the project
memory "project_finetune_deployed_and_hallucination_findings"), on the
assumption that non-wicket output was reliably clean. Real multi-match usage
disproved that: the SLM draws on its broader cricket-commentary training
data (not just the 7-field per-ball template it was fine-tuned on) just as
often on non-wicket balls as on wicket ones. `find_issues()` and `apply()`
below therefore now run on EVERY ball, not just wicket ones — see
pipeline.py for how that feeds Agent 3.

Documented failure modes, now covered regardless of whether the ball was a
wicket:

1. Fielder/player-name fabrication — invents a name for a fielder, or
   introduces a real/famous cricketer's name that isn't in this match's
   roster at all (observed: "Kohli", "Dhawan", "Pollard", "Asad", "Azhar
   Ali" appearing in a 4-player synthetic match).
2. Given-name corruption — the batsman's/bowler's own given name drifts to a
   different spelling or a frequent/famous training name mid-generation
   (observed: "Anirudh" -> "Anurudh"/"Anil", "Guru" -> "Gurang"/"Gurkarn").
   Caught by the same roster-whitelist check as #1, since a corrupted name
   is just as absent from the roster as a wholly invented one.
3. Fabricated match results, career milestones, and match-state the model
   has no way of knowing from a single delivery (match/series outcome,
   fifties/hundreds/"ODI" record mentions, partnership/"duo" narrative,
   bowling "spell" references, "N for <player>" scorelines).
4. Phantom extras — leg byes/byes mentions. This engine has no bye/leg-bye
   concept at all (the per-ball template only has bat runs), so any mention
   of one is invention by construction, exactly like a milestone mention.
5. Run-count contradiction — prose states a different number of runs than
   the deterministic outcome for this ball (e.g. header says 2 runs, prose
   says "3 runs").
6. Dismissal-type/outcome drift, including outright self-contradiction about
   whether the batsman is actually out (e.g. narrating a review that
   "overturns" the decision), and — just as serious — narrating a completed
   run-out or catch on a delivery the deterministic outcome says was NOT a
   wicket at all.
7. A recurring "word word" duplicate-modifier fluency glitch, unrelated to
   grounding.
8. A related doubled-article glitch: the training data's own jargon-cleanup
   phrases ("a testing length", "a change of pace", "a turning delivery", ...
   — see datas/commentary-dataset/refined-architecture-for-cleanup.md Layers
   5 & 7) already start with "a"/"an", so the model frequently stacks a
   second determiner in front of them ("the a testing length", "another a
   high full delivery"). Caught and fixed the same way as #7, on every ball,
   since it's cheap, precise (targets exactly the documented phrase list),
   and has no false-positive risk.

This module catches what's catchable without any LLM call. What it finds but
can't safely fix itself (anything that would require rewriting prose, not
just stripping/collapsing it) is reported as a flag for Agent 3 to resolve,
with a deterministic fallback used if Agent 3 is also unavailable.
"""

import re
from dataclasses import dataclass

from models import BallOutcome

# Sentence-initial / generic capitalized words that are never a fabricated
# player name — without this list, ordinary sentence-initial capitalization
# would swamp the roster check with false positives.
_COMMON_CAPITALIZED_WORDS = {
    "the", "a", "an", "he", "she", "it", "they", "this", "that", "his", "her",
    "its", "their", "as", "with", "over", "off", "on", "in", "to", "and",
    "but", "what", "here", "there", "now", "then", "so", "yet", "no", "oh",
    "wicket", "bowled", "caught", "lbw", "stumped", "out", "six", "four",
    "umpire", "replay", "drs",
}

_RESULT_FABRICATION_PATTERNS = [
    r"\bwins? by\b", r"\bwon by\b", r"\btheir first\b", r"\btitle\b",
    r"\btrophy\b", r"\bchampions?\b", r"\bseries win\b", r"\bmatch is over\b",
    r"\breview\b", r"\boverturn", r"\bnot out after\b", r"\bupheld\b",
    r"\bthird umpire\b",
    # Broader match/innings-state fabrication — a single ball's true_fields
    # never include cumulative score, wickets remaining, or chase context,
    # so any mention of it is invention by construction, however it's
    # phrased. Found live: Agent 3 rephrased a banned "win by" fabrication
    # into "trailing by" to dodge the original narrower pattern — these
    # exist specifically to catch that kind of rephrasing too.
    r"\btrailing\b", r"\bchasing\b", r"\btarget\b", r"\brequire[sd]?\b",
    r"\bno runs scored\b", r"\b\d+\s+for\s+\d+\b",
    r"\bending the [\w' ]+ innings\b", r"\b\d+\s+wickets?\s+(?:down|remaining|left)\b",
    # Implies a preceding no-ball/overstep this engine has no concept of —
    # same invention-by-construction reasoning as the rest of this list.
    r"\bfree hit\b", r"\bno[\s-]?ball\b", r"\boverstep(?:s|ped)?\b",
]

_DISMISSAL_KEYWORDS = {
    "bowled": ["bowled", "clean bowled", "castled", "through the gate", "knocks back", "disturbs the stumps"],
    "caught": ["caught", "catch", "holds on", "safe hands", "pouches", "snaffle"],
    "lbw": ["lbw", "leg before", "trapped in front", "plumb", "struck in front"],
    "stumped": ["stumped", "quick glovework", "off his feet", "off her feet"],
    # NOT bare "short of" — collides with the extremely common bowling-length
    # phrase "short of a length"/"short of length", unrelated to run outs.
    "run out": ["run out", "run-out", "direct hit", "short of his ground", "short of her ground", "short of the crease", "the striker's end", "the non-striker's end"],
    "hit wicket": ["hit wicket", "hit his wicket", "hit her wicket", "dislodges the bails himself", "dislodges the bails herself"],
}

_DUPLICATE_WORD_RE = re.compile(r"\b(\w+)(\s+\1\b)+", re.IGNORECASE)
_CAPITALIZED_WORD_RE = re.compile(r"\b[A-Z][a-z]+\b")

# Training-data jargon-cleanup phrases that start with "a"/"an" (see
# refined-architecture-for-cleanup.md Layers 5 & 7) — the exact set the model
# sometimes stacks a redundant leading determiner in front of.
_ARTICLE_LED_JARGON_PHRASES = [
    "testing length", "fuller ball", "well-pitched ball",
    "turning delivery", "moving delivery", "rising delivery",
    "high full delivery", "change of pace",
]
_DOUBLE_ARTICLE_RE = re.compile(
    r"\b(?:the|another|that|this)\s+(a|an)\s+(" + "|".join(_ARTICLE_LED_JARGON_PHRASES) + r")\b",
    re.IGNORECASE,
)

# The SLM's per-ball template has no cumulative-score field at all (see
# inputformat.md's exact 7-field template) — it cannot know the running
# total, so any mention of one ("100 up for...", "brings up his fifty") is
# pure invention by construction, not just a risk. Caught on every ball
# (cheap, no false-positive risk worth worrying about) by dropping just the
# offending sentence rather than the whole line.
#
# Broadened after live multi-match testing found the same invention-by-
# construction problem phrased in ways the original pattern missed entirely:
# "fifty" (not just "half-century"), "ODI"/format-record mentions, "duo"/
# "opening stand" partnership narrative, a bowler's "spell" (implies overs
# of match history the model was never given), and "<number> for <Name>"
# scorelines attributed to a specific player.
_MILESTONE_FABRICATION_RE = re.compile(
    # "<number> (was/is/...) up" — tolerates a copula between the number and
    # "up" (observed live: "125 was up in no time", which a bare "\d+\s+up"
    # doesn't match since "was" sits in between).
    r"\b\d+\s+(?:is|was|are|were)?\s*up\b|\bbrings? up\b|\bcentury\b|\bhalf[- ]century\b|\bhundred\b|\bmilestone\b"
    r"|\bfifty\b|\bmaiden\b|\bodi\b|\bipl\b|\bt20\b|\bduo\b|\bopening stand\b|\bhis spell\b|\bher spell\b"
    r"|\b\d+\s+for\s+[A-Z][a-z]+\b"
    # Over-level aggregate ("20 off the over") — the template has no
    # over-tally field either, same invention-by-construction reasoning.
    r"|\b\d+\s+off\s+(?:the|this|that)\s+over\b",
    re.IGNORECASE,
)

# This engine has no bye/leg-bye/extras concept anywhere in its data model
# (the per-ball template only ever carries bat runs) — any mention of one is
# invention by construction, same reasoning as the milestone check above.
# Observed live as a distinctive artifact: the model sometimes prepends a
# pseudo-scorecard clause ("X to Y, leg byes, N runs,") before the actual
# prose, echoing training-data formatting rather than this app's template.
_EXTRAS_FABRICATION_RE = re.compile(r"\bleg[- ]byes?\b|\bbyes?\b", re.IGNORECASE)

# Prose stating a different run count than the deterministic outcome for
# this delivery (observed live: header/outcome said 2 runs, the generated
# text said "3 runs" / "two more runs"). Matches an explicit "<number>
# run(s)" mention, tolerating one common filler word in between.
_NUMBER_WORDS = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
_RUNS_MENTION_RE = re.compile(
    r"\b(zero|one|two|three|four|five|six|\d+)\s+"
    r"(?:more|precious|quick|valuable|crucial|priceless)?\s*runs?\b",
    re.IGNORECASE,
)

# Idiomatic run-count phrasing without a literal "<number> run(s)" — e.g.
# "a single, no run there" observed live on a ball the true outcome was a
# dot: the phrase itself is self-contradictory ("a single" implies 1, "no
# run" implies 0), and only the idiom check below catches it, since neither
# half is a literal digit/number-word mention. "no run"/"a dot" must not
# match the unrelated "no run out" / "run out" phrasing, hence the
# negative lookahead.
_RUN_IDIOMS = [
    (re.compile(r"\ba single\b", re.IGNORECASE), 1),
    (re.compile(r"\ba couple(?:\s+of\s+runs)?\b", re.IGNORECASE), 2),
    (re.compile(r"\ba brace\b", re.IGNORECASE), 2),
    (re.compile(r"\ba dot(?:\s+ball)?\b", re.IGNORECASE), 0),
    (re.compile(r"\bno run\b(?!\s*[-\s]?outs?\b)", re.IGNORECASE), 0),
]

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")

# Observed live: on a plain dot ball, the model narrated "Dhillon gets his
# first wicket" / "that's a big wicket for the Warriors" — a false dismissal
# claim on a ball the deterministic outcome says is NOT a wicket. Only
# applied when outcome.is_wicket is False (see sanitize()'s `is_wicket` arg)
# and deliberately narrow: bare "wicket" is extremely common, benign fielding
# terminology ("behind the wicket", "square of the wicket") that must not be
# flagged — this only matches actual wicket-claim phrasing.
_FALSE_WICKET_CLAIM_RE = re.compile(
    r"\b(?:gets?|picks? up|takes?|claims?|has) (?:his|her|a|the) (?:first |\d+\w*\s+)?wicket\b"
    r"|\bthat'?s a (?:big |huge |good )?wicket\b"
    r"|\bwicket falls\b"
    r"|\bhe'?s out\b|\bshe'?s out\b"
    # "1st IPL wicket for the leggie" style — same claim, noun-phrase form
    # instead of a claim-verb, observed live in a format/tournament-record
    # phrasing the verb-first patterns above don't cover. Requires an
    # ordinal/"first" directly before "wicket" (optionally with one format
    # word in between) so bare, benign "wicket" mentions ("behind the
    # wicket") are never touched.
    r"|\b(?:\d+\w*|first)\s+(?:\w+\s+)?wickets?\b",
    re.IGNORECASE,
)


@dataclass
class FilterResult:
    text: str
    flags: list[str]
    needs_agent3: bool


def _roster_name_tokens(roster_names: list[str]) -> set[str]:
    tokens: set[str] = set()
    for name in roster_names:
        for part in name.split():
            tokens.add(part.lower())
    return tokens


def _collapse_duplicate_words(text: str) -> str:
    return _DUPLICATE_WORD_RE.sub(r"\1", text)


def _fix_double_article_jargon(text: str) -> str:
    def repl(match: re.Match) -> str:
        leading_word = match.group(0).split()[0]
        replacement = f"{match.group(1)} {match.group(2)}"
        if leading_word[0].isupper():
            replacement = replacement[0].upper() + replacement[1:]
        return replacement

    return _DOUBLE_ARTICLE_RE.sub(repl, text)


def _strip_sentences_matching(text: str, pattern: re.Pattern) -> str:
    sentences = _SENTENCE_SPLIT_RE.split(text)
    kept = [s for s in sentences if not pattern.search(s)]
    if not kept:
        # Every sentence matched — overly aggressive edge case; keep the
        # original rather than return an empty string.
        return text
    return " ".join(kept)


def sanitize(text: str, is_wicket: bool = False) -> str:
    """Cheap, universal, zero-cost text hygiene — safe and worth running on
    EVERY ball, wicket or not (unlike the roster/result/dismissal-type
    checks in `apply()`, which are wicket-specific and may trigger Agent 3).

    `is_wicket` gates only the false-wicket-claim strip, which is specific to
    balls that are NOT actually wickets — on a real wicket ball, wicket-
    claiming language is of course correct and must not be touched."""
    text = _collapse_duplicate_words(text)
    text = _fix_double_article_jargon(text)
    text = _strip_sentences_matching(text, _MILESTONE_FABRICATION_RE)
    if not is_wicket:
        text = _strip_sentences_matching(text, _FALSE_WICKET_CLAIM_RE)
    return text


_SENTENCE_BOUNDARY_RE = re.compile(r"(?:^\s*|[.!?]\s+)([A-Z][a-z]+)")


def _sentence_initial_positions(text: str) -> set[int]:
    """Start offsets of capitalized words that are merely sentence-initial
    capitalization, not a name signal — e.g. "Didn't middle it" -> "Didn"
    would otherwise false-positive as a fabricated name. Tracked by the
    occurrence's POSITION, not by its spelling: a hallucinated/misspelled
    name that happens to open one sentence must still be caught at every
    OTHER (non-sentence-initial) position it appears in the same text —
    keying this off the word string instead let "Anurudh" (a misspelling of
    the roster's "Anirudh") slip through entirely in live testing, because
    it happened to also open the ball's first sentence."""
    return {m.start(1) for m in _SENTENCE_BOUNDARY_RE.finditer(text)}


def _find_fabricated_names(text: str, roster_names: list[str]) -> list[str]:
    known_tokens = _roster_name_tokens(roster_names)
    sentence_initial_positions = _sentence_initial_positions(text)
    fabricated: list[str] = []
    seen: set[str] = set()
    for m in _CAPITALIZED_WORD_RE.finditer(text):
        word = m.group(0)
        lowered = word.lower()
        if lowered in _COMMON_CAPITALIZED_WORDS or lowered in known_tokens or lowered in seen:
            continue
        if m.start() in sentence_initial_positions:
            continue
        seen.add(lowered)
        fabricated.append(word)
    return fabricated


def _find_result_fabrication(text: str) -> str | None:
    lowered = text.lower()
    for pattern in _RESULT_FABRICATION_PATTERNS:
        if re.search(pattern, lowered):
            return pattern
    return None


def _find_dismissal_type_mismatch(text: str, true_type: str) -> str | None:
    """With true_type="none" (every non-wicket ball), every keyword in every
    list is "other" by definition — so this doubles as "does the text
    narrate ANY dismissal at all on a ball that wasn't one", which is exactly
    what's needed there (there's no single "true" dismissal keyword list to
    exclude when nothing was actually out)."""
    lowered = text.lower()
    for other_type, keywords in _DISMISSAL_KEYWORDS.items():
        if other_type == true_type:
            continue
        for kw in keywords:
            if kw in lowered:
                return f"text says '{kw}' ({other_type}) but true dismissal_type is '{true_type}'"
    return None


def _find_extras_fabrication(text: str) -> str | None:
    if _EXTRAS_FABRICATION_RE.search(text):
        return "mentions byes/leg byes, which this match format doesn't track as a separate extra"
    return None


def _find_runs_mismatch(text: str, true_runs: int) -> str | None:
    for m in _RUNS_MENTION_RE.finditer(text):
        token = m.group(1).lower()
        value = _NUMBER_WORDS.get(token)
        if value is None:
            try:
                value = int(token)
            except ValueError:
                continue
        if value != true_runs:
            return f"text says '{m.group(0)}' but this delivery actually scored {true_runs} run(s)"

    for pattern, value in _RUN_IDIOMS:
        m = pattern.search(text)
        if m and value != true_runs:
            return f"text says '{m.group(0)}' (implies {value} run(s)) but this delivery actually scored {true_runs} run(s)"

    return None


def find_issues(text: str, outcome: BallOutcome, roster_names: list[str]) -> list[str]:
    """Reusable by both the initial pass (every ball, see pipeline.py) and
    re-validation of an Agent-3 rewrite — a correction is only trusted if it
    passes this same check."""
    flags: list[str] = []

    fabricated = _find_fabricated_names(text, roster_names)
    if fabricated:
        flags.append(f"possible fabricated name(s) not in match roster: {', '.join(fabricated)}")

    result_issue = _find_result_fabrication(text)
    if result_issue:
        flags.append(f"fabricated match result / review contradiction (matched: {result_issue!r})")

    extras_issue = _find_extras_fabrication(text)
    if extras_issue:
        flags.append(extras_issue)

    runs_issue = _find_runs_mismatch(text, outcome.runs)
    if runs_issue:
        flags.append(runs_issue)

    mismatch = _find_dismissal_type_mismatch(text, outcome.dismissal_type)
    if mismatch:
        flags.append(mismatch)

    return flags


def apply(commentary_text: str, outcome: BallOutcome, roster_names: list[str]) -> FilterResult:
    """`roster_names` should be every player's full name across both teams in
    this match — a real fielder from the bowling side is a legitimate
    mention, not a fabrication, so the whitelist must cover the whole match,
    not just this ball's two named players.

    Runs on EVERY ball (not just wickets) — see pipeline.py's docstring for
    why non-wicket balls need this just as much."""
    text = _collapse_duplicate_words(commentary_text)
    flags = find_issues(text, outcome, roster_names)
    return FilterResult(text=text, flags=flags, needs_agent3=bool(flags))
