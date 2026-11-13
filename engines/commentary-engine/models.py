"""Shared data shapes passed between pipeline stages."""

from dataclasses import dataclass, field


@dataclass
class Player:
    name: str
    slot_number: int


@dataclass
class BallInput:
    """One delivery as known from deterministic match/rotation state, before
    any outcome (runs/wicket) has been resolved from the raw text line."""

    ball_index: int
    over_number: int
    ball_in_over: int
    raw_text: str
    batting_team: str
    bowling_team: str
    batsman: Player
    bowler: Player


@dataclass
class BallOutcome:
    runs: int
    is_wicket: bool
    dismissal_type: str  # "none" when is_wicket is False
    source: str  # "regex" | "cohere" | "cohere_unavailable_fallback"


@dataclass
class CommentaryResult:
    ball: BallInput
    outcome: BallOutcome
    commentary_text: str
    stages: list = field(default_factory=list)  # audit trail, e.g. ["agent1:regex", "agent2:slm", "filter:ok"]
    flags: list = field(default_factory=list)  # non-fatal issues noticed along the way
    draft_text: str | None = None  # the pre-correction Agent 2 output, only set when it differs from the final text
