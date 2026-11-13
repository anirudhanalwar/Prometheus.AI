import { useEffect, useRef, useState } from "react";
import { Link, Outlet, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import AgentPanel from "./AgentPanel";
import "./workspace.css";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";
const SQUAD_SIZE = 25;

function WorkspaceLayout({ user, onLogout }) {
  const navigate = useNavigate();
  const location = useLocation();
  const [searchParams, setSearchParams] = useSearchParams();
  const team = searchParams.get("team") === "opposition" ? "opposition" : "own";
  // The Pitch Report and Full Report pages don't depend on squad data at
  // all — they must not get caught by the own-squad-completeness gate below.
  const isSquadIndependentRoute =
    location.pathname.endsWith("/pitch-report") || location.pathname.endsWith("/report");
  // The only one of the three workspace tabs that still needs the squad —
  // used to gate the left-side Our Squad/Opposition bar to the Squad tab.
  const isSquadRoute = !isSquadIndependentRoute;

  const [squad, setSquad] = useState({ team_name: "", players: [] });
  const [loading, setLoading] = useState(true);

  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef(null);

  const selectTeam = (next) => {
    setSearchParams(next === "own" ? {} : { team: next });
  };

  // Own squad — unchanged behaviour: exactly one, always required before
  // the workspace can show it, so an incomplete squad bounces to the form.
  useEffect(() => {
    if (team !== "own" || isSquadIndependentRoute) return;
    let active = true;
    setLoading(true);
    fetch(`${API_BASE}/api/squad/${user.uid}/own`)
      .then((res) => res.json())
      .then((data) => {
        if (!active) return;
        const isComplete = Array.isArray(data.players) && data.players.length === SQUAD_SIZE;
        if (!isComplete) {
          navigate("/prometheus", { replace: true });
          return;
        }
        setSquad(data);
        setLoading(false);
      })
      .catch(() => {
        if (active) navigate("/prometheus", { replace: true });
      });
    return () => {
      active = false;
    };
  }, [user.uid, team, navigate, isSquadIndependentRoute]);

  useEffect(() => {
    if (isSquadIndependentRoute) setLoading(false);
  }, [isSquadIndependentRoute]);

  // Opposition — whichever library team is currently marked active. No
  // auto-redirect: if nothing is selected yet, the board shows a prompt to
  // go choose one instead of guessing which team the user wants.
  useEffect(() => {
    if (team !== "opposition") return;
    let active = true;
    setLoading(true);
    fetch(`${API_BASE}/api/active-opposition/${user.uid}`)
      .then((res) => res.json())
      .then((data) => {
        if (!active) return;
        setSquad(data);
      })
      .catch(() => {
        if (active) setSquad({ team_name: "", players: [] });
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [user.uid, team]);

  const editSquadLink = team === "opposition" ? (squad?.team_id ? "/prometheus" : null) : "/prometheus";

  useEffect(() => {
    if (!menuOpen) return;
    const handleClickOutside = (e) => {
      if (menuRef.current && !menuRef.current.contains(e.target)) {
        setMenuOpen(false);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, [menuOpen]);

  const initial = (user.email || "?").charAt(0).toUpperCase();

  return (
    <div className="workspace-shell">
      <header className="workspace-topbar">
        <div className="workspace-topbar-stars" aria-hidden="true" />
        <div className="workspace-topbar-left">
          <h1 className="workspace-team-name">
            {team === "opposition"
              ? squad.team_name || "Opposition"
              : squad.team_name || "Untitled Team"}
          </h1>
          {team === "opposition" && <span className="workspace-team-tag">Opposition</span>}
          {team === "opposition" && squad?.team_id && (
            <Link className="switch-team-link" to="/prometheus">
              Switch Team
            </Link>
          )}
        </div>

        <div className="workspace-topbar-actions">
          <nav className="workspace-tabs" aria-label="Workspace sections">
            <Link
              className={`workspace-tab ${isSquadRoute ? "active" : ""}`}
              to={team === "opposition" ? "/workspace?team=opposition" : "/workspace"}
            >
              Squad
            </Link>
            <Link
              className={`workspace-tab ${location.pathname.endsWith("/pitch-report") ? "active" : ""}`}
              to="/workspace/pitch-report"
            >
              Pitch Analysis
            </Link>
            <Link
              className={`workspace-tab ${location.pathname.endsWith("/report") ? "active" : ""}`}
              to="/workspace/report"
            >
              Full Report
            </Link>
          </nav>
        </div>

        <div className="workspace-topbar-right" ref={menuRef}>
          <button
            type="button"
            className="profile-trigger"
            onClick={() => setMenuOpen((open) => !open)}
            aria-haspopup="true"
            aria-expanded={menuOpen}
          >
            {user.photoURL ? (
              <img className="profile-photo" src={user.photoURL} alt="" />
            ) : (
              initial
            )}
          </button>
          {menuOpen && (
            <div className="profile-dropdown">
              <span className="profile-dropdown-email">{user.email}</span>

              {editSquadLink ? (
                <Link
                  className="profile-dropdown-item"
                  to={editSquadLink}
                  onClick={() => setMenuOpen(false)}
                >
                  Edit Squad{team === "opposition" ? ` (${squad.team_name})` : ""}
                </Link>
              ) : (
                <span className="profile-dropdown-item profile-dropdown-item-disabled">
                  Edit Squad (choose an opponent first)
                </span>
              )}

              <Link
                className="profile-dropdown-item"
                to="/prometheus"
                onClick={() => setMenuOpen(false)}
              >
                Prometheus
              </Link>

              <button
                type="button"
                className="profile-dropdown-item profile-dropdown-logout"
                onClick={onLogout}
              >
                Log out
              </button>
            </div>
          )}
        </div>
      </header>

      <div className="workspace-body">
        <main className="workspace-main">
          {isSquadRoute && (
            <aside className="squad-left-bar">
              <span className="squad-left-bar-label">Squad</span>
              <div className="squad-left-bar-toggle" role="tablist" aria-label="Squad view">
                <button
                  type="button"
                  role="tab"
                  aria-selected={team === "own"}
                  className={`squad-left-bar-btn ${team === "own" ? "active" : ""}`}
                  onClick={() => selectTeam("own")}
                >
                  Our Squad
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={team === "opposition"}
                  className={`squad-left-bar-btn ${team === "opposition" ? "active" : ""}`}
                  onClick={() => selectTeam("opposition")}
                >
                  Opposition
                </button>
              </div>
            </aside>
          )}
          {loading ? (
            <div className="workspace-loading">Loading workspace…</div>
          ) : (
            <Outlet context={{ squad, teamType: team, user }} />
          )}
        </main>
        <AgentPanel />
      </div>
    </div>
  );
}

export default WorkspaceLayout;
