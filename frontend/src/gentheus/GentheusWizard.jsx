import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { doc, setDoc, serverTimestamp } from "firebase/firestore";
import { db } from "../firebase";
import { resizeImageFile } from "./imageUtils";
import { splitBalls, buildScorecard } from "./cricketSim";
import { streamGentheusGeneration } from "./api";
import { saveMatch } from "./matchStore";
import PlayerPicker from "./PlayerPicker";
import MatchTabs from "../components/MatchTabs";
import "./gentheus.css";

const FINISH_HOLD_MS = 400;
const FLASH_TRANSITION_MS = 450;
const CLOSE_TRANSITION_MS = 450;
const SLIDE_THRESHOLD = 0.82;

const RACE_RED_DEEP = [214, 10, 10];
const RACE_RED_PALE = [255, 232, 232];
const RACE_RED_DEEP_OUTER = [92, 0, 0];
const RACE_RED_PALE_OUTER = [255, 205, 205];

function lerp(a, b, t) {
  return Math.round(a + (b - a) * t);
}

function mixRgb(from, to, t) {
  return `rgb(${lerp(from[0], to[0], t)}, ${lerp(from[1], to[1], t)}, ${lerp(from[2], to[2], t)})`;
}

// Checkpoints the rabbit runs past — fractional position along the track
// (0-1), built per-match since the innings-1/innings-2 boundary depends on
// how many deliveries were actually pasted for each side.
function buildRaceStops(team1Name, team2Name, innings2StartFrac) {
  return [
    { frac: 0, flag: "🚩", label: "Kickoff", desc: "Spinning up the Gentheus agents." },
    {
      frac: innings2StartFrac,
      flag: "②",
      label: `Innings 2 — ${team2Name || "Team 2"} batting`,
      desc: `${team1Name || "Team 1"} innings done — switching ends.`,
    },
    { frac: 1, flag: "🏁", label: "Finish", desc: "Match ready." },
  ];
}

function currentRaceStop(stops, progress) {
  for (let i = stops.length - 1; i >= 0; i--) {
    if (progress >= stops[i].frac) return stops[i];
  }
  return stops[0];
}

// Per-ball pipeline stage tags (see engines/commentary-engine/pipeline.py)
// rendered as a short, human-readable agent-handoff trail.
const STAGE_LABELS = {
  "agent1:regex": "Agent 1 · rules",
  "agent1:cohere": "Agent 1 · Cohere",
  "agent1:cohere_unavailable_fallback": "Agent 1 · no signal",
  "agent2:slm": "Agent 2 · SLM",
  "agent2:slm_unavailable_fallback": "Agent 2 · fallback",
  sanitize: "Sanitize",
  "filter:clean": "Filter · clean",
  "filter:flagged": "Filter · flagged",
  "agent3:cohere_confirmed": "Agent 3 · confirmed",
  "agent3:cohere_corrected": "Agent 3 · rewrote",
  "agent3:deterministic_fallback": "Agent 3 · fallback",
};

function stageLabel(stage) {
  return STAGE_LABELS[stage] || stage;
}

function AgentFeed({ events }) {
  const listRef = useRef(null);

  useEffect(() => {
    if (listRef.current) listRef.current.scrollTop = listRef.current.scrollHeight;
  }, [events.length]);

  return (
    <div className="gn-agent-feed" ref={listRef}>
      {events.length === 0 && <div className="gn-agent-feed-empty">Waiting for the first delivery…</div>}
      {events.map((e, i) => (
        <div key={`${e.innings}-${e.ball_index}-${i}`} className="gn-agent-feed-row">
          <span className="gn-agent-feed-over">{e.over_number}.{e.ball_in_over}</span>
          <div className="gn-agent-feed-body">
            <div className="gn-agent-feed-matchup">
              <span>{e.bowler_name} to {e.batsman_name}</span>
              <span className={`gn-agent-feed-outcome ${e.is_wicket ? "wicket" : ""}`}>
                {e.is_wicket ? `OUT (${e.dismissal_type})` : `${e.runs} run${e.runs === 1 ? "" : "s"}`}
              </span>
            </div>
            <div className="gn-agent-feed-stages">
              {e.stages.map((s, j) => (
                <span key={j} className="gn-agent-feed-stage-chip">{stageLabel(s)}</span>
              ))}
            </div>
            <p className="gn-agent-feed-text">{e.commentary_text}</p>
          </div>
        </div>
      ))}
    </div>
  );
}

const BUBBLES = [
  { size: 90, top: "8%", left: "10%", delay: "0s", duration: "9s" },
  { size: 50, top: "4%", left: "80%", delay: "1.2s", duration: "7s" },
  { size: 70, top: "18%", left: "42%", delay: "0.6s", duration: "10s" },
  { size: 110, top: "24%", left: "70%", delay: "2s", duration: "11s" },
  { size: 40, top: "34%", left: "20%", delay: "0.3s", duration: "8s" },
  { size: 60, top: "48%", left: "55%", delay: "1.6s", duration: "9.5s" },
  { size: 36, top: "55%", left: "85%", delay: "0.9s", duration: "7.5s" },
  { size: 80, top: "66%", left: "14%", delay: "2.4s", duration: "10.5s" },
  { size: 55, top: "74%", left: "48%", delay: "0.4s", duration: "8.5s" },
  { size: 95, top: "82%", left: "76%", delay: "1.8s", duration: "9s" },
  { size: 20, top: "12%", left: "28%", delay: "0.5s", duration: "6.5s" },
  { size: 16, top: "6%", left: "60%", delay: "1.4s", duration: "6s" },
  { size: 24, top: "28%", left: "88%", delay: "0.2s", duration: "7s" },
  { size: 14, top: "40%", left: "8%", delay: "1.9s", duration: "5.5s" },
  { size: 22, top: "42%", left: "38%", delay: "0.8s", duration: "6.8s" },
  { size: 18, top: "58%", left: "66%", delay: "2.1s", duration: "6.2s" },
  { size: 26, top: "62%", left: "30%", delay: "1.1s", duration: "7.4s" },
  { size: 15, top: "70%", left: "92%", delay: "0.6s", duration: "5.8s" },
  { size: 20, top: "88%", left: "18%", delay: "1.5s", duration: "6.6s" },
  { size: 17, top: "90%", left: "58%", delay: "0.3s", duration: "6.1s" },
];

function emptyRoster(count) {
  return Array.from({ length: count }, () => ({ name: "", photo: null, linkedUid: null }));
}

function resizeRoster(roster, count) {
  if (count >= roster.length) {
    return [...roster, ...emptyRoster(count - roster.length)];
  }
  return roster.slice(0, count);
}

function PlayerRow({ index, player, onChange }) {
  const fileInputRef = useRef(null);
  const linked = Boolean(player.linkedUid);

  const handlePhotoChange = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      onChange({ ...player, photo: await resizeImageFile(file) });
    } catch {
      // Unreadable file — photo stays optional either way.
    }
  };

  return (
    <div className="gn-player-row">
      <span className="gn-player-slot">{index + 1}</span>
      {!linked && (
        <>
          <button
            type="button"
            className="gn-player-photo-btn"
            onClick={() => fileInputRef.current?.click()}
            title="Upload photo"
          >
            {player.photo ? <img src={player.photo} alt="" className="gn-player-photo-img" /> : "+"}
          </button>
          <input ref={fileInputRef} type="file" accept="image/*" className="gn-player-photo-input" onChange={handlePhotoChange} />
        </>
      )}
      <PlayerPicker index={index} player={player} onChange={onChange} />
    </div>
  );
}

function TeamColumn({ label, players, setPlayers }) {
  const updatePlayer = (index, next) => {
    const copy = [...players];
    copy[index] = next;
    setPlayers(copy);
  };

  return (
    <div className="gn-team-column">
      <div className="gn-team-column-heading">{label}</div>
      <div className="gn-player-rows">
        {players.map((p, i) => (
          <PlayerRow key={i} index={i} player={p} onChange={(next) => updatePlayer(i, next)} />
        ))}
      </div>
    </div>
  );
}

function SlideToGenerate({ onConfirm }) {
  const trackRef = useRef(null);
  const [dragX, setDragX] = useState(0);
  const [dragging, setDragging] = useState(false);
  const [confirmed, setConfirmed] = useState(false);

  const maxX = () => (trackRef.current ? trackRef.current.offsetWidth - 52 : 0);

  const clientXFromEvent = (e) => (e.touches ? e.touches[0].clientX : e.clientX);

  const updatePosition = (e) => {
    const rect = trackRef.current.getBoundingClientRect();
    const x = clientXFromEvent(e) - rect.left - 26;
    setDragX(Math.max(0, Math.min(maxX(), x)));
  };

  const handleStart = (e) => {
    if (confirmed) return;
    setDragging(true);
    updatePosition(e);
  };

  const handleMove = (e) => {
    if (dragging) updatePosition(e);
  };

  const handleEnd = () => {
    if (!dragging || confirmed) return;
    setDragging(false);
    if (dragX >= maxX() * SLIDE_THRESHOLD) {
      setConfirmed(true);
      setDragX(maxX());
      onConfirm();
    } else {
      setDragX(0);
    }
  };

  return (
    <div
      ref={trackRef}
      className={`gn-slide-track ${confirmed ? "confirmed" : ""}`}
      onMouseMove={handleMove}
      onMouseUp={handleEnd}
      onMouseLeave={handleEnd}
      onTouchMove={handleMove}
      onTouchEnd={handleEnd}
    >
      <span className="gn-slide-label">{confirmed ? "Generating…" : "Slide to generate →"}</span>
      <div
        className="gn-slide-handle"
        style={{ transform: `translateX(${dragX}px)` }}
        onMouseDown={handleStart}
        onTouchStart={handleStart}
      >
        {confirmed ? "✓" : "→"}
      </div>
    </div>
  );
}

function RaceTrack({ progress, stops, liveEvents, error }) {
  const current = currentRaceStop(stops, progress);
  const runnerLeft = `${Math.min(100, Math.max(0, progress * 100))}%`;

  return (
    <div className="gn-race">
      <div className="gn-race-track">
        <div className="gn-race-line" />
        {stops.map((s) => (
          <div
            key={s.label}
            className={`gn-race-stop ${progress >= s.frac ? "passed" : ""}`}
            style={{ left: `${s.frac * 100}%` }}
          >
            <span className="gn-race-stop-flag" aria-hidden="true">{s.flag}</span>
          </div>
        ))}
        <div className="gn-race-runner" style={{ left: runnerLeft }} aria-hidden="true">🐇</div>
      </div>

      <div className="gn-race-caption">
        <span className="gn-race-caption-label">{current.label}</span>
        <span className="gn-race-caption-desc">{current.desc}</span>
      </div>

      {error ? (
        <div className="gn-agent-feed-error">{error}</div>
      ) : (
        <AgentFeed events={liveEvents} />
      )}
    </div>
  );
}

function GeneratingOverlay({ progress, tone, stops, liveEvents, error }) {
  const t = Math.min(1, Math.max(0, progress));
  const bgInner = mixRgb(RACE_RED_DEEP, RACE_RED_PALE, t);
  const bgOuter = mixRgb(RACE_RED_DEEP_OUTER, RACE_RED_PALE_OUTER, t);

  return (
    <div
      className={`gn-overlay ${tone === "flashing" ? "flash" : ""} ${tone === "closing" ? "closing" : ""}`}
      style={{ backgroundColor: bgOuter }}
    >
      <div
        className="gn-overlay-bg"
        aria-hidden="true"
        style={{ background: `radial-gradient(circle at 50% 40%, ${bgInner}, ${bgOuter} 70%)` }}
      />
      <div className="gn-overlay-bubbles" aria-hidden="true">
        {BUBBLES.map((b, i) => (
          <span
            key={i}
            className="gn-overlay-bubble"
            style={{ width: b.size, height: b.size, top: b.top, left: b.left, animationDelay: b.delay, animationDuration: b.duration }}
          />
        ))}
      </div>
      <div className="gn-overlay-flash" aria-hidden="true" />

      <div className="gn-overlay-card">
        <div className="gn-overlay-logo">P</div>
        <h2 className="gn-overlay-title">Gentheus is generating your match…</h2>
        <RaceTrack progress={t} stops={stops} liveEvents={liveEvents} error={error} />
      </div>
    </div>
  );
}

function GentheusWizard({ user }) {
  const navigate = useNavigate();
  const [step, setStep] = useState(0);

  const [team1Name, setTeam1Name] = useState("");
  const [team2Name, setTeam2Name] = useState("");
  const [team1Count, setTeam1Count] = useState("11");
  const [team2Count, setTeam2Count] = useState("11");
  const [team1Players, setTeam1Players] = useState(() => emptyRoster(11));
  const [team2Players, setTeam2Players] = useState(() => emptyRoster(11));
  const [rawCommentary, setRawCommentary] = useState("");
  const [rawCommentary2, setRawCommentary2] = useState("");

  const [phase, setPhase] = useState("questions"); // questions | generating | flashing | closing | review
  const [progress, setProgress] = useState(0);
  const [raceStops, setRaceStops] = useState(() => buildRaceStops("", "", 0.5));
  const [liveEvents, setLiveEvents] = useState([]);
  const [genError, setGenError] = useState(null);
  const [match, setMatch] = useState(null);
  const [editing, setEditing] = useState(false);
  const [commentaryEdits, setCommentaryEdits] = useState({});
  const [publishing, setPublishing] = useState(false);
  const [publishError, setPublishError] = useState(null);

  const count1 = parseInt(team1Count, 10) || 0;
  const count2 = parseInt(team2Count, 10) || 0;
  const sizesValid = team1Name.trim() && team2Name.trim() && count1 >= 2 && count2 >= 2;
  const rostersValid =
    team1Players.length === count1 &&
    team2Players.length === count2 &&
    team1Players.every((p) => p.name.trim()) &&
    team2Players.every((p) => p.name.trim());
  const commentaryValid = rawCommentary.trim().length > 0 && rawCommentary2.trim().length > 0;

  const goToStep1 = () => {
    setTeam1Players((prev) => resizeRoster(prev, count1));
    setTeam2Players((prev) => resizeRoster(prev, count2));
    setStep(1);
  };

  const finishGenerating = (balls1, balls2, t1, t2, name1, name2) => {
    const card1 = buildScorecard(name1, name2, balls1, t1, t2);
    const card2 = buildScorecard(name2, name1, balls2, t2, t1);

    const innings = [
      {
        battingTeam: name1,
        bowlingTeam: name2,
        balls: balls1,
        batting_card: card1.batting_card,
        bowling_card: card1.bowling_card,
        total_runs: card1.total_runs,
        total_wickets: card1.total_wickets,
        overs: card1.overs,
      },
      {
        battingTeam: name2,
        bowlingTeam: name1,
        balls: balls2,
        batting_card: card2.batting_card,
        bowling_card: card2.bowling_card,
        total_runs: card2.total_runs,
        total_wickets: card2.total_wickets,
        overs: card2.overs,
      },
    ];

    const result = {
      id: `m_${Date.now()}`,
      team1_name: name1,
      team2_name: name2,
      team1_players: t1,
      team2_players: t2,
      innings,
      createdAt: new Date().toISOString(),
    };

    setMatch(result);
    setPhase("flashing");
    setTimeout(() => {
      setPhase("closing");
      setTimeout(() => setPhase("review"), CLOSE_TRANSITION_MS);
    }, FLASH_TRANSITION_MS);
  };

  const handleGenerate = async () => {
    // `uid` is only set when the player was linked via PlayerPicker to a
    // real Site B profile — it's what lets the published match show up in
    // that player's own Matches tab over there. Free-text/walk-on players
    // (no account) carry uid: null and just render with their typed name.
    const t1 = team1Players.map((p, i) => ({ slot_number: i + 1, name: p.name.trim(), photo_base64: p.photo, uid: p.linkedUid || null }));
    const t2 = team2Players.map((p, i) => ({ slot_number: i + 1, name: p.name.trim(), photo_base64: p.photo, uid: p.linkedUid || null }));
    const name1 = team1Name.trim();
    const name2 = team2Name.trim();

    const totalLines1 = splitBalls(rawCommentary).length;
    const totalLines2 = splitBalls(rawCommentary2).length;
    const totalBalls = Math.max(1, totalLines1 + totalLines2);

    setPhase("generating");
    setProgress(0);
    setGenError(null);
    setLiveEvents([]);
    setRaceStops(buildRaceStops(name1, name2, totalLines1 / totalBalls));

    let seen = 0;
    try {
      const { balls1, balls2 } = await streamGentheusGeneration(
        {
          team1_name: name1,
          team2_name: name2,
          team1_players: t1.map(({ slot_number, name }) => ({ slot_number, name })),
          team2_players: t2.map(({ slot_number, name }) => ({ slot_number, name })),
          innings1_raw: rawCommentary,
          innings2_raw: rawCommentary2,
        },
        {
          onBall: (data) => {
            seen += 1;
            setProgress(Math.min(1, seen / totalBalls));
            setLiveEvents((prev) => [...prev.slice(-39), data]);
          },
        }
      );
      setProgress(1);
      setTimeout(() => finishGenerating(balls1, balls2, t1, t2, name1, name2), FINISH_HOLD_MS);
    } catch (err) {
      console.error(err);
      setGenError(
        "Couldn't reach the Gentheus commentary engine. Make sure the backend (and Ollama) are running, then try again."
      );
    }
  };

  const handlePublish = async () => {
    if (editing || publishing) return;
    setPublishing(true);
    setPublishError(null);
    const finalInnings = match.innings.map((inn) => ({
      ...inn,
      balls: inn.balls.map((b) =>
        commentaryEdits[b.ball_index] !== undefined ? { ...b, commentary_text: commentaryEdits[b.ball_index] } : b
      ),
    }));
    const finalMatch = { ...match, innings: finalInnings };
    saveMatch(user.uid, finalMatch);

    // Shared database with Site B: publishing writes the full match here
    // too, with a flat playerUids list (every linked, real player across
    // both XIs) so Site B can find "matches I'm in" via an array-contains
    // query and show it on that player's own Matches tab.
    const playerUids = [...finalMatch.team1_players, ...finalMatch.team2_players]
      .map((p) => p.uid)
      .filter(Boolean);
    try {
      await setDoc(doc(db, "matches", finalMatch.id), {
        ...finalMatch,
        playerUids,
        publishedBy: user.uid,
        publishedAt: serverTimestamp(),
      });
    } catch (err) {
      console.error("Couldn't publish match to the shared database:", err);
      setPublishError("Saved locally, but publishing to the shared database failed — check your connection and try again.");
      setPublishing(false);
      return;
    }

    navigate("/matches");
  };

  if (phase === "generating" || phase === "flashing" || phase === "closing") {
    if (genError) {
      return (
        <div className="gn-overlay">
          <div className="gn-overlay-card">
            <div className="gn-overlay-logo">P</div>
            <h2 className="gn-overlay-title">Generation failed</h2>
            <p className="gn-agent-feed-error">{genError}</p>
            <button
              type="button"
              className="gn-nav-btn primary"
              onClick={() => {
                setGenError(null);
                setPhase("questions");
              }}
            >
              Back
            </button>
          </div>
        </div>
      );
    }
    return (
      <GeneratingOverlay progress={progress} tone={phase} stops={raceStops} liveEvents={liveEvents} error={null} />
    );
  }

  if (phase === "review" && match) {
    return (
      <div className="gn-review-page">
        <div className="gn-review-header">
          <span className="gn-review-label">Review match</span>
          <div className="gn-review-actions">
            <button type="button" className="gn-edit-btn" onClick={() => setEditing((e) => !e)}>
              {editing ? "Save" : "Edit"}
            </button>
            <button
              type="button"
              className="gn-publish-btn"
              onClick={handlePublish}
              disabled={editing || publishing}
              title={editing ? "Save your edits first" : undefined}
            >
              {publishing ? "Publishing…" : "Publish"}
            </button>
          </div>
        </div>

        {publishError && <p className="gn-publish-error">{publishError}</p>}

        <MatchTabs
          match={match}
          editing={editing}
          commentaryEdits={commentaryEdits}
          onEditCommentary={(idx, text) => setCommentaryEdits((prev) => ({ ...prev, [idx]: text }))}
        />
      </div>
    );
  }

  const canGoNext = step === 0 ? sizesValid : step === 1 ? rostersValid : commentaryValid;

  return (
    <div className="gn-page">
      <div className="gn-top">
        <button type="button" className="gn-top-back" onClick={() => navigate("/matches")}>
          ← Matches
        </button>
        <span className="gn-top-brand">GENTHEUS</span>
      </div>

      <div className="gn-dots">
        {["Team Sizes", "Players", "Ball-by-Ball"].map((label, i) => (
          <div key={label} className={`gn-dot ${i === step ? "active" : i < step ? "done" : ""}`}>
            <span className="gn-dot-index">{i + 1}</span>
            <span className="gn-dot-label">{label}</span>
          </div>
        ))}
      </div>

      <div className="gn-viewport">
        <div className="gn-track" style={{ transform: `translateX(-${step * 100}%)` }}>
          <section className="gn-panel">
            <div className="gn-panel-inner">
              <h2 className="gn-panel-heading">How many players on each side?</h2>
              <p className="gn-panel-sub">Name both teams and how many players are in each XI.</p>
              <div className="gn-size-columns">
                <div className="gn-size-column">
                  <input
                    type="text"
                    className="gn-team-name-input"
                    placeholder="Team 1 name"
                    value={team1Name}
                    onChange={(e) => setTeam1Name(e.target.value)}
                  />
                  <input
                    type="number"
                    min="2"
                    className="gn-count-input"
                    placeholder="Number of players"
                    value={team1Count}
                    onChange={(e) => setTeam1Count(e.target.value)}
                  />
                </div>
                <div className="gn-size-column">
                  <input
                    type="text"
                    className="gn-team-name-input"
                    placeholder="Team 2 name"
                    value={team2Name}
                    onChange={(e) => setTeam2Name(e.target.value)}
                  />
                  <input
                    type="number"
                    min="2"
                    className="gn-count-input"
                    placeholder="Number of players"
                    value={team2Count}
                    onChange={(e) => setTeam2Count(e.target.value)}
                  />
                </div>
              </div>
            </div>
          </section>

          <section className="gn-panel">
            <div className="gn-panel-inner">
              <h2 className="gn-panel-heading">Enter the players</h2>
              <p className="gn-panel-sub">A name and an optional photo for each player on both sides.</p>
              <div className="gn-team-columns">
                <TeamColumn label={team1Name || "Team 1"} players={team1Players} setPlayers={setTeam1Players} />
                <TeamColumn label={team2Name || "Team 2"} players={team2Players} setPlayers={setTeam2Players} />
              </div>
            </div>
          </section>

          <section className="gn-panel">
            <div className="gn-panel-inner">
              <h2 className="gn-panel-heading">Ball-by-Ball Data</h2>
              <p className="gn-panel-sub">Paste the raw ball-by-ball description for each innings — one delivery per line works best.</p>

              <div className="gn-innings-input">
                <label className="gn-innings-input-label">
                  Innings 1 — {team1Name || "Team 1"} batting, {team2Name || "Team 2"} bowling
                </label>
                <textarea
                  className="gn-raw-commentary-input"
                  placeholder={"e.g.\nBumrah to Kohli, full outside off, driven for four\nBumrah to Kohli, back of a length, no run\nBumrah to Gill, short ball, pulled away for six"}
                  value={rawCommentary}
                  onChange={(e) => setRawCommentary(e.target.value)}
                />
              </div>

              <div className="gn-innings-input">
                <label className="gn-innings-input-label">
                  Innings 2 — {team2Name || "Team 2"} batting, {team1Name || "Team 1"} bowling
                </label>
                <textarea
                  className="gn-raw-commentary-input"
                  placeholder={"e.g.\nShami to Samson, length ball, punched away for four\nShami to Samson, full and straight, OUT bowled!"}
                  value={rawCommentary2}
                  onChange={(e) => setRawCommentary2(e.target.value)}
                />
              </div>

              {commentaryValid && <SlideToGenerate onConfirm={handleGenerate} />}
            </div>
          </section>
        </div>
      </div>

      {step < 2 && (
        <div className="gn-nav">
          <button type="button" className="gn-nav-btn" onClick={() => setStep((s) => Math.max(0, s - 1))} disabled={step === 0}>
            Back
          </button>
          <button
            type="button"
            className="gn-nav-btn primary"
            onClick={() => (step === 0 ? goToStep1() : setStep(2))}
            disabled={!canGoNext}
          >
            Next
          </button>
        </div>
      )}
      {step === 2 && (
        <div className="gn-nav">
          <button type="button" className="gn-nav-btn" onClick={() => setStep(1)}>
            Back
          </button>
        </div>
      )}
    </div>
  );
}

export default GentheusWizard;
