import sys
from pathlib import Path
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator

from db import db_cursor
from photo_matcher import is_overseas_player, match_player_photo
from ipl_teams_seed import IPL_TEAMS, TEAM_CODES

# The pitch-classification CNN/YOLO engine lives in its own top-level folder
# (not inside backend/), so it isn't a local sibling import.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "engines" / "pitch-classification"))
from pitch_detector import NoPitchDetectedError, assert_pitch_present
from pitch_model import decode_data_url, predict_image

SQUAD_SIZE = 25
XI_SIZE = 11
Role = Literal["Batter", "Bowler", "All-Rounder", "Wicketkeeper-Batter"]
InjuryStatus = Literal["Fit", "Injured", "Doubtful"]

app = FastAPI(title="Prometheus.AI Squad API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class Player(BaseModel):
    slot_number: int = Field(ge=1, le=SQUAD_SIZE)
    name: str = Field(min_length=1, max_length=100)
    role: Role
    is_captain: bool = False
    is_vice_captain: bool = False
    is_wicketkeeper: bool = False
    is_foreign: bool = False
    injury_status: InjuryStatus = "Fit"
    replacement_name: Optional[str] = None
    coach_note: Optional[str] = None

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Player name cannot be blank")
        return v


class SquadPayload(BaseModel):
    team_name: str = Field(min_length=1, max_length=100)
    players: list[Player]

    @field_validator("team_name")
    @classmethod
    def strip_team_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Team name cannot be blank")
        return v

    @field_validator("players")
    @classmethod
    def validate_players(cls, players: list[Player]) -> list[Player]:
        if len(players) != SQUAD_SIZE:
            raise ValueError(f"Squad must contain exactly {SQUAD_SIZE} players")

        slots = sorted(p.slot_number for p in players)
        if slots != list(range(1, SQUAD_SIZE + 1)):
            raise ValueError("Slot numbers must be unique, covering 1 through 25")

        captains = sum(p.is_captain for p in players)
        vice_captains = sum(p.is_vice_captain for p in players)
        wicketkeepers = sum(p.is_wicketkeeper for p in players)

        if captains > 1:
            raise ValueError("Only one player can be marked as Captain")
        if vice_captains > 1:
            raise ValueError("Only one player can be marked as Vice-Captain")
        if wicketkeepers < 1:
            raise ValueError("At least one player must be marked as Wicketkeeper")

        return players


class NewTeamPayload(BaseModel):
    team_name: str = Field(min_length=1, max_length=100)

    @field_validator("team_name")
    @classmethod
    def strip_team_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Team name cannot be blank")
        return v


class ActiveOppositionPayload(BaseModel):
    team_id: int


class PitchImagePayload(BaseModel):
    image_base64: str = Field(min_length=1)


class LineupPayload(BaseModel):
    xi: list[int] = Field(min_length=XI_SIZE, max_length=XI_SIZE)
    bench: list[int]
    impact_player: Optional[int] = None

    @field_validator("xi")
    @classmethod
    def xi_unique(cls, v: list[int]) -> list[int]:
        if len(set(v)) != len(v):
            raise ValueError("Starting XI slot numbers must be unique")
        return v


def _fetch_players(cursor, squad_id: int) -> list[dict]:
    cursor.execute(
        """
        SELECT id, slot_number, name, role, is_captain, is_vice_captain,
               is_wicketkeeper, is_foreign, injury_status, replacement_name, coach_note,
               photo_url, matched_player_name, in_starting_xi, xi_order, is_impact_player
        FROM players
        WHERE squad_id = %s
        ORDER BY slot_number
        """,
        (squad_id,),
    )
    players = cursor.fetchall()
    for p in players:
        p["is_captain"] = bool(p["is_captain"])
        p["is_vice_captain"] = bool(p["is_vice_captain"])
        p["is_wicketkeeper"] = bool(p["is_wicketkeeper"])
        p["is_foreign"] = bool(p["is_foreign"])
        p["in_starting_xi"] = bool(p["in_starting_xi"])
        p["is_impact_player"] = bool(p["is_impact_player"])

        # Re-run matching against the current matcher. Catches rows saved
        # before matching existed (NULL photo_url) and rows matched by an
        # older, looser version of the matcher (wrong photo_url).
        matched_name, photo_url = match_player_photo(p["name"])
        if photo_url != p["photo_url"] or matched_name != p["matched_player_name"]:
            cursor.execute(
                "UPDATE players SET photo_url = %s, matched_player_name = %s WHERE id = %s",
                (photo_url, matched_name, p["id"]),
            )
            p["photo_url"] = photo_url
            p["matched_player_name"] = matched_name

        # Self-heal the overseas flag the same way: a recognized non-Indian
        # player is always flagged, even if the "OS" toggle was never
        # clicked when the squad was typed in by hand (e.g. a hand-entered
        # "own" squad, unlike the pre-seeded IPL rosters). Never flips a
        # confirmed-foreign flag back off — only strengthens it.
        if not p["is_foreign"] and is_overseas_player(p["name"]):
            cursor.execute("UPDATE players SET is_foreign = TRUE WHERE id = %s", (p["id"],))
            p["is_foreign"] = True

        del p["id"]

    return players


def _replace_players(cursor, squad_id: int, players: list[Player]) -> None:
    # Editing team details (via the squad form) deletes and reinserts every
    # row. The starting-XI/bench arrangement lives on these same rows, so it
    # has to be captured by slot_number beforehand and carried forward —
    # otherwise every "Save Squad" click would silently wipe the lineup.
    cursor.execute(
        "SELECT slot_number, in_starting_xi, xi_order, is_impact_player FROM players WHERE squad_id = %s",
        (squad_id,),
    )
    xi_by_slot = {
        r["slot_number"]: (r["in_starting_xi"], r["xi_order"], r["is_impact_player"])
        for r in cursor.fetchall()
    }

    cursor.execute("DELETE FROM players WHERE squad_id = %s", (squad_id,))

    rows = []
    for p in players:
        matched_name, photo_url = match_player_photo(p.name)
        in_starting_xi, xi_order, is_impact_player = xi_by_slot.get(p.slot_number, (False, None, False))
        is_foreign = p.is_foreign or is_overseas_player(p.name)
        rows.append(
            (
                squad_id,
                p.slot_number,
                p.name,
                p.role,
                p.is_captain,
                p.is_vice_captain,
                p.is_wicketkeeper,
                is_foreign,
                p.injury_status,
                p.replacement_name,
                p.coach_note,
                photo_url,
                matched_name,
                in_starting_xi,
                xi_order,
                is_impact_player,
            )
        )

    cursor.executemany(
        """
        INSERT INTO players (
            squad_id, slot_number, name, role, is_captain, is_vice_captain,
            is_wicketkeeper, is_foreign, injury_status, replacement_name, coach_note,
            photo_url, matched_player_name, in_starting_xi, xi_order, is_impact_player
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        rows,
    )


def _save_lineup(cursor, squad_id: int, payload: LineupPayload) -> None:
    cursor.execute("SELECT slot_number FROM players WHERE squad_id = %s", (squad_id,))
    valid_slots = {r["slot_number"] for r in cursor.fetchall()}
    for slot in payload.xi + payload.bench:
        if slot not in valid_slots:
            raise HTTPException(status_code=400, detail=f"Unknown slot number: {slot}")
    if payload.impact_player is not None:
        if payload.impact_player not in valid_slots:
            raise HTTPException(status_code=400, detail=f"Unknown slot number: {payload.impact_player}")
        if payload.impact_player in payload.xi:
            raise HTTPException(status_code=400, detail="Impact Player must not also be in the Playing XI")

    cursor.execute("UPDATE players SET in_starting_xi = FALSE, xi_order = NULL WHERE squad_id = %s", (squad_id,))
    cursor.executemany(
        "UPDATE players SET in_starting_xi = TRUE, xi_order = %s WHERE squad_id = %s AND slot_number = %s",
        [(order, squad_id, slot) for order, slot in enumerate(payload.xi)],
    )

    cursor.execute("UPDATE players SET is_impact_player = FALSE WHERE squad_id = %s", (squad_id,))
    if payload.impact_player is not None:
        cursor.execute(
            "UPDATE players SET is_impact_player = TRUE WHERE squad_id = %s AND slot_number = %s",
            (squad_id, payload.impact_player),
        )


def _get_opposition_squad(cursor, uid: str, team_id: int) -> dict:
    cursor.execute(
        "SELECT id, team_name FROM squads WHERE id = %s AND firebase_uid = %s AND squad_type = 'opposition'",
        (team_id, uid),
    )
    squad = cursor.fetchone()
    if not squad:
        raise HTTPException(status_code=404, detail="Team not found")
    return squad


@app.get("/health")
def health():
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Own squad — unchanged behaviour, exactly one per account.
# ---------------------------------------------------------------------------


@app.get("/api/squad/{uid}/own")
def get_own_squad(uid: str):
    with db_cursor() as cursor:
        cursor.execute(
            "SELECT id, team_name FROM squads WHERE firebase_uid = %s AND squad_type = 'own'",
            (uid,),
        )
        squad = cursor.fetchone()
        if not squad:
            return {"team_name": "", "players": []}

        players = _fetch_players(cursor, squad["id"])
        return {"team_name": squad["team_name"], "players": players}


@app.put("/api/squad/{uid}/own")
def save_own_squad(uid: str, payload: SquadPayload):
    try:
        with db_cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO squads (firebase_uid, squad_type, team_name)
                VALUES (%s, 'own', %s)
                ON DUPLICATE KEY UPDATE team_name = VALUES(team_name)
                """,
                (uid, payload.team_name),
            )
            cursor.execute(
                "SELECT id FROM squads WHERE firebase_uid = %s AND squad_type = 'own'",
                (uid,),
            )
            squad_id = cursor.fetchone()["id"]
            _replace_players(cursor, squad_id, payload.players)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return {"status": "saved"}


@app.put("/api/squad/{uid}/own/lineup")
def save_own_lineup(uid: str, payload: LineupPayload):
    with db_cursor() as cursor:
        cursor.execute(
            "SELECT id FROM squads WHERE firebase_uid = %s AND squad_type = 'own'",
            (uid,),
        )
        squad = cursor.fetchone()
        if not squad:
            raise HTTPException(status_code=404, detail="Squad not found")
        _save_lineup(cursor, squad["id"], payload)
    return {"status": "saved"}


# Picking "Our Team" on the Match Setup page copies that franchise's already
# seeded roster (from this account's opposition library — see /api/all-teams)
# into the single "own" squad row, the same way /api/active-opposition points
# at an opposition squad. Own has no such pointer table, so this copies the
# player rows outright rather than just recording a reference.
@app.put("/api/squad/{uid}/own/from-team/{team_id}")
def set_own_squad_from_team(uid: str, team_id: int):
    with db_cursor() as cursor:
        source_squad = _get_opposition_squad(cursor, uid, team_id)
        source_players = _fetch_players(cursor, source_squad["id"])

        cursor.execute(
            """
            INSERT INTO squads (firebase_uid, squad_type, team_name)
            VALUES (%s, 'own', %s)
            ON DUPLICATE KEY UPDATE team_name = VALUES(team_name)
            """,
            (uid, source_squad["team_name"]),
        )
        cursor.execute(
            "SELECT id FROM squads WHERE firebase_uid = %s AND squad_type = 'own'",
            (uid,),
        )
        own_squad_id = cursor.fetchone()["id"]

        cursor.execute("DELETE FROM players WHERE squad_id = %s", (own_squad_id,))
        cursor.executemany(
            """
            INSERT INTO players (
                squad_id, slot_number, name, role, is_captain, is_vice_captain,
                is_wicketkeeper, is_foreign, injury_status, replacement_name, coach_note,
                photo_url, matched_player_name, in_starting_xi, xi_order, is_impact_player
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            [
                (
                    own_squad_id,
                    p["slot_number"],
                    p["name"],
                    p["role"],
                    p["is_captain"],
                    p["is_vice_captain"],
                    p["is_wicketkeeper"],
                    p["is_foreign"],
                    p["injury_status"],
                    p["replacement_name"],
                    p["coach_note"],
                    p["photo_url"],
                    p["matched_player_name"],
                    p["in_starting_xi"],
                    p["xi_order"],
                    p["is_impact_player"],
                )
                for p in source_players
            ],
        )

    return {"status": "saved", "team_name": source_squad["team_name"]}


# ---------------------------------------------------------------------------
# Opposition teams — a per-account library, any number of teams.
# ---------------------------------------------------------------------------


@app.get("/api/opposition-teams/{uid}")
def list_opposition_teams(uid: str):
    with db_cursor() as cursor:
        cursor.execute(
            """
            SELECT s.id, s.team_name, COUNT(p.id) AS player_count
            FROM squads s
            LEFT JOIN players p ON p.squad_id = s.id
            WHERE s.firebase_uid = %s AND s.squad_type = 'opposition'
            GROUP BY s.id, s.team_name, s.created_at
            ORDER BY s.created_at ASC
            """,
            (uid,),
        )
        return cursor.fetchall()


@app.post("/api/opposition-teams/{uid}")
def create_opposition_team(uid: str, payload: NewTeamPayload):
    with db_cursor() as cursor:
        cursor.execute(
            "INSERT INTO squads (firebase_uid, squad_type, team_name) VALUES (%s, 'opposition', %s)",
            (uid, payload.team_name),
        )
        return {"id": cursor.lastrowid, "team_name": payload.team_name}


@app.get("/api/opposition-teams/{uid}/{team_id}")
def get_opposition_team(uid: str, team_id: int):
    with db_cursor() as cursor:
        squad = _get_opposition_squad(cursor, uid, team_id)
        players = _fetch_players(cursor, squad["id"])
        return {"team_name": squad["team_name"], "players": players}


@app.put("/api/opposition-teams/{uid}/{team_id}")
def save_opposition_team(uid: str, team_id: int, payload: SquadPayload):
    try:
        with db_cursor() as cursor:
            squad = _get_opposition_squad(cursor, uid, team_id)
            cursor.execute(
                "UPDATE squads SET team_name = %s WHERE id = %s",
                (payload.team_name, squad["id"]),
            )
            _replace_players(cursor, squad["id"], payload.players)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return {"status": "saved"}


@app.delete("/api/opposition-teams/{uid}/{team_id}")
def delete_opposition_team(uid: str, team_id: int):
    with db_cursor() as cursor:
        squad = _get_opposition_squad(cursor, uid, team_id)
        cursor.execute("DELETE FROM squads WHERE id = %s", (squad["id"],))
    return {"status": "deleted"}


@app.put("/api/opposition-teams/{uid}/{team_id}/lineup")
def save_opposition_lineup(uid: str, team_id: int, payload: LineupPayload):
    with db_cursor() as cursor:
        squad = _get_opposition_squad(cursor, uid, team_id)
        _save_lineup(cursor, squad["id"], payload)
    return {"status": "saved"}


# ---------------------------------------------------------------------------
# All Squads — the 10 real IPL franchises, seeded once per account into that
# account's opposition library (full roster + logo crest), then editable and
# pickable exactly like any other opposition team.
# ---------------------------------------------------------------------------


@app.get("/api/all-teams/{uid}")
def list_all_teams(uid: str):
    with db_cursor() as cursor:
        cursor.execute(
            "SELECT id, team_name FROM squads WHERE firebase_uid = %s AND squad_type = 'opposition'",
            (uid,),
        )
        existing = {row["team_name"]: row["id"] for row in cursor.fetchall()}

        result = []
        for team in IPL_TEAMS:
            name = team["team_name"]
            if name not in existing:
                cursor.execute(
                    "INSERT INTO squads (firebase_uid, squad_type, team_name) VALUES (%s, 'opposition', %s)",
                    (uid, name),
                )
                squad_id = cursor.lastrowid
                rows = []
                for i, p in enumerate(team["players"], start=1):
                    matched_name, photo_url = match_player_photo(p["name"])
                    rows.append(
                        (
                            squad_id,
                            i,
                            p["name"],
                            p["role"],
                            p["is_captain"],
                            p["is_vice_captain"],
                            p["is_wicketkeeper"],
                            p["is_foreign"],
                            p["injury_status"],
                            p["replacement_name"],
                            p["coach_note"],
                            photo_url,
                            matched_name,
                        )
                    )
                cursor.executemany(
                    """
                    INSERT INTO players (
                        squad_id, slot_number, name, role, is_captain, is_vice_captain,
                        is_wicketkeeper, is_foreign, injury_status, replacement_name, coach_note,
                        photo_url, matched_player_name
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    rows,
                )
            else:
                squad_id = existing[name]

            result.append({"id": squad_id, "team_name": name, "code": TEAM_CODES[name]})

        return result


# ---------------------------------------------------------------------------
# Active opposition — which library team is currently shown in the workspace.
# ---------------------------------------------------------------------------


@app.get("/api/active-opposition/{uid}")
def get_active_opposition(uid: str):
    with db_cursor() as cursor:
        cursor.execute(
            """
            SELECT sq.id, sq.team_name
            FROM opposition_selection sel
            JOIN squads sq ON sq.id = sel.squad_id
            WHERE sel.firebase_uid = %s
            """,
            (uid,),
        )
        squad = cursor.fetchone()
        if not squad:
            return {"team_id": None, "team_name": "", "players": []}

        players = _fetch_players(cursor, squad["id"])
        return {"team_id": squad["id"], "team_name": squad["team_name"], "players": players}


@app.put("/api/active-opposition/{uid}")
def set_active_opposition(uid: str, payload: ActiveOppositionPayload):
    with db_cursor() as cursor:
        _get_opposition_squad(cursor, uid, payload.team_id)
        cursor.execute(
            """
            INSERT INTO opposition_selection (firebase_uid, squad_id)
            VALUES (%s, %s)
            ON DUPLICATE KEY UPDATE squad_id = VALUES(squad_id)
            """,
            (uid, payload.team_id),
        )
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Pitch image analysis — two stages, both our own trained models, no LLM:
# 1. pitch_detector (YOLOv8-nano) checks a pitch is actually present in the
#    uploaded photo (gate only — see assert_pitch_present's docstring for
#    why its crop isn't fed to the classifier).
# 2. pitch_model (MobileNetV3) classifies the full photo and returns its
#    raw prediction (class + confidence + per-class probabilities).
# If no pitch is found, this returns an error rather than guessing on a
# photo that isn't actually a pitch.
# ---------------------------------------------------------------------------


@app.post("/api/pitch-analysis")
def pitch_analysis(payload: PitchImagePayload):
    try:
        image = decode_data_url(payload.image_base64)
        assert_pitch_present(image)
        return predict_image(image)
    except NoPitchDetectedError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except (ValueError, OSError) as exc:
        raise HTTPException(status_code=400, detail=f"Could not read that image: {exc}") from exc
