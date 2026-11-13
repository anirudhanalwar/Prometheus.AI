import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { getMatches, onMatchesChanged } from "../gentheus/matchStore";
import { normalizeInnings } from "../components/MatchTabs";
import "./matches.css";

function crestInitials(name) {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join("");
}

function formatDate(iso) {
  if (!iso) return "";
  return new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}

function resultSummary(team1, inn1, team2, inn2) {
  if (!inn2) return `${team1} finished ${inn1.total_runs}/${inn1.total_wickets} in ${inn1.overs} overs`;
  if (inn1.total_runs === inn2.total_runs) return "Match tied";
  const team1Won = inn1.total_runs > inn2.total_runs;
  const margin = Math.abs(inn1.total_runs - inn2.total_runs);
  return `${team1Won ? team1 : team2} won by ${margin} run${margin === 1 ? "" : "s"}`;
}

function MatchCard({ match }) {
  const navigate = useNavigate();
  // Match objects carry a real `innings` array (one entry per side's batting
  // effort) — normalizeInnings also wraps the older flat-field shape so this
  // card reads correctly regardless of when the match was generated.
  const innings = normalizeInnings(match);
  const inn1 = innings[0];
  const inn2 = innings[1];

  return (
    <div
      className="mc-card"
      role="button"
      tabIndex={0}
      onClick={() => navigate(`/matches/${match.id}`)}
      onKeyDown={(e) => e.key === "Enter" && navigate(`/matches/${match.id}`)}
    >
      <div className="mc-card-top">
        <span className="mc-card-date">{formatDate(match.createdAt)}</span>
        <span className="mc-card-badge">GENTHEUS</span>
      </div>

      <div className="mc-card-team-row">
        <span className="mc-card-crest">{crestInitials(match.team1_name)}</span>
        <span className="mc-card-team-name">{match.team1_name}</span>
        <span className="mc-card-team-score">{inn1.total_runs}/{inn1.total_wickets}</span>
      </div>
      <div className="mc-card-team-row">
        <span className="mc-card-crest mc-card-crest-muted">{crestInitials(match.team2_name)}</span>
        <span className="mc-card-team-name">{match.team2_name}</span>
        <span className="mc-card-team-score mc-card-team-score-muted">
          {inn2 ? `${inn2.total_runs}/${inn2.total_wickets}` : "Bowled"}
        </span>
      </div>

      <p className="mc-card-result">{resultSummary(match.team1_name, inn1, match.team2_name, inn2)}</p>
    </div>
  );
}

function Matches({ user }) {
  const navigate = useNavigate();
  const [matches, setMatches] = useState(() => getMatches(user.uid));
  const [query, setQuery] = useState("");
  const [sortOrder, setSortOrder] = useState("newest");

  useEffect(() => onMatchesChanged(() => setMatches(getMatches(user.uid))), [user.uid]);

  const refresh = () => setMatches(getMatches(user.uid));

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    let list = matches;
    if (q) {
      list = list.filter(
        (m) => m.team1_name.toLowerCase().includes(q) || m.team2_name.toLowerCase().includes(q)
      );
    }
    return [...list].sort((a, b) =>
      sortOrder === "newest"
        ? new Date(b.createdAt) - new Date(a.createdAt)
        : new Date(a.createdAt) - new Date(b.createdAt)
    );
  }, [matches, query, sortOrder]);

  return (
    <div className="mc-page">
      <div className="mc-page-head">
        <h1 className="mc-heading">Matches</h1>
        <input
          type="text"
          className="mc-search"
          placeholder="Search previous matches…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        <div className="mc-actions">
          <div className="mc-actions-group">
            <button type="button" className="mc-btn mc-btn-ghost" onClick={refresh}>
              Refresh
            </button>
            <button
              type="button"
              className="mc-btn mc-btn-ghost"
              onClick={() => setSortOrder((o) => (o === "newest" ? "oldest" : "newest"))}
            >
              {sortOrder === "newest" ? "Newest first" : "Oldest first"}
            </button>
          </div>
          <button type="button" className="mc-btn mc-btn-cta" onClick={() => navigate("/matches/new")}>
            <span className="mc-btn-cta-icon" aria-hidden="true">⚡</span>
            Gentheus
          </button>
        </div>
      </div>

      {matches.length === 0 ? (
        <div className="mc-empty">No matches yet. Hit Gentheus to generate your first one.</div>
      ) : visible.length === 0 ? (
        <div className="mc-empty">No matches found for "{query}".</div>
      ) : (
        <div className="mc-grid">
          {visible.map((m) => (
            <MatchCard key={m.id} match={m} />
          ))}
        </div>
      )}
    </div>
  );
}

export default Matches;
