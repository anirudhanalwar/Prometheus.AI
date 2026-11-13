"""Orchestrates the full burger per ball:

Agent 1 (Cohere top bun, regex-first) -> Agent 2 (Ollama SLM patty)
  -> universal sanitize (every ball, zero cost)
  -> non-LLM fabrication filter (every ball, zero cost)
  -> Agent 3 (Cohere bottom bun: every wicket ball, plus any ball the filter
     flagged a concrete issue on)

Briefly ran unconditionally on every single ball (including clean, unflagged
ones) to catch failure shapes a regex can't anticipate. Reverted: live
testing showed that asking Cohere to do an open-ended "check it yourself,
nothing specific was flagged" pass on already-correct commentary makes it
tend to trim/rephrase anyway, despite an explicit "never edit for style"
instruction — a well-documented LLM tendency (asked to review something, it
finds *something* to change). That's the opposite of what's wanted: Agent 3
must fix wrong facts, never touch tone. Every ball where it was instead
handed a concrete, named issue ("possible fabricated name: X", "text says
'3 runs' but this delivery scored 2") came back as a clean, minimal,
fact-only correction. So the gate stays, and the real fix for "regex can't
anticipate every phrasing" is to keep growing the free regex filter (see
non_llm_filter.py) — it's zero-cost and zero-tone-risk, unlike asking Cohere
to go looking for problems with nothing concrete to anchor on.
"""

import logging

import ball_parser
import non_llm_filter
import slm_client
import verifier
from models import BallInput, CommentaryResult

logger = logging.getLogger(__name__)


def process_ball(ball: BallInput, roster_names: list[str]) -> CommentaryResult:
    stages = []

    outcome = ball_parser.resolve_ball_outcome(ball.raw_text)
    stages.append(f"agent1:{outcome.source}")

    try:
        draft_text = slm_client.generate_commentary(ball, outcome)
        stages.append("agent2:slm")
    except slm_client.SlmUnavailableError:
        draft_text = (
            f"{ball.batsman.name} faces {ball.bowler.name}. "
            f"{'Dismissed, ' + outcome.dismissal_type + '!' if outcome.is_wicket else str(outcome.runs) + ' run(s).'}"
        )
        stages.append("agent2:slm_unavailable_fallback")

    sanitized_draft = non_llm_filter.sanitize(draft_text, is_wicket=outcome.is_wicket)
    final_text = sanitized_draft
    stages.append("sanitize")

    # Team names are legitimate mentions ("...for Falcons' captain"), not
    # fabrications — always include them in the whitelist regardless of what
    # the caller passed, so this can't be forgotten at a call site.
    full_roster = roster_names + [ball.batting_team, ball.bowling_team]
    filter_result = non_llm_filter.apply(final_text, outcome, full_roster)
    final_text = filter_result.text
    flags = list(filter_result.flags)
    stages.append("filter:flagged" if filter_result.needs_agent3 else "filter:clean")

    # Wicket balls are always verified (see verifier.py's docstring for the
    # historical reason). Non-wicket balls only escalate to Agent 3 when the
    # filter found a concrete issue — see this module's docstring for why an
    # unconditional, unprompted pass was tried and reverted.
    if outcome.is_wicket or filter_result.needs_agent3:
        final_text, resolution = verifier.verify_and_correct(
            ball, outcome, filter_result.text, filter_result.flags, full_roster
        )
        stages.append(f"agent3:{resolution}")

    return CommentaryResult(
        ball=ball,
        outcome=outcome,
        commentary_text=final_text,
        stages=stages,
        flags=flags,
        draft_text=draft_text if final_text != sanitized_draft else None,
    )
