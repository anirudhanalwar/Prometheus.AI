"""CLI harness: run synthetic matches through the full burger pipeline and
report on commentary quality + pipeline behaviour, so bugs get caught and
fixed in this layer before anything is wired to the frontend.

Usage:
    ./venv/bin/python3 simulate.py
"""

import json
import logging
import sys
import time
from pathlib import Path

import pipeline
import sim_data
from models import BallInput

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("simulate")

OUTPUT_DIR = Path(__file__).parent / "simulation_output"


def run_innings(lines, batting_team, bowling_team, batting_xi, bowling_xi, roster_names):
    striker_idx = 0
    non_striker_idx = min(1, len(batting_xi) - 1)
    next_in_idx = min(2, len(batting_xi))
    wickets = 0
    results = []

    for i, line in enumerate(lines):
        over_number, ball_in_over = i // 6 + 1, i % 6 + 1
        bowler = bowling_xi[(over_number - 1) % len(bowling_xi)]
        batsman = batting_xi[striker_idx]

        ball = BallInput(
            ball_index=i,
            over_number=over_number,
            ball_in_over=ball_in_over,
            raw_text=line.format(bowler=bowler.name, batsman=batsman.name),
            batting_team=batting_team,
            bowling_team=bowling_team,
            batsman=batsman,
            bowler=bowler,
        )
        result = pipeline.process_ball(ball, roster_names)
        results.append(result)

        outcome = result.outcome
        if outcome.is_wicket:
            wickets += 1
            if next_in_idx < len(batting_xi):
                striker_idx = next_in_idx
                next_in_idx += 1
        elif outcome.runs % 2 == 1:
            striker_idx, non_striker_idx = non_striker_idx, striker_idx

        if ball_in_over == 6:
            striker_idx, non_striker_idx = non_striker_idx, striker_idx

        if wickets >= len(batting_xi) - 1:
            break

    return results


def render_result_line(r) -> str:
    tag = "WICKET" if r.outcome.is_wicket else f"{r.outcome.runs} run(s)"
    flag_str = f"  [FLAGS: {'; '.join(r.flags)}]" if r.flags else ""
    draft_str = f"\n    draft (pre-correction): \"{r.draft_text}\"" if r.draft_text else ""
    return (
        f"  {r.ball.over_number}.{r.ball.ball_in_over}  {r.ball.bowler.name} to {r.ball.batsman.name}  "
        f"[{tag}] [{' -> '.join(r.stages)}]\n"
        f"    \"{r.commentary_text}\"{flag_str}{draft_str}"
    )


def main():
    OUTPUT_DIR.mkdir(exist_ok=True)
    matches = sim_data.build_matches()

    all_results = []
    text_report = []
    start = time.time()

    for m_idx, match in enumerate(matches, start=1):
        roster_names = [p.name for p in match["xi1"]] + [p.name for p in match["xi2"]]
        header = f"=== Match {m_idx}: {match['team1']} vs {match['team2']} ({match['overs']} overs/innings) ==="
        print(header)
        text_report.append(header)

        inn1_header = f"-- Innings 1: {match['team1']} batting, {match['team2']} bowling (true dismissal: {match['innings1_dismissal']}) --"
        print(inn1_header)
        text_report.append(inn1_header)
        inn1_results = run_innings(
            match["innings1_lines"], match["team1"], match["team2"], match["xi1"], match["xi2"], roster_names
        )
        for r in inn1_results:
            line = render_result_line(r)
            print(line)
            text_report.append(line)

        inn2_header = f"-- Innings 2: {match['team2']} batting, {match['team1']} bowling (true dismissal: {match['innings2_dismissal']}) --"
        print(inn2_header)
        text_report.append(inn2_header)
        inn2_results = run_innings(
            match["innings2_lines"], match["team2"], match["team1"], match["xi2"], match["xi1"], roster_names
        )
        for r in inn2_results:
            line = render_result_line(r)
            print(line)
            text_report.append(line)

        print()
        text_report.append("")
        all_results.extend(inn1_results)
        all_results.extend(inn2_results)

    elapsed = time.time() - start

    # --- QA summary ---
    total = len(all_results)
    agent1_sources = {}
    for r in all_results:
        agent1_sources[r.outcome.source] = agent1_sources.get(r.outcome.source, 0) + 1

    wicket_results = [r for r in all_results if r.outcome.is_wicket]
    filtered = [r for r in wicket_results if any("filter:flagged" in s for s in r.stages)]
    agent3_resolutions = {}
    for r in wicket_results:
        for s in r.stages:
            if s.startswith("agent3:"):
                res = s.split(":", 1)[1]
                agent3_resolutions[res] = agent3_resolutions.get(res, 0) + 1

    empty_or_short = [r for r in all_results if len(r.commentary_text.split()) < 3]
    unresolved_flags = [r for r in all_results if r.flags and not any(s.startswith("agent3:") for s in r.stages)]

    summary_lines = [
        "=== QA SUMMARY ===",
        f"Total balls processed: {total}",
        f"Agent 1 outcome source breakdown: {agent1_sources}",
        f"Wicket balls: {len(wicket_results)} (dismissal types covered: {sorted({r.outcome.dismissal_type for r in wicket_results})})",
        f"Wicket balls the non-LLM filter flagged: {len(filtered)}",
        f"Agent 3 resolutions: {agent3_resolutions}",
        f"Suspiciously short commentary (<3 words): {len(empty_or_short)}",
        f"Flagged but never resolved by Agent 3 (should be 0 if pipeline wiring is correct): {len(unresolved_flags)}",
        f"Wall time: {elapsed:.1f}s for {total} balls ({elapsed / max(total, 1):.2f}s/ball)",
    ]
    for line in summary_lines:
        print(line)
    text_report.extend(summary_lines)

    if empty_or_short:
        print("\nBUG CANDIDATES — suspiciously short commentary:")
        for r in empty_or_short:
            print(f"  ball {r.ball.ball_index} ({r.ball.batting_team}): {r.stages} -> {r.commentary_text!r}")

    if unresolved_flags:
        print("\nBUG — filter flagged an issue that never reached Agent 3:")
        for r in unresolved_flags:
            print(f"  ball {r.ball.ball_index}: {r.flags} stages={r.stages}")

    (OUTPUT_DIR / "report.txt").write_text("\n".join(text_report), encoding="utf-8")
    (OUTPUT_DIR / "report.json").write_text(
        json.dumps(
            [
                {
                    "ball_index": r.ball.ball_index,
                    "over": f"{r.ball.over_number}.{r.ball.ball_in_over}",
                    "batting_team": r.ball.batting_team,
                    "bowling_team": r.ball.bowling_team,
                    "batsman": r.ball.batsman.name,
                    "bowler": r.ball.bowler.name,
                    "raw_text": r.ball.raw_text,
                    "runs": r.outcome.runs,
                    "is_wicket": r.outcome.is_wicket,
                    "dismissal_type": r.outcome.dismissal_type,
                    "commentary": r.commentary_text,
                    "draft_text": r.draft_text,
                    "stages": r.stages,
                    "flags": r.flags,
                }
                for r in all_results
            ],
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"\nFull report written to {OUTPUT_DIR / 'report.txt'} and report.json")

    return 1 if (empty_or_short or unresolved_flags) else 0


if __name__ == "__main__":
    sys.exit(main())
