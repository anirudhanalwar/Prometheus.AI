import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import logo from "../assets/logo.png";
import logoRed from "../assets/logo-red.png";
import "./analysisAgent.css";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";
const MAX_DIM = 1280;
const RUN_DURATION_MS = 30000;
const THUMB_SIZE = 56;
const TRACK_PADDING = 4;
const SLIDE_COMPLETE_RATIO = 0.82;
const PITCH_REPORT_KEY = "prometheusPitchReport";

// IPL franchise brand colors, keyed by the `code` the backend already
// returns from /api/all-teams — purely a client-side badge treatment,
// no logo artwork or backend field needed.
const TEAM_COLORS = {
  CSK: "#f9cd05",
  DC: "#17479e",
  GT: "#0b2341",
  KKR: "#3a225d",
  LSG: "#1aa6e0",
  MI: "#045093",
  PBKS: "#ed1c24",
  RR: "#e6399b",
  RCB: "#d1171f",
  SRH: "#f26522",
};

// Floating bubbles for the running phase — fixed layout (not random) so the
// scene composes the same way every run, matching the reference mock.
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

// Downscale before sending — phone-camera photos can be several MB, which
// is slow to upload and unnecessary for a vision model read; 1280px on the
// long edge is plenty of detail for a pitch photo.
function resizeImageFile(file) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    const url = URL.createObjectURL(file);
    img.onload = () => {
      const scale = Math.min(1, MAX_DIM / Math.max(img.width, img.height));
      const canvas = document.createElement("canvas");
      canvas.width = Math.round(img.width * scale);
      canvas.height = Math.round(img.height * scale);
      canvas.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height);
      URL.revokeObjectURL(url);
      resolve(canvas.toDataURL("image/jpeg", 0.85));
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error("Could not read that image."));
    };
    img.src = url;
  });
}

// Our Team and Opposition are both just "pick one of the 10 seeded IPL
// franchises" — same list, same roster-loading, so both sides share this.
function TeamSelectorCard({ label, teamId, teamName, playerCount, pickerOpen, setPickerOpen, allTeams, onSelect }) {
  const ready = Boolean(teamId);
  const selectedCode = allTeams.find((t) => t.id === teamId)?.code;

  return (
    <div className={`agent-card ${ready ? "is-ready" : ""}`}>
      <div className="agent-card-head">
        <span className="agent-card-label">{label}</span>
        <span className="agent-card-status" />
      </div>
      <div className="agent-card-body">
        {ready && !pickerOpen ? (
          <>
            <div className="agent-card-value agent-card-value-team">
              <span
                className="agent-team-badge agent-team-badge-lg"
                style={{ backgroundColor: TEAM_COLORS[selectedCode] || "#333333" }}
              >
                {selectedCode}
              </span>
              {teamName}
            </div>
            <div className="agent-card-hint">
              {playerCount === null ? "Loading roster…" : `${playerCount} players loaded`}
            </div>
            <button type="button" className="agent-card-link" onClick={() => setPickerOpen(true)}>
              Change team
            </button>
          </>
        ) : (
          <div className="agent-team-grid">
            {allTeams.map((team) => (
              <button
                type="button"
                key={team.id}
                className={`agent-team-chip ${team.id === teamId ? "selected" : ""}`}
                onClick={() => onSelect(team)}
              >
                <span
                  className="agent-team-badge"
                  style={{ backgroundColor: TEAM_COLORS[team.code] || "#333333" }}
                >
                  {team.code}
                </span>
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function Prometheus({ user, onLogout }) {
  const navigate = useNavigate();
  const [phase, setPhase] = useState("idle"); // "idle" | "running"
  const navigateTimerRef = useRef(null);

  const trackRef = useRef(null);
  const [thumbX, setThumbX] = useState(0);
  const [dragging, setDragging] = useState(false);
  const [slideCompleted, setSlideCompleted] = useState(false);

  const [allTeams, setAllTeams] = useState([]);

  const [ourTeamId, setOurTeamId] = useState(null);
  const [ourTeamName, setOurTeamName] = useState("");
  const [ourTeamPlayerCount, setOurTeamPlayerCount] = useState(null);
  const [ourPickerOpen, setOurPickerOpen] = useState(false);

  const [oppositionId, setOppositionId] = useState(null);
  const [oppositionName, setOppositionName] = useState("");
  const [oppositionPlayerCount, setOppositionPlayerCount] = useState(null);
  const [oppositionPickerOpen, setOppositionPickerOpen] = useState(false);

  const [pitchImage, setPitchImage] = useState(null);
  const [pitchError, setPitchError] = useState("");

  // Every franchise (ours or theirs) is just a row in the same seeded
  // library — this fetches one team's full roster regardless of which
  // side of the match it's being used for.
  const fetchRosterCount = (teamId, setCount) => {
    setCount(null);
    fetch(`${API_BASE}/api/opposition-teams/${user.uid}/${teamId}`)
      .then((res) => res.json())
      .then((data) => setCount(data.players?.length ?? 0))
      .catch(() => setCount(0));
  };

  useEffect(() => {
    fetch(`${API_BASE}/api/all-teams/${user.uid}`)
      .then((res) => res.json())
      .then(setAllTeams)
      .catch(() => setAllTeams([]));

    // Opposition is persisted via a selection pointer (see
    // /api/active-opposition) — restore it directly.
    fetch(`${API_BASE}/api/active-opposition/${user.uid}`)
      .then((res) => res.json())
      .then((data) => {
        if (data.team_id) {
          setOppositionId(data.team_id);
          setOppositionName(data.team_name);
          setOppositionPlayerCount(data.players?.length ?? null);
        }
      })
      .catch(() => {});
  }, [user.uid]);

  // Our Team has no selection-pointer table — picking a franchise copies its
  // roster straight into the single "own" squad row (see
  // /api/squad/:uid/own/from-team/:teamId). To restore the picker's state on
  // reload, match the own squad's team_name back to one of these franchises
  // once both have loaded.
  useEffect(() => {
    if (allTeams.length === 0) return;
    fetch(`${API_BASE}/api/squad/${user.uid}/own`)
      .then((res) => res.json())
      .then((data) => {
        const match = allTeams.find((t) => t.team_name === data.team_name);
        if (match) {
          setOurTeamId(match.id);
          setOurTeamName(match.team_name);
          setOurTeamPlayerCount(data.players?.length ?? 0);
        }
      })
      .catch(() => {});
  }, [user.uid, allTeams]);

  const selectOurTeam = (team) => {
    setOurTeamId(team.id);
    setOurTeamName(team.team_name);
    setOurPickerOpen(false);
    fetchRosterCount(team.id, setOurTeamPlayerCount);
    fetch(`${API_BASE}/api/squad/${user.uid}/own/from-team/${team.id}`, {
      method: "PUT",
    }).catch(() => {});
  };

  const selectOpposition = (team) => {
    setOppositionId(team.id);
    setOppositionName(team.team_name);
    setOppositionPickerOpen(false);
    fetchRosterCount(team.id, setOppositionPlayerCount);
    fetch(`${API_BASE}/api/active-opposition/${user.uid}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ team_id: team.id }),
    }).catch(() => {});
  };

  const handlePitchImageChange = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setPitchError("");
    try {
      setPitchImage(await resizeImageFile(file));
    } catch {
      setPitchError("Could not read that image. Try a different file.");
    }
  };

  const ourTeamReady = Boolean(ourTeamId);
  const oppositionReady = Boolean(oppositionId);
  const pitchReady = Boolean(pitchImage);
  const allReady = ourTeamReady && oppositionReady && pitchReady;

  useEffect(() => {
    return () => {
      if (navigateTimerRef.current) clearTimeout(navigateTimerRef.current);
    };
  }, []);

  const handleStartAnalysis = () => {
    if (!allReady || phase === "running") return;
    setPhase("running");
    sessionStorage.removeItem(PITCH_REPORT_KEY);

    // The one real backend step in this sequence. Navigation to the Pitch
    // Report page is gated on BOTH this resolving AND the 30s minimum run,
    // whichever takes longer — so the report always has the real model
    // output (or a real error) waiting for it, never a blank/stale screen.
    const analysisPromise = fetch(`${API_BASE}/api/pitch-analysis`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ image_base64: pitchImage }),
    })
      .then(async (res) => {
        const body = await res.json().catch(() => null);
        if (!res.ok) {
          sessionStorage.setItem(
            PITCH_REPORT_KEY,
            JSON.stringify({
              error: body?.detail || "Pitch analysis failed.",
              notDetected: res.status === 422,
            })
          );
          return;
        }
        sessionStorage.setItem(PITCH_REPORT_KEY, JSON.stringify({ data: body }));
      })
      .catch(() => {
        sessionStorage.setItem(
          PITCH_REPORT_KEY,
          JSON.stringify({ error: "Could not reach the analysis engine." })
        );
      });

    const minRunPromise = new Promise((resolve) => {
      navigateTimerRef.current = setTimeout(resolve, RUN_DURATION_MS);
    });

    Promise.all([analysisPromise, minRunPromise]).then(() => {
      navigate("/workspace/pitch-report");
    });
  };

  // Slide-to-start: drag the thumb across the track; releasing past
  // SLIDE_COMPLETE_RATIO snaps it to the end and fires the real start,
  // releasing short of that snaps it back to the left.
  const maxThumbX = () => {
    const trackWidth = trackRef.current?.offsetWidth || 0;
    return Math.max(0, trackWidth - THUMB_SIZE - TRACK_PADDING * 2);
  };

  const handleThumbPointerDown = (e) => {
    if (!allReady || slideCompleted) return;
    e.target.setPointerCapture(e.pointerId);
    setDragging(true);
  };

  useEffect(() => {
    if (!dragging) return;

    const handleMove = (e) => {
      const track = trackRef.current;
      if (!track) return;
      const rect = track.getBoundingClientRect();
      const raw = e.clientX - rect.left - TRACK_PADDING - THUMB_SIZE / 2;
      const clamped = Math.min(Math.max(raw, 0), maxThumbX());
      setThumbX(clamped);
    };

    const handleUp = () => {
      setDragging(false);
      const max = maxThumbX();
      if (max > 0 && thumbX >= max * SLIDE_COMPLETE_RATIO) {
        setThumbX(max);
        setSlideCompleted(true);
        handleStartAnalysis();
      } else {
        setThumbX(0);
      }
    };

    window.addEventListener("pointermove", handleMove);
    window.addEventListener("pointerup", handleUp);
    return () => {
      window.removeEventListener("pointermove", handleMove);
      window.removeEventListener("pointerup", handleUp);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dragging, thumbX]);

  return (
    <main className={`agent-page ${phase === "running" ? "is-running" : ""}`}>
      <div className="agent-bg-base" aria-hidden="true" />
      <div className="agent-bg-vignette" aria-hidden="true" />
      <div className="agent-bubbles" aria-hidden="true">
        {BUBBLES.map((b, i) => (
          <span
            key={i}
            className="agent-bubble"
            style={{
              width: b.size,
              height: b.size,
              top: b.top,
              left: b.left,
              animationDelay: b.delay,
              animationDuration: b.duration,
            }}
          />
        ))}
      </div>

      <header className="agent-header">
        <div className="agent-brand">
          <img src={logo} alt="" className="agent-logo-mark" />
          <h1 className="agent-title">Prometheus</h1>
        </div>
        <div className="agent-header-right">
          <span className="agent-user-email">{user.email}</span>
          <button className="agent-logout-btn" onClick={onLogout}>Log out</button>
        </div>
      </header>

      <section className="agent-setup">
        <div className="agent-setup-heading">
          <h2>Match Setup</h2>
          <p>Select both squads and the pitch photo to run the analysis engine.</p>
        </div>

        <div className="agent-cards">
          <TeamSelectorCard
            label="Our Team"
            teamId={ourTeamId}
            teamName={ourTeamName}
            playerCount={ourTeamPlayerCount}
            pickerOpen={ourPickerOpen}
            setPickerOpen={setOurPickerOpen}
            allTeams={allTeams}
            onSelect={selectOurTeam}
          />

          <TeamSelectorCard
            label="Opposition"
            teamId={oppositionId}
            teamName={oppositionName}
            playerCount={oppositionPlayerCount}
            pickerOpen={oppositionPickerOpen}
            setPickerOpen={setOppositionPickerOpen}
            allTeams={allTeams}
            onSelect={selectOpposition}
          />

          <div className={`agent-card ${pitchReady ? "is-ready" : ""}`}>
            <div className="agent-card-head">
              <span className="agent-card-label">Pitch of the Match</span>
              <span className="agent-card-status" />
            </div>
            <div className="agent-card-body">
              {pitchImage ? (
                <div className="agent-pitch-preview-wrap">
                  <img src={pitchImage} alt="Uploaded pitch" className="agent-pitch-preview" />
                  <button
                    type="button"
                    className="agent-card-link"
                    onClick={() => {
                      setPitchImage(null);
                      setPitchError("");
                    }}
                  >
                    Remove
                  </button>
                </div>
              ) : (
                <button
                  type="button"
                  className="agent-pitch-dropzone"
                  onClick={() => document.getElementById("agent-pitch-input").click()}
                >
                  + Upload a pitch photo
                </button>
              )}
              <input
                id="agent-pitch-input"
                type="file"
                accept="image/*"
                className="agent-pitch-input"
                onChange={handlePitchImageChange}
              />
              {pitchError && <div className="agent-card-hint agent-card-error">{pitchError}</div>}
            </div>
          </div>
        </div>

        <div
          className={`agent-slide-track ${!allReady ? "disabled" : ""} ${slideCompleted ? "completed" : ""}`}
          ref={trackRef}
        >
          <div
            className="agent-slide-fill"
            style={{
              width: thumbX + THUMB_SIZE / 2,
              transition: dragging ? "none" : "width 0.35s cubic-bezier(0.2, 0.8, 0.2, 1)",
            }}
          />
          <span className="agent-slide-label">
            {slideCompleted ? "Starting…" : allReady ? "Slide to Start Analysis" : "Select all three first"}
          </span>
          <div
            className="agent-slide-thumb"
            style={{
              left: thumbX,
              transition: dragging ? "none" : "left 0.35s cubic-bezier(0.2, 0.8, 0.2, 1)",
            }}
            onPointerDown={handleThumbPointerDown}
          >
            <svg viewBox="0 0 24 24" width="22" height="22" fill="none">
              <path
                d="M5 12h13M13 6l6 6-6 6"
                stroke="#ffffff"
                strokeWidth="2.4"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </div>
        </div>
      </section>

      <section className="agent-running" aria-hidden={phase !== "running"}>
        <img src={logoRed} alt="" className="agent-running-logo" />
        <p className="agent-running-caption">Prometheus is analyzing the match…</p>
      </section>
    </main>
  );
}

export default Prometheus;
