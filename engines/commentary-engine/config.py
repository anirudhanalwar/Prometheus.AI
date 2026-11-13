"""Environment-driven configuration for the commentary burger pipeline.

Every external dependency (Ollama host, Cohere key/models) is read here so the
rest of the package never touches os.environ directly.
"""

import os

from dotenv import load_dotenv

load_dotenv()

OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "cricket-commentator")

COHERE_API_KEY = os.environ.get("COHERE_API_KEY", "").strip() or None

# Cheapest Cohere chat-capable models as of this writing — "lite"/"light"
# variants are priced well below the flagship "command-r-plus" tier. Kept
# configurable since Cohere's lineup/pricing changes; verify against
# https://cohere.com/pricing before relying on a default in production.
COHERE_PARSE_MODEL = os.environ.get("COHERE_PARSE_MODEL", "command-r7b-12-2024")
COHERE_VERIFY_MODEL = os.environ.get("COHERE_VERIFY_MODEL", "command-r7b-12-2024")

# Agent 2 sampling params — validated values, see
# engines/slm-commentary/inputformat.md and the project memory on
# hallucination findings. Wicket balls use a lower temperature as a (partial,
# not complete) mitigation for the dismissal failure modes documented there.
NON_WICKET_TEMPERATURE = 0.7
NON_WICKET_TOP_P = 0.9
WICKET_TEMPERATURE = 0.2
WICKET_TOP_P = 0.9

#  (see engines/slm-commentary/inputformat.md's warning against deviating from
# the exact trained system prompt). The two sentences below are a deliberate,
# minimal extension — same precedent as WICKET_SYSTEM_PROMPT's existing
# addition below — targeting only the highest-impact failure mode found in
# live multi-match testing (inventing other players' names). Lower-severity
# categories (milestones, byes, bowler "spells") are deliberately NOT added
# here to avoid piling on more deviation than necessary on a 1.5B model with
# little capacity to generalize past its trained phrasing — those are instead
# caught for free, with no generation-quality risk, by non_llm_filter.py.
SYSTEM_PROMPT = (
    "You are an expert cricket commentator. Provide vivid, accurate, and engaging "
    "ball-by-ball commentary for cricket matches. Describe the action with technical "
    "precision, including details about bowling technique, batting shots, field "
    "placements, and match context. Use appropriate cricket terminology and maintain "
    "the exciting, dynamic tone that cricket fans expect. Your commentary should be "
    "concise yet descriptive, capturing both the action and the atmosphere of the game. "
    "The batsman and bowler named above are the only two players in this delivery — "
    "never mention any other player, fielder, or umpire by name."
)

# Partial mitigation for wicket-ball failure modes (fielder-name fabrication,
# fabricated match results) found in testing — see the project memory
# "project_finetune_deployed_and_hallucination_findings". Not a full fix on
# its own, which is why the non-LLM filter + Agent 3 exist.
WICKET_SYSTEM_PROMPT = (
    SYSTEM_PROMPT
    + " For this delivery the batsman is out. Describe only this single ball. "
    "Do not invent or name any fielder, umpire, or other player who is not the "
    "given bowler or batsman. Do not mention a review, an overturned decision, "
    "or any match result, series outcome, or trophy — this is one delivery, not "
    "the end of the match."
)
