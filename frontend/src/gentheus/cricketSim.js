// Frontend-only port of the backend's real single-innings simulation rules
// (backend/main.py: _split_balls / _resolve_ball / _generate_balls /
// _build_scorecard) — same cricket logic (strike rotation, over-based
// bowler rotation, next-batsman-on-wicket), running entirely client-side so
// Gentheus works without touching the backend or its fixed-XI schema.

const RUN_WORDS = [
  [/\bsix\b/i, 6],
  [/\bfour\b/i, 4],
  [/\bthree\b/i, 3],
  [/\btwo\b/i, 2],
  [/\b(one|single)\b/i, 1],
];

const WICKET_PATTERNS = [
  [/\bbowled\b/i, "bowled"],
  [/\bcaught\b|\bcatch\b/i, "caught"],
  [/\blbw\b/i, "lbw"],
  [/\bstumped\b/i, "stumped"],
  [/\brun[\s-]?out\b/i, "run out"],
  [/\bhit\s+wicket\b/i, "hit wicket"],
  [/\b(is out|'s out|got out|given out|out!)\b/i, "out"],
];

// Exported for progress-bar math only (counting expected deliveries before
// the real backend-driven generation starts) — the actual outcome
// resolution for each line now happens server-side via
// engines/commentary-engine, not via resolveBall() below.
export function splitBalls(rawText) {
  const lines = rawText
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter(Boolean);
  if (lines.length > 1) return lines;
  const parts = rawText
    .trim()
    .split(/(?<=[.!?])\s+/)
    .map((p) => p.trim())
    .filter(Boolean);
  return parts.length ? parts : [rawText.trim()];
}

function resolveBall(line) {
  for (const [pattern, kind] of WICKET_PATTERNS) {
    if (pattern.test(line)) return { runs: 0, isWicket: true, dismissalType: kind };
  }
  for (const [pattern, runs] of RUN_WORDS) {
    if (pattern.test(line)) return { runs, isWicket: false, dismissalType: null };
  }
  return { runs: 0, isWicket: false, dismissalType: null };
}

// batting/bowling XIs: [{ slot_number, name, photo_base64 }], any length >= 2
export function generateBalls(rawText, battingXi, bowlingXi) {
  const bowlers = bowlingXi;
  let strikerIdx = 0;
  let nonStrikerIdx = Math.min(1, battingXi.length - 1);
  let nextInIdx = Math.min(2, battingXi.length);
  let wickets = 0;
  const rows = [];

  const lines = splitBalls(rawText);
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const overNumber = Math.floor(i / 6) + 1;
    const ballInOver = (i % 6) + 1;
    const { runs, isWicket, dismissalType } = resolveBall(line);
    const bowler = bowlers[(overNumber - 1) % bowlers.length];
    const batsman = battingXi[strikerIdx];

    rows.push({
      ball_index: i,
      over_number: overNumber,
      ball_in_over: ballInOver,
      batsman_name: batsman.name,
      batsman_slot: batsman.slot_number,
      bowler_name: bowler.name,
      bowler_slot: bowler.slot_number,
      runs,
      is_wicket: isWicket,
      dismissal_type: dismissalType,
      commentary_text: line,
    });

    if (isWicket) {
      wickets += 1;
      if (nextInIdx < battingXi.length) {
        strikerIdx = nextInIdx;
        nextInIdx += 1;
      }
    } else if (runs % 2 === 1) {
      [strikerIdx, nonStrikerIdx] = [nonStrikerIdx, strikerIdx];
    }

    if (ballInOver === 6) {
      [strikerIdx, nonStrikerIdx] = [nonStrikerIdx, strikerIdx];
    }

    if (wickets >= battingXi.length - 1) break;
  }

  return rows;
}

function displayNames(players) {
  const counts = {};
  for (const p of players) counts[p.name] = (counts[p.name] || 0) + 1;
  const labels = {};
  for (const p of players) {
    labels[p.slot_number] = counts[p.name] > 1 ? `${p.name} (${p.slot_number})` : p.name;
  }
  return labels;
}

export function buildScorecard(team1Name, team2Name, balls, team1Players, team2Players) {
  const batterLabels = displayNames(team1Players);
  const batting = {};
  for (const p of team1Players) {
    batting[p.slot_number] = {
      slot_number: p.slot_number,
      name: batterLabels[p.slot_number],
      photo_url: p.photo_base64 || null,
      runs: 0,
      balls: 0,
      fours: 0,
      sixes: 0,
      out: false,
      how_out: null,
    };
  }
  const team2BySlot = {};
  for (const p of team2Players) team2BySlot[p.slot_number] = p;

  const bowlerLabels = {};
  const bowling = {};
  let totalRuns = 0;
  let totalWickets = 0;

  for (const b of balls) {
    const card = batting[b.batsman_slot];
    card.balls += 1;
    card.runs += b.runs;
    if (b.runs === 4) card.fours += 1;
    if (b.runs === 6) card.sixes += 1;
    if (b.is_wicket) {
      card.out = true;
      card.how_out = b.dismissal_type || "out";
      totalWickets += 1;
    }

    if (!(b.bowler_slot in bowlerLabels)) bowlerLabels[b.bowler_slot] = b.bowler_name;
    if (!bowling[b.bowler_slot]) bowling[b.bowler_slot] = { balls: 0, runsConceded: 0, wickets: 0 };
    const bowler = bowling[b.bowler_slot];
    bowler.balls += 1;
    bowler.runsConceded += b.runs;
    if (b.is_wicket) bowler.wickets += 1;

    totalRuns += b.runs;
  }

  const battingCard = team1Players.map((p) => {
    const c = batting[p.slot_number];
    c.strike_rate = c.balls ? Math.round((100 * c.runs) / c.balls * 10) / 10 : 0;
    c.how_out = c.how_out || (c.balls ? "not out" : "did not bat");
    return c;
  });

  const bowlerCounts = {};
  for (const name of Object.values(bowlerLabels)) bowlerCounts[name] = (bowlerCounts[name] || 0) + 1;

  const bowlingCard = Object.entries(bowling).map(([slot, b]) => {
    const slotNum = Number(slot);
    let name = bowlerLabels[slotNum];
    if (bowlerCounts[name] > 1) name = `${name} (${slotNum})`;
    const overs = Math.floor(b.balls / 6) + (b.balls % 6) / 10;
    const player = team2BySlot[slotNum] || {};
    return {
      name,
      photo_url: player.photo_base64 || null,
      overs: Math.round(overs * 10) / 10,
      runs_conceded: b.runsConceded,
      wickets: b.wickets,
      economy: b.balls ? Math.round((b.runsConceded / (b.balls / 6)) * 100) / 100 : 0,
    };
  });

  const completedBalls = balls.length;
  const oversDisplay = `${Math.floor(completedBalls / 6)}.${completedBalls % 6}`;

  return {
    batting_team: team1Name,
    bowling_team: team2Name,
    total_runs: totalRuns,
    total_wickets: totalWickets,
    overs: oversDisplay,
    batting_card: battingCard,
    bowling_card: bowlingCard,
  };
}
