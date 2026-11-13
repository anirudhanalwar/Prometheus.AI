import { useEffect, useRef, useState } from "react";
import { searchPlayersByIdPrefix } from "./siteBPlayers";

const SEARCH_DEBOUNCE_MS = 220;
const MIN_QUERY_LEN = 3;

const ROLE_LABEL = {
  "wicketkeeper-batsman": "Wicketkeeper-Batsman",
  batsman: "Batsman",
};

function Initial({ name }) {
  return <span className="gn-pp-avatar-initial">{(name || "?").trim().charAt(0).toUpperCase()}</span>;
}

// Dropdown "type a Player ID, pick the real profile" combobox, backed by
// Site B's registered-player database. Falls back to a plain free-text
// name (today's behavior) for anyone without an account over there —
// selecting a match is optional, never required to fill the row.
function PlayerPicker({ index, player, onChange }) {
  const [query, setQuery] = useState(player.name || "");
  const [matches, setMatches] = useState([]);
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [highlighted, setHighlighted] = useState(0);
  const rootRef = useRef(null);
  const requestIdRef = useRef(0);

  const linked = Boolean(player.linkedUid);

  useEffect(() => {
    setQuery(player.name || "");
  }, [player.linkedUid]);

  useEffect(() => {
    if (linked) return;
    const trimmed = query.trim();
    if (trimmed.length < MIN_QUERY_LEN) {
      setMatches([]);
      setLoading(false);
      return;
    }

    const requestId = ++requestIdRef.current;
    setLoading(true);
    const timer = setTimeout(async () => {
      try {
        const results = await searchPlayersByIdPrefix(trimmed);
        if (requestIdRef.current === requestId) {
          setMatches(results);
          setHighlighted(0);
        }
      } catch (err) {
        console.error("Player lookup failed:", err);
        if (requestIdRef.current === requestId) setMatches([]);
      } finally {
        if (requestIdRef.current === requestId) setLoading(false);
      }
    }, SEARCH_DEBOUNCE_MS);

    return () => clearTimeout(timer);
  }, [query, linked]);

  useEffect(() => {
    const handleClickOutside = (e) => {
      if (rootRef.current && !rootRef.current.contains(e.target)) setOpen(false);
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  const selectMatch = (match) => {
    onChange({
      ...player,
      name: match.name,
      photo: match.portrait || player.photo,
      linkedUid: match.uid,
    });
    setQuery(match.name);
    setOpen(false);
  };

  const unlink = () => {
    onChange({ ...player, linkedUid: null });
    setOpen(false);
  };

  const handleKeyDown = (e) => {
    if (!open || matches.length === 0) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setHighlighted((h) => Math.min(matches.length - 1, h + 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setHighlighted((h) => Math.max(0, h - 1));
    } else if (e.key === "Enter") {
      e.preventDefault();
      selectMatch(matches[highlighted]);
    } else if (e.key === "Escape") {
      setOpen(false);
    }
  };

  if (linked) {
    return (
      <div className="gn-pp-linked" ref={rootRef}>
        <span className="gn-pp-avatar">
          {player.photo ? <img src={player.photo} alt="" /> : <Initial name={player.name} />}
        </span>
        <div className="gn-pp-linked-text">
          <span className="gn-pp-linked-name">{player.name}</span>
          <span className="gn-pp-linked-badge">Linked profile</span>
        </div>
        <button type="button" className="gn-pp-unlink" onClick={unlink} title="Unlink profile">
          ×
        </button>
      </div>
    );
  }

  return (
    <div className="gn-pp" ref={rootRef}>
      <input
        type="text"
        className="gn-player-name-input"
        placeholder={`Player ${index + 1} name or ID`}
        value={query}
        onChange={(e) => {
          setQuery(e.target.value);
          onChange({ ...player, name: e.target.value, linkedUid: null });
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onKeyDown={handleKeyDown}
      />

      {open && query.trim().length >= MIN_QUERY_LEN && (
        <div className="gn-pp-dropdown">
          {loading && <div className="gn-pp-dropdown-status">Searching…</div>}
          {!loading && matches.length === 0 && (
            <div className="gn-pp-dropdown-status">No registered player with that ID — will be saved as a plain name.</div>
          )}
          {!loading &&
            matches.map((m, i) => (
              <button
                type="button"
                key={m.uid}
                className={`gn-pp-option ${i === highlighted ? "active" : ""}`}
                onMouseEnter={() => setHighlighted(i)}
                onClick={() => selectMatch(m)}
              >
                <span className="gn-pp-avatar">
                  {m.portrait ? <img src={m.portrait} alt="" /> : <Initial name={m.name} />}
                </span>
                <span className="gn-pp-option-text">
                  <span className="gn-pp-option-name">{m.name || "Unnamed player"}</span>
                  <span className="gn-pp-option-meta">
                    {ROLE_LABEL[m.role] || "Player"} · <code>{m.uid}</code>
                  </span>
                </span>
              </button>
            ))}
        </div>
      )}
    </div>
  );
}

export default PlayerPicker;
