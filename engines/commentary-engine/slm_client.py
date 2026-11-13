"""Agent 2 — Centre Patty: the fine-tuned commentary SLM, served by Ollama.

Builds the exact rigid template string the model was fine-tuned on (see
engines/slm-commentary/inputformat.md — deviating from this measurably
degrades output) and calls the local Ollama REST API directly, per the
deployment notes in the project memory (pass `system`/`prompt` as separate
fields so Ollama's chat template wraps them correctly; never hand-construct
the <|im_start|> wrapping).
"""

import logging

import requests

import config
from models import BallInput, BallOutcome

logger = logging.getLogger(__name__)


def build_template(ball: BallInput, outcome: BallOutcome) -> str:
    return (
        f"batting team is {ball.batting_team} "
        f"bowling team is {ball.bowling_team} "
        f"total runs on delivery is {outcome.runs} "
        f"bowler name is {ball.bowler.name} "
        f"batsman name is {ball.batsman.name} "
        f"dismissal is {'True' if outcome.is_wicket else 'False'} "
        f"dismissal type is {outcome.dismissal_type}"
    )


class SlmUnavailableError(RuntimeError):
    pass


def generate_commentary(ball: BallInput, outcome: BallOutcome) -> str:
    prompt = build_template(ball, outcome)
    if outcome.is_wicket:
        system_prompt = config.WICKET_SYSTEM_PROMPT
        temperature, top_p = config.WICKET_TEMPERATURE, config.WICKET_TOP_P
    else:
        system_prompt = config.SYSTEM_PROMPT
        temperature, top_p = config.NON_WICKET_TEMPERATURE, config.NON_WICKET_TOP_P

    try:
        resp = requests.post(
            f"{config.OLLAMA_HOST}/api/generate",
            json={
                "model": config.OLLAMA_MODEL,
                "system": system_prompt,
                "prompt": prompt,
                "stream": False,
                "options": {"temperature": temperature, "top_p": top_p},
            },
            timeout=60,
        )
        resp.raise_for_status()
        text = resp.json().get("response", "").strip()
        if not text:
            raise SlmUnavailableError("Ollama returned an empty response")
        return text
    except requests.RequestException as exc:
        logger.error("Ollama call failed (is `ollama serve` running and is %r pulled?): %s", config.OLLAMA_MODEL, exc)
        raise SlmUnavailableError(str(exc)) from exc
