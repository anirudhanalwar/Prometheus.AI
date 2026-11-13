"""Thin Cohere wrapper shared by Agent 1 (parse fallback) and Agent 3 (verify).

Both the top bun and the bottom bun are Cohere per the architecture decision
for this engine — kept in one module so there's a single place that owns the
SDK version, auth, and failure handling.

Every public function degrades to returning None on any failure (missing key,
network error, bad response shape) rather than raising — callers always have
a non-LLM fallback and must use it. Nothing here should ever crash the
pipeline; a flaky/absent LLM call is an expected, handled case, not an error.
"""

import json
import logging

import cohere

import config

logger = logging.getLogger(__name__)

_client = None
_client_checked = False


def is_live() -> bool:
    return config.COHERE_API_KEY is not None


def _get_client():
    global _client, _client_checked
    if config.COHERE_API_KEY is None:
        return None
    if not _client_checked:
        _client = cohere.ClientV2(api_key=config.COHERE_API_KEY)
        _client_checked = True
    return _client


def extract_ball_outcome(raw_line: str) -> dict | None:
    """Agent 1 fallback. Ask Cohere to extract {runs, is_wicket,
    dismissal_type} from a delivery description the regex parser couldn't
    confidently resolve. Returns None if unavailable/failed."""
    client = _get_client()
    if client is None:
        logger.warning("COHERE_API_KEY not set — Agent 1 has no LLM fallback for: %r", raw_line)
        return None

    instruction = (
        "You extract structured facts from one cricket delivery's free-text description. "
        "Respond with ONLY a JSON object with exactly these keys: "
        '"runs" (integer 0-6), "is_wicket" (boolean), '
        '"dismissal_type" (one of "none", "bowled", "caught", "lbw", "stumped", "run out", "hit wicket"). '
        'If is_wicket is true, dismissal_type must be one of the six specific named types above — never "none". '
        'If is_wicket is false, dismissal_type must be exactly "none". '
        "Only set is_wicket to true if the text clearly and unambiguously describes the batsman being "
        "dismissed (bowled, caught, lbw, stumped, run out, or hit wicket) — a big shot, a boundary, or a "
        "six is NOT a wicket. If you are not confident the batsman was dismissed, set is_wicket to false. "
        "No other keys, no prose, no markdown fences.\n\n"
        f"Delivery text: {raw_line}"
    )
    try:
        resp = client.chat(
            model=config.COHERE_PARSE_MODEL,
            messages=[{"role": "user", "content": instruction}],
            temperature=0.0,
            response_format={"type": "json_object"},
        )
        raw = resp.message.content[0].text
        data = json.loads(raw)
        runs = max(0, min(6, int(data.get("runs", 0))))
        is_wicket = bool(data.get("is_wicket", False))
        dismissal_type = str(data.get("dismissal_type") or "none") if is_wicket else "none"
        return {"runs": runs, "is_wicket": is_wicket, "dismissal_type": dismissal_type}
    except Exception:
        logger.exception("Cohere ball-outcome extraction failed for: %r", raw_line)
        return None


def verify_commentary(true_fields: dict, draft_commentary: str, issue: str | None) -> str | None:
    """Agent 3. Ask Cohere to check one commentary line against the
    ground-truth fields for the delivery, and rewrite it if (and only if)
    something is actually FACTUALLY wrong — never for style, grammar, or
    tone. `issue` is a specific problem already found by the non-LLM filter,
    when there is one — pass None to ask for a full, unprompted verification
    pass instead (used on every wicket ball, regardless of what the non-LLM
    filter did or didn't catch — see pipeline.py's docstring). Returns None
    if unavailable/failed — caller must fall back to a deterministic
    template."""
    client = _get_client()
    if client is None:
        logger.warning("COHERE_API_KEY not set — Agent 3 unavailable, issue unresolved: %s", issue or "(general verification)")
        return None

    problem_clause = (
        f"A specific problem was already found: {issue}. Fix it."
        if issue
        else "No specific problem has been flagged yet — check it yourself for any factual "
        "inconsistency with the ground truth (wrong dismissal type, invented fielder/umpire/"
        "review, invented team score or match result, a run count that doesn't match, or the "
        "batsman's own name drifting to a different name partway through)."
    )
    instruction = (
        "You are a strict cricket commentary FACT-CHECKER. You are not an editor and not a "
        "proofreader — your only job is catching factual inconsistency between a draft "
        "commentary line and the ground-truth facts for that exact delivery, never improving "
        "how it reads. "
        "THE SINGLE MOST IMPORTANT RULE: if the draft is already factually consistent with the "
        "ground truth, return it completely unchanged, character for character — even if it "
        "reads awkwardly, uses unusual phrasing, or isn't how you would have written it. "
        "Being differently worded, informal, repetitive, or stylistically plain is NOT a factual "
        "problem and is NEVER a reason to rewrite. Do not polish, shorten, lengthen, rephrase for "
        "flow, fix grammar, or change word choice unless the specific words you are changing are "
        "themselves the factual error. "
        f"{problem_clause} "
        "If — and only if — you find an actual factual inconsistency, rewrite the line as ONE "
        "sentence that keeps as much of the original wording and voice as possible, changing only "
        "what's needed to fix the fact. "
        "The ground truth given is EVERYTHING you know — there is no cumulative score, no wickets-"
        "remaining count, no chase/target context, and no match result beyond this one delivery. "
        "Do not invent any fielder, umpire, review, match result, team score, innings total, or "
        "wickets-in-hand count that isn't in the ground truth given above — not even rephrased. "
        "The only two players who may ever be named are the given batsman and bowler — never any "
        "other player name (real or invented), and never a misspelled variant of either given name. "
        "This match format has no byes, leg byes, wides, or other extras — never mention any of "
        "those. Never mention a career milestone, a fifty/century/'ODI'/'IPL'/'T20' or format "
        "record, a partnership or 'duo', an over-by-over tally, or a bowler's 'spell' — this "
        "delivery has no match history behind it. The runs field is the exact and only number of "
        "runs scored on this delivery, including idiomatic phrasing like 'a single' (=1) or 'a "
        "dot'/'no run' (=0) — if the draft states or implies a different run count, correct it to "
        "match. If 'dismissal' is false, the draft must not describe or imply the batsman being "
        "dismissed, caught, bowled, stumped, or run out (including a near-miss that still reads as "
        "if it happened) — rewrite it to a clean description of this delivery's actual outcome "
        "instead. Describe only this single delivery. "
        "Respond with only the final sentence — no preamble, no quotes, no explanation of what "
        "you changed.\n\n"
        f"Ground truth: {json.dumps(true_fields)}\n"
        f"Draft commentary: {draft_commentary}"
    )
    try:
        resp = client.chat(
            model=config.COHERE_VERIFY_MODEL,
            messages=[{"role": "user", "content": instruction}],
            temperature=0.3,
        )
        text = resp.message.content[0].text.strip().strip('"')
        return text or None
    except Exception:
        logger.exception("Cohere verification call failed (issue: %s)", issue)
        return None
