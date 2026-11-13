"""Agent 1 — Top Bun: raw text -> structured ball outcome.

Note on scope: in this app, WHO is batting/bowling on a given ball is already
known precisely from deterministic match/rotation state (strike rotation,
over-based bowler rotation, next-batsman-on-wicket — see cricketSim.js /
backend/main.py's _generate_balls). Agent 1 therefore never has to extract
player names from free text at all — only the ball's OUTCOME (runs, wicket,
dismissal type). This sidesteps an entire class of hallucination risk by
construction, not by filtering after the fact.

Regex (ported from backend/main.py's _resolve_ball, identical patterns) is
the fast, free, first pass — it resolves the clear-cut phrasings ("FOUR",
"bowled him") for zero API cost. Cohere is only called when regex finds
NEITHER a run-word NOR a dismissal-word in the line, i.e. genuinely ambiguous
phrasing where silently defaulting to "0 runs, no wicket" (today's backend
behaviour) would likely be wrong.
"""

import logging
import re

import cohere_client
from models import BallOutcome

logger = logging.getLogger(__name__)

_RUN_WORDS = [
    (r"\bsix\b", 6),
    (r"\bfour\b", 4),
    (r"\bthree\b", 3),
    (r"\btwo\b", 2),
    (r"\b(one|single)\b", 1),
    # Explicit dot-ball phrasing. Without this, a clean defensive shot like
    # "yorker, dug out for no run" has neither a wicket word nor a run-number
    # word, so it fell through to the Cohere fallback below — which was
    # observed hallucinating a wicket on exactly this kind of line (a false
    # wicket is the worst possible failure mode here, see resolve_ball_outcome's
    # comment on why a bad Cohere wicket is discarded rather than trusted).
    # Matching it here for free removes an entire class of these escalations.
    (r"\bno runs?\b|\bdot\s*ball\b|\bno score\b", 0),
]

_WICKET_PATTERNS = [
    (r"\bbowled\b", "bowled"),
    (r"\bcaught\b|\bcatch\b", "caught"),
    (r"\blbw\b", "lbw"),
    (r"\bstumped\b", "stumped"),
    (r"\brun[\s-]?out\b", "run out"),
    (r"\bhit\s+wicket\b", "hit wicket"),
    # Deliberately not a bare \bwicket\b or \bout\b — those collide with
    # common non-dismissal phrasing ("mid-wicket", "wicket-keeper", "blocks
    # it out"). Only explicit dismissal phrasing is matched.
    (r"\b(is out|'s out|got out|given out|out!)\b", "out"),
]

_VALID_DISMISSAL_TYPES = {"none", "bowled", "caught", "lbw", "stumped", "run out", "hit wicket"}


def _regex_resolve(line: str) -> tuple[int, bool, str] | None:
    """Returns (runs, is_wicket, dismissal_type) if the line has an explicit,
    unambiguous signal; None if nothing matched (caller should escalate)."""
    lowered = line.lower()
    for pattern, kind in _WICKET_PATTERNS:
        if re.search(pattern, lowered):
            return 0, True, kind
    for pattern, runs in _RUN_WORDS:
        if re.search(pattern, lowered):
            return runs, False, "none"
    return None


def resolve_ball_outcome(raw_line: str) -> BallOutcome:
    regex_result = _regex_resolve(raw_line)
    if regex_result is not None:
        runs, is_wicket, dismissal_type = regex_result
        return BallOutcome(runs=runs, is_wicket=is_wicket, dismissal_type=dismissal_type, source="regex")

    cohere_result = cohere_client.extract_ball_outcome(raw_line)
    if cohere_result is not None:
        dismissal_type = cohere_result["dismissal_type"]
        is_wicket = cohere_result["is_wicket"]

        if is_wicket and dismissal_type in (None, "", "none"):
            # Self-contradictory extraction (claims a wicket with no type —
            # observed in testing on a line that was actually a six, not a
            # wicket at all). A false wicket is far more consequential than a
            # false dot ball: it would wrongly end a batsman's innings and
            # cascade into every subsequent ball's rotation state. Don't
            # trust ANY part of this result — fall through to the safe
            # default rather than salvage a guessed dismissal_type.
            logger.warning(
                "Cohere returned an inconsistent wicket extraction (is_wicket=True, dismissal_type=%r) for %r — "
                "discarding and falling back to dot ball rather than trusting it",
                dismissal_type, raw_line,
            )
        else:
            if is_wicket and dismissal_type not in _VALID_DISMISSAL_TYPES:
                logger.warning("Cohere returned unknown dismissal_type %r for %r — treating as 'out'", dismissal_type, raw_line)
                dismissal_type = "out"
            return BallOutcome(
                runs=cohere_result["runs"],
                is_wicket=is_wicket,
                dismissal_type=dismissal_type if is_wicket else "none",
                source="cohere",
            )

    # No regex signal and Cohere unavailable/failed/inconsistent. Default to
    # a dot ball — matches today's existing backend behaviour, kept as the
    # documented, honest fallback rather than guessing further.
    logger.info("No usable regex or Cohere signal for %r — defaulting to dot ball", raw_line)
    return BallOutcome(runs=0, is_wicket=False, dismissal_type="none", source="cohere_unavailable_fallback")
