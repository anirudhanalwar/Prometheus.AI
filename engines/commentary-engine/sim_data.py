"""Synthetic match generator for simulate.py.

Builds raw ball-by-ball text lines covering: clear run-word phrasings, one
genuinely ambiguous phrasing per innings (exercises the Agent-1 Cohere
fallback / honest-dot-ball-default path), and exactly one wicket per innings,
cycling through all six trained dismissal types across the match set so every
type gets exercised at least once.

This is test-data generation only — nothing here is part of the pipeline
itself, which is why it lives separate from the agent modules.
"""

from models import Player

_DISMISSAL_LINES = {
    "bowled": "{bowler} to {batsman}, cleans him up — bowled!",
    "caught": "{bowler} to {batsman}, edges it and caught behind!",
    "lbw": "{bowler} to {batsman}, hits him on the pads, given out lbw!",
    "stumped": "{bowler} to {batsman}, down the track and stumped!",
    "run out": "{bowler} to {batsman}, mix-up in the middle — run out!",
    "hit wicket": "{bowler} to {batsman}, loses his balance — hit wicket!",
}
_DISMISSAL_CYCLE = ["bowled", "caught", "lbw", "stumped", "run out", "hit wicket"]

_NON_WICKET_LINES = [
    "{bowler} to {batsman}, full outside off, driven for four",
    "{bowler} to {batsman}, back of a length, no run",
    "{bowler} to {batsman}, short ball, pulled away for six",
    "{bowler} to {batsman}, on the pads, worked away for a single",
    "{bowler} to {batsman}, good length, defended solidly",
    "{bowler} to {batsman}, tossed up, driven away for two",
    "{bowler} to {batsman}, dug out for three",
]

# Deliberately NOT resolvable by the regex parser (no recognised run/wicket
# word) — this is the honest ambiguous case, used to confirm Agent 1's
# fallback path behaves and is reported, not silently wrong.
_AMBIGUOUS_LINES = [
    "{bowler} to {batsman}, floated up, nudged away for a couple",
    "{bowler} to {batsman}, quick bouncer, ducks well under it",
]

MATCHES = [
    {
        "team1": "Chepauk Kings",
        "team2": "Wankhede Titans",
        "players1": ["Arun Shankar", "Vivek Raman", "Karthik Iyer", "Suresh Pillai", "Deepak Narayan", "Mohan Das"],
        "players2": ["Rohan Patil", "Sameer Kulkarni", "Tushar Jadhav", "Nikhil Sawant", "Yash Bhonsle", "Omkar Shetty"],
    },
    {
        "team1": "Eden Falcons",
        "team2": "Ferozeshah Warriors",
        "players1": ["Soham Ganguly", "Riju Bose", "Abir Chatterjee", "Partha Sarkar", "Sagnik Dutta", "Anik Roy"],
        "players2": ["Harpreet Dhillon", "Gurdeep Sandhu", "Manpreet Sidhu", "Jaskaran Brar", "Amrit Gill", "Ranjit Bajwa"],
    },
    {
        "team1": "Chinnaswamy Strikers",
        "team2": "Rajiv Royals",
        "players1": ["Manjunath Gowda", "Prakash Rao", "Sharath Kumble", "Vinay Hegde", "Chetan Naik", "Girish Shenoy"],
        "players2": ["Ravi Teja", "Siddharth Reddy", "Venkat Chalapathi", "Naveen Kumar", "Sai Kiran", "Hari Krishna"],
    },
    {
        "team1": "Arun Jaitley Blazers",
        "team2": "Narendra Modi Panthers",
        "players1": ["Rajeev Malhotra", "Aakash Khanna", "Varun Chopra", "Dev Bhatia", "Tarun Oberoi", "Sahil Mehra"],
        "players2": ["Keshav Trivedi", "Bhavesh Solanki", "Jignesh Rathod", "Mitul Desai", "Parth Vyas", "Rushabh Shah"],
    },
    {
        "team1": "Chepauk Falcons",
        "team2": "Barabati Blasters",
        "players1": ["Murugan Velu", "Dinesh Karthikeyan", "Senthil Raja", "Bala Subramanian", "Ezhil Vendhan", "Kannan Perumal"],
        "players2": ["Biju Patnaik", "Satya Mohapatra", "Debashish Nayak", "Ranjan Behera", "Ashok Swain", "Pradeep Sahoo"],
    },
    {
        "team1": "Holkar Hurricanes",
        "team2": "Green Park Giants",
        "players1": ["Rajat Verma", "Nitin Saxena", "Abhay Tomar", "Vishal Chauhan", "Gaurav Bisht", "Yogesh Rawat"],
        "players2": ["Imran Siddiqui", "Zaid Ansari", "Faisal Qureshi", "Rehan Shaikh", "Adil Pathan", "Salman Mirza"],
        "overs": 3,
    },
]


def _players(names: list[str]) -> list[Player]:
    return [Player(name=n, slot_number=i + 1) for i, n in enumerate(names)]


def _build_innings_lines(overs: int, dismissal_type: str) -> list[str]:
    lines = []
    ball_count = overs * 6
    non_wicket_pool = _NON_WICKET_LINES + _AMBIGUOUS_LINES
    wicket_ball_pos = ball_count - 2  # near the end, so a few balls follow the wicket too
    for i in range(ball_count):
        if i == wicket_ball_pos:
            lines.append(_DISMISSAL_LINES[dismissal_type])
        else:
            lines.append(non_wicket_pool[i % len(non_wicket_pool)])
    return lines


def build_matches() -> list[dict]:
    """Returns a list of match dicts: team names, both XIs (as Player lists),
    and raw text lines for each of the two innings, with batsman/bowler
    placeholders ({batsman}/{bowler}) left unresolved — run_innings fills
    those in per ball from live rotation state, same as the real app."""
    built = []
    dismissal_idx = 0
    for cfg in MATCHES:
        overs = cfg.get("overs", 2)
        xi1 = _players(cfg["players1"])
        xi2 = _players(cfg["players2"])

        innings1_type = _DISMISSAL_CYCLE[dismissal_idx % len(_DISMISSAL_CYCLE)]
        dismissal_idx += 1
        innings2_type = _DISMISSAL_CYCLE[dismissal_idx % len(_DISMISSAL_CYCLE)]
        dismissal_idx += 1

        built.append(
            {
                "team1": cfg["team1"],
                "team2": cfg["team2"],
                "xi1": xi1,
                "xi2": xi2,
                "overs": overs,
                "innings1_lines": _build_innings_lines(overs, innings1_type),
                "innings2_lines": _build_innings_lines(overs, innings2_type),
                "innings1_dismissal": innings1_type,
                "innings2_dismissal": innings2_type,
            }
        )
    return built
