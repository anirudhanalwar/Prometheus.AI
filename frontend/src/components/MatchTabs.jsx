import { useMemo, useState } from "react";
import "./matchTabs.css";

const TABS = ["Summary", "Scorecard", "Commentary"];

function initials(name) {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join("");
}

function Avatar({ name, photoUrl, size = "md" }) {
  const [failed, setFailed] = useState(false);
  return photoUrl && !failed ? (
    <img src={photoUrl} alt="" className={`mt-avatar mt-avatar-${size}`} onError={() => setFailed(true)} />
  ) : (
    <div className={`mt-avatar mt-avatar-${size} mt-avatar-fallback`}>{initials(name)}</div>
  );
}

function tagFor(ball) {
  if (ball.is_wicket) return { text: "WICKET", cls: "mt-tag-wicket" };
  if (ball.runs === 6) return { text: "SIX", cls: "mt-tag-six" };
  if (ball.runs === 4) return { text: "FOUR", cls: "mt-tag-four" };
  if (ball.runs === 0) return { text: "DOT", cls: "mt-tag-dot" };
  return { text: `${ball.runs} RUN${ball.runs > 1 ? "S" : ""}`, cls: "mt-tag-run" };
}

function fallOfWickets(balls) {
  let score = 0;
  let wickets = 0;
  const events = [];
  for (const b of balls) {
    score += b.runs;
    if (b.is_wicket) {
      wickets += 1;
      events.push({ score, wickets, batsman: b.batsman_name, over: `${b.over_number}.${b.ball_in_over}` });
    }
  }
  return events;
}

// New matches carry a real `innings` array (one entry per side's batting
// effort). Older saved matches only have the flat single-innings fields —
// wrap those in a one-entry innings array so every tab below can read a
// single shape regardless of when the match was generated.
export function normalizeInnings(match) {
  if (match.innings && match.innings.length) return match.innings;
  return [
    {
      battingTeam: match.team1_name,
      bowlingTeam: match.team2_name,
      balls: match.balls,
      batting_card: match.batting_card,
      bowling_card: match.bowling_card,
      total_runs: match.total_runs,
      total_wickets: match.total_wickets,
      overs: match.overs,
    },
  ];
}

function resultText(team1, inn1, team2, inn2) {
  if (inn1.total_runs === inn2.total_runs) return "Match tied";
  const team1Won = inn1.total_runs > inn2.total_runs;
  const margin = Math.abs(inn1.total_runs - inn2.total_runs);
  return `${team1Won ? team1 : team2} won by ${margin} run${margin === 1 ? "" : "s"}`;
}

function ScoreStrip({ match, innings }) {
  const inn1 = innings[0];
  const inn2 = innings[1];

  return (
    <div className="mt-scorestrip">
      <div className="mt-scorestrip-side">
        <span className="mt-crest">{initials(match.team1_name)}</span>
        <div className="mt-scorestrip-info">
          <span className="mt-scorestrip-name">{match.team1_name}</span>
          <span className="mt-scorestrip-score">
            {inn1.total_runs}/{inn1.total_wickets} <small>({inn1.overs} ov)</small>
          </span>
        </div>
      </div>

      <div className="mt-scorestrip-mid">
        {inn2
          ? resultText(match.team1_name, inn1, match.team2_name, inn2)
          : `${match.team1_name} posted ${inn1.total_runs}/${inn1.total_wickets}`}
      </div>

      <div className="mt-scorestrip-side mt-scorestrip-side-right">
        <div className="mt-scorestrip-info mt-scorestrip-info-right">
          <span className="mt-scorestrip-name">{match.team2_name}</span>
          <span className="mt-scorestrip-score">
            {inn2 ? (
              <>{inn2.total_runs}/{inn2.total_wickets} <small>({inn2.overs} ov)</small></>
            ) : (
              <span className="mt-scorestrip-score-muted">Bowled</span>
            )}
          </span>
        </div>
        <span className="mt-crest mt-crest-muted">{initials(match.team2_name)}</span>
      </div>
    </div>
  );
}

function SummaryTab({ innings }) {
  const allBatting = innings.flatMap((inn) => inn.batting_card);
  const allBowling = innings.flatMap((inn) => inn.bowling_card);
  const topBatter = [...allBatting].sort((a, b) => b.runs - a.runs)[0];
  const topBatters = [...allBatting].sort((a, b) => b.runs - a.runs).slice(0, 4);
  const topBowlers = [...allBowling].sort((a, b) => b.wickets - a.wickets || a.economy - b.economy).slice(0, 4);

  return (
    <div className="mt-summary">
      {topBatter && (
        <div className="mt-highlight">
          <div className="mt-highlight-info">
            <span className="mt-highlight-label">Player of the Match</span>
            <span className="mt-highlight-name">{topBatter.name}</span>
            <span className="mt-highlight-stat">{topBatter.runs} ({topBatter.balls})</span>
          </div>
          <Avatar name={topBatter.name} photoUrl={topBatter.photo_url} size="lg" />
        </div>
      )}

      <div className="mt-summary-cols">
        <div className="mt-summary-col">
          <h3 className="mt-summary-col-heading">Top Batters</h3>
          {topBatters.map((b, i) => (
            <div key={i} className="mt-summary-row">
              <Avatar name={b.name} photoUrl={b.photo_url} />
              <div className="mt-summary-row-info">
                <span className="mt-summary-row-name">{b.name}</span>
                <span className="mt-summary-row-stat">{b.runs} ({b.balls})</span>
              </div>
            </div>
          ))}
        </div>

        <div className="mt-summary-col">
          <h3 className="mt-summary-col-heading">Top Bowlers</h3>
          {topBowlers.map((b, i) => (
            <div key={i} className="mt-summary-row">
              <Avatar name={b.name} photoUrl={b.photo_url} />
              <div className="mt-summary-row-info">
                <span className="mt-summary-row-name">{b.name}</span>
                <span className="mt-summary-row-stat">{b.wickets}/{b.runs_conceded} ({b.overs})</span>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

function InningsCard({ team, totalRuns, totalWickets, overs, battingCard, fow }) {
  return (
    <div className="mt-innings">
      <div className="mt-innings-head">
        <span className="mt-innings-team">{team} · Batting</span>
        <span className="mt-innings-score">
          {totalRuns}/{totalWickets} <span className="mt-innings-overs">({overs} ov)</span>
        </span>
      </div>

      <div className="mt-table">
        <div className="mt-table-head">
          <span className="mt-table-head-label">Batter</span>
          <div className="mt-table-cols">
            <span>R</span><span>B</span><span>4s</span><span>6s</span><span>SR</span>
          </div>
        </div>
        {battingCard.map((b) => (
          <div className="mt-player-row" key={b.name}>
            <Avatar name={b.name} photoUrl={b.photo_url} />
            <div className="mt-player-row-info">
              <div className="mt-player-row-name">{b.name}</div>
              <div className="mt-player-row-sub">{b.how_out}</div>
            </div>
            <div className="mt-table-cols mt-player-row-stats">
              <span>{b.runs}</span><span>{b.balls}</span><span>{b.fours}</span><span>{b.sixes}</span><span>{b.strike_rate}</span>
            </div>
          </div>
        ))}
      </div>

      <div className="mt-innings-total-row">
        <span>Total</span>
        <span>{totalRuns}/{totalWickets} <span className="mt-innings-overs">({overs} ov)</span></span>
      </div>

      {fow.length > 0 && (
        <div className="mt-fow">
          <span className="mt-fow-label">Fall of wickets</span>
          <span className="mt-fow-list">
            {fow.map((f, i) => (
              <span key={i} className="mt-fow-item">
                {f.score}/{f.wickets} <span className="mt-fow-item-sub">({f.batsman}, {f.over} ov)</span>
                {i < fow.length - 1 ? " · " : ""}
              </span>
            ))}
          </span>
        </div>
      )}
    </div>
  );
}

function BowlingCard({ team, bowlingCard }) {
  return (
    <div className="mt-innings mt-innings-bowl">
      <div className="mt-innings-head">
        <span className="mt-innings-team">{team} · Bowling</span>
      </div>

      <div className="mt-table">
        <div className="mt-table-head">
          <span className="mt-table-head-label">Bowler</span>
          <div className="mt-table-cols mt-table-cols-bowl">
            <span>O</span><span>R</span><span>W</span><span>Econ</span>
          </div>
        </div>
        {bowlingCard.map((b) => (
          <div className="mt-player-row" key={b.name}>
            <Avatar name={b.name} photoUrl={b.photo_url} />
            <div className="mt-player-row-info">
              <div className="mt-player-row-name">{b.name}</div>
            </div>
            <div className="mt-table-cols mt-table-cols-bowl mt-player-row-stats">
              <span>{b.overs}</span><span>{b.runs_conceded}</span><span>{b.wickets}</span><span>{b.economy}</span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function ScorecardTab({ innings }) {
  const [idx, setIdx] = useState(0);
  const inn = innings[idx];
  const fow = useMemo(() => fallOfWickets(inn.balls), [inn.balls]);

  return (
    <div className="mt-scorecard">
      {innings.length > 1 && (
        <div className="mt-innings-switch">
          {innings.map((i, n) => (
            <button
              key={n}
              type="button"
              className={`mt-innings-switch-btn ${idx === n ? "active" : ""}`}
              onClick={() => setIdx(n)}
            >
              Innings {n + 1} — {i.battingTeam} batting
            </button>
          ))}
        </div>
      )}

      <InningsCard
        team={inn.battingTeam}
        totalRuns={inn.total_runs}
        totalWickets={inn.total_wickets}
        overs={inn.overs}
        battingCard={inn.batting_card}
        fow={fow}
      />
      <BowlingCard team={inn.bowlingTeam} bowlingCard={inn.bowling_card} />
    </div>
  );
}

function CommentaryTab({ innings, editing, edits, onEditCommentary }) {
  const allBalls = innings.flatMap((inn, i) => inn.balls.map((b) => ({ ...b, inningsNo: i + 1 })));
  const showInningsTag = innings.length > 1;

  return (
    <div className="mt-commentary-feed">
      {allBalls
        .slice()
        .reverse()
        .map((ball) => {
          const tag = tagFor(ball);
          const text = edits?.[ball.ball_index] ?? ball.commentary_text;
          return (
            <div key={ball.ball_index} className="mt-commentary-row">
              <div className="mt-commentary-over">{ball.over_number}.{ball.ball_in_over}</div>
              <div className="mt-commentary-body">
                <div className="mt-commentary-meta">
                  <span className="mt-commentary-matchup">
                    {showInningsTag && <span className="mt-commentary-innings">INN {ball.inningsNo}</span>}
                    {ball.bowler_name} to {ball.batsman_name}
                  </span>
                  <span className={`mt-commentary-tag ${tag.cls}`}>{tag.text}</span>
                </div>
                {editing ? (
                  <textarea
                    className="mt-commentary-text-edit"
                    value={text}
                    onChange={(e) => onEditCommentary(ball.ball_index, e.target.value)}
                  />
                ) : (
                  <p className="mt-commentary-text">{text}</p>
                )}
              </div>
            </div>
          );
        })}
    </div>
  );
}

function MatchTabs({ match, editing = false, commentaryEdits, onEditCommentary }) {
  const [tab, setTab] = useState("Summary");
  const innings = useMemo(() => normalizeInnings(match), [match]);

  return (
    <div className="mt-root">
      <ScoreStrip match={match} innings={innings} />

      <nav className="mt-tabbar">
        {TABS.map((t) => (
          <button
            key={t}
            type="button"
            className={`mt-tabbar-btn ${tab === t ? "active" : ""}`}
            onClick={() => setTab(t)}
          >
            {t.toUpperCase()}
          </button>
        ))}
      </nav>

      <div className="mt-tab-content">
        {tab === "Summary" && <SummaryTab innings={innings} />}
        {tab === "Scorecard" && <ScorecardTab innings={innings} />}
        {tab === "Commentary" && (
          <CommentaryTab innings={innings} editing={editing} edits={commentaryEdits} onEditCommentary={onEditCommentary} />
        )}
      </div>
    </div>
  );
}

export default MatchTabs;
