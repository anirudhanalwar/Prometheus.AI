"""Agent 3 — Bottom Bun: Cohere fact verification, with a deterministic
fallback template so the pipeline always ends in a safe, correct sentence
even when Cohere is unavailable or its rewrite still fails the safety check.

Invoked on every WICKET ball (small fraction of deliveries, cheap in
absolute terms) AND on any ball the non-LLM filter flags a concrete issue
on — see pipeline.py's docstring, including why an unconditional "verify
every single ball, even clean ones" variant was tried and reverted: without
a concrete issue to anchor on, Cohere's "check it yourself" pass tended to
trim/rephrase already-correct commentary anyway, which is exactly the
tone-editing this module must never do. Every call site therefore always
hands Agent 3 either a specific named issue or (for wicket balls only, per
historical precedent — a wicket ball with internally confused dismissal-type
narration once evaded every keyword list in both directions) an explicit
"this is a wicket, double-check it" framing — never an open-ended "find
something wrong" ask on a ball nothing flagged.
"""

import logging

import cohere_client
import non_llm_filter
from models import BallInput, BallOutcome

logger = logging.getLogger(__name__)

_FALLBACK_TEMPLATES = {
    "bowled": "{bowler} cleans up {batsman} — bowled!",
    "caught": "{batsman} holes out off {bowler} — caught!",
    "lbw": "{batsman} is trapped right in front — given LBW to {bowler}!",
    "stumped": "{batsman} is stumped off {bowler}!",
    "run out": "{batsman} is run out!",
    "hit wicket": "{batsman} is out, hit wicket off {bowler}'s delivery!",
}


def _deterministic_fallback(ball: BallInput, outcome: BallOutcome) -> str:
    if outcome.is_wicket:
        template = _FALLBACK_TEMPLATES.get(outcome.dismissal_type, "{batsman} is out off {bowler}!")
        return template.format(batsman=ball.batsman.name, bowler=ball.bowler.name)

    # Non-wicket fallback — only reached if Agent 3 is unavailable (or its
    # rewrite still fails the safety check) for a non-wicket ball the filter
    # flagged, so this must be correct but doesn't need to be interesting.
    if outcome.runs == 0:
        return f"{ball.bowler.name} to {ball.batsman.name}, defended back, no run."
    if outcome.runs in (4, 6):
        word = "four" if outcome.runs == 4 else "six"
        return f"{ball.batsman.name} finds the boundary off {ball.bowler.name} — {word}!"
    plural = "" if outcome.runs == 1 else "s"
    return f"{ball.batsman.name} works it away for {outcome.runs} run{plural} off {ball.bowler.name}."


def verify_and_correct(
    ball: BallInput,
    outcome: BallOutcome,
    draft_text: str,
    issues: list[str],
    roster_names: list[str],
) -> tuple[str, str]:
    """Returns (final_text, resolution) where resolution is one of
    "cohere_confirmed" (Cohere checked it and nothing needed to change) |
    "cohere_corrected" (Cohere rewrote it) | "deterministic_fallback"."""
    true_fields = {
        "batting_team": ball.batting_team,
        "bowling_team": ball.bowling_team,
        "runs": outcome.runs,
        "bowler": ball.bowler.name,
        "batsman": ball.batsman.name,
        "dismissal": outcome.is_wicket,
        "dismissal_type": outcome.dismissal_type,
    }
    issue_summary = "; ".join(issues) if issues else None
    corrected = cohere_client.verify_commentary(true_fields, draft_text, issue_summary)
    if corrected is not None:
        remaining_issues = non_llm_filter.find_issues(corrected, outcome, roster_names)
        if not remaining_issues:
            resolution = "cohere_confirmed" if corrected.strip() == draft_text.strip() else "cohere_corrected"
            return corrected, resolution
        logger.warning(
            "Agent 3 rewrite still failed the safety check (%s) — falling back to deterministic template",
            remaining_issues,
        )

    return _deterministic_fallback(ball, outcome), "deterministic_fallback"
