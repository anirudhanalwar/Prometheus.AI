"""
Builds the canonical Chepauk T20 (IPL) match list for the pitch-image dataset,
scoped to 2015-onward (post red-soil-renovation era — see project notes).

Source of truth: prometheus-ai/public/IPL.csv (already in the repo).
Output: data1/matches.csv — one row per match, with per-match scorecard facts
pulled directly from ball-by-ball data (no scraping involved in this step).
"""
import csv
from pathlib import Path

IPL_CSV = Path(__file__).resolve().parents[3] / "public" / "IPL.csv"
OUT_CSV = Path(__file__).resolve().parents[1] / "matches.csv"

MIN_YEAR = 2015  # post red-soil-renovation cutoff


def is_chepauk(venue: str) -> bool:
    v = venue.lower()
    return "chepauk" in v or "chidambaram" in v


def main():
    matches = {}
    with open(IPL_CSV, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if not is_chepauk(row["venue"]):
                continue
            if int(row["year"]) < MIN_YEAR:
                continue
            mid = row["match_id"]
            m = matches.setdefault(mid, {
                "match_id": mid,
                "date": row["date"],
                "season": row["season"],
                "toss_winner": row["toss_winner"],
                "toss_decision": row["toss_decision"],
                "match_won_by": row["match_won_by"],
                "win_outcome": row["win_outcome"],
                "innings": {},
            })
            inn = row["innings"]
            inn_data = m["innings"].setdefault(inn, {
                "batting_team": row["batting_team"],
                "runs": 0,
                "wickets": 0,
            })
            try:
                inn_data["runs"] = max(inn_data["runs"], int(float(row["team_runs"] or 0)))
            except ValueError:
                pass
            try:
                inn_data["wickets"] = max(inn_data["wickets"], int(float(row["team_wicket"] or 0)))
            except ValueError:
                pass

    rows = []
    for mid, m in sorted(matches.items(), key=lambda x: x[1]["date"]):
        inns = m["innings"]
        inn1 = inns.get("1", {})
        inn2 = inns.get("2", {})
        rows.append({
            "match_id": mid,
            "date": m["date"],
            "season": m["season"],
            "team1": inn1.get("batting_team", ""),
            "team1_runs": inn1.get("runs", ""),
            "team1_wickets": inn1.get("wickets", ""),
            "team2": inn2.get("batting_team", ""),
            "team2_runs": inn2.get("runs", ""),
            "team2_wickets": inn2.get("wickets", ""),
            "toss_winner": m["toss_winner"],
            "toss_decision": m["toss_decision"],
            "match_won_by": m["match_won_by"],
            "win_outcome": m["win_outcome"],
        })

    with open(OUT_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    print(f"Wrote {len(rows)} matches (>= {MIN_YEAR}) to {OUT_CSV}")


if __name__ == "__main__":
    main()
