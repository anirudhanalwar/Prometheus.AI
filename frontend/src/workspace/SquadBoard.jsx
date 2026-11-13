import { useEffect, useState } from "react";
import { Link, useOutletContext } from "react-router-dom";
import benchImg from "../assets/bench.png";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";
const XI_SIZE = 11;
const MAX_OVERSEAS_IN_XI = 4;

// Percentage coordinates for 11 players arranged around the oval, avoiding
// the center pitch strip (which sits roughly in the 44%-56% x-band).
const PITCH_POSITIONS = [
  { top: "13%", left: "18%" },
  { top: "10%", left: "38%" },
  { top: "10%", left: "62%" },
  { top: "13%", left: "82%" },
  { top: "46%", left: "9%" },
  { top: "46%", left: "27%" },
  { top: "46%", left: "73%" },
  { top: "46%", left: "91%" },
  { top: "84%", left: "25%" },
  { top: "84%", left: "50%" },
  { top: "84%", left: "75%" },
];

// The overseas cap covers the Playing XI and the Impact Player together —
// a 12th overseas pick is still an overseas pick that can take the field.
function totalForeignCount(xiList, impact) {
  return xiList.filter((p) => p.is_foreign).length + (impact?.is_foreign ? 1 : 0);
}

// The Playing XI (not the Impact Player, who's a substitute, not a starter)
// must always include at least one wicketkeeper.
function xiHasWicketkeeper(xiList) {
  return xiList.some((p) => p.is_wicketkeeper);
}

function initials(name) {
  return name
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join("");
}

function pickRandomXI(players) {
  const mustInclude = players.filter(
    (p) => p.is_captain || p.is_vice_captain || p.is_wicketkeeper
  );
  const guaranteed = mustInclude.slice(0, XI_SIZE);
  const guaranteedSlots = new Set(guaranteed.map((p) => p.slot_number));
  const rest = players.filter((p) => !guaranteedSlots.has(p.slot_number));
  const shuffled = [...rest].sort(() => Math.random() - 0.5);

  // Fill the remaining slots respecting the overseas cap where possible —
  // prefer domestic fills once the guaranteed picks (captain/VC/WK) are
  // already at or near 4 overseas, so a fresh random XI doesn't start out
  // already breaking the same rule the drag-and-drop check enforces.
  const slotsToFill = XI_SIZE - guaranteed.length;
  let foreignCount = guaranteed.filter((p) => p.is_foreign).length;
  const fill = [];
  for (const p of shuffled) {
    if (fill.length >= slotsToFill) break;
    if (p.is_foreign && foreignCount >= MAX_OVERSEAS_IN_XI) continue;
    fill.push(p);
    if (p.is_foreign) foreignCount++;
  }
  if (fill.length < slotsToFill) {
    const filledSlots = new Set(fill.map((p) => p.slot_number));
    for (const p of shuffled) {
      if (fill.length >= slotsToFill) break;
      if (!filledSlots.has(p.slot_number)) fill.push(p);
    }
  }

  const xi = [...guaranteed, ...fill];
  const xiSlots = new Set(xi.map((p) => p.slot_number));
  // No auto-pick for Impact Player — it starts empty, a deliberate choice
  // the user drags in, rather than a 12th random guess.
  const bench = players.filter((p) => !xiSlots.has(p.slot_number));
  return { xi, bench, impactPlayer: null };
}

// A squad that already has a saved lineup carries in_starting_xi/xi_order/
// is_impact_player on each player row (persisted via PUT .../lineup). Reuse
// that arrangement instead of re-randomizing on every load/refresh.
function pickSavedXI(players) {
  const saved = players.filter((p) => p.in_starting_xi);
  if (saved.length !== XI_SIZE) return null;
  const xi = [...saved].sort((a, b) => a.xi_order - b.xi_order);
  const xiSlots = new Set(xi.map((p) => p.slot_number));
  const impactPlayer = players.find((p) => p.is_impact_player && !xiSlots.has(p.slot_number)) || null;
  const bench = players.filter(
    (p) => !xiSlots.has(p.slot_number) && p.slot_number !== impactPlayer?.slot_number
  );
  return { xi, bench, impactPlayer };
}

function PlayerCoin({ player }) {
  const [imgFailed, setImgFailed] = useState(false);
  const showPhoto = player.photo_url && !imgFailed;

  return (
    <div className="coin">
      {showPhoto ? (
        <img
          src={player.photo_url}
          alt={player.name}
          className="coin-photo"
          onError={() => setImgFailed(true)}
        />
      ) : (
        <div className="coin-fallback">{initials(player.name)}</div>
      )}
    </div>
  );
}

function PitchSlot({ player, index, onDragStartXi, onDropOnXi, isDragOver, onDragEnter, onDragLeave }) {
  return (
    <div
      className={`pitch-slot ${isDragOver ? "drag-over" : ""}`}
      style={{ top: PITCH_POSITIONS[index].top, left: PITCH_POSITIONS[index].left }}
      draggable
      onDragStart={(e) => onDragStartXi(e, player)}
      onDragOver={(e) => e.preventDefault()}
      onDragEnter={() => onDragEnter(index)}
      onDragLeave={() => onDragLeave(index)}
      onDrop={(e) => onDropOnXi(e, index)}
    >
      <PlayerCoin player={player} />
      <div className="pitch-name">
        {player.name}
        {player.is_captain ? " (C)" : ""}
      </div>
      <div className="pitch-badges">
        {player.is_vice_captain && <span className="badge badge-vc">VC</span>}
        {player.is_wicketkeeper && <span className="badge badge-wk">WK</span>}
        {player.is_foreign && <span className="badge badge-os">OS</span>}
        {player.injury_status !== "Fit" && <span className="badge badge-injury">{player.injury_status}</span>}
      </div>
    </div>
  );
}

function ImpactSlot({ player, onDragStartImpact, onDropOnImpact, isDragOver, onDragEnter, onDragLeave }) {
  return (
    <div
      className={`impact-slot ${isDragOver ? "drag-over" : ""} ${player ? "filled" : "empty"}`}
      draggable={Boolean(player)}
      onDragStart={(e) => player && onDragStartImpact(e, player)}
      onDragOver={(e) => e.preventDefault()}
      onDragEnter={onDragEnter}
      onDragLeave={onDragLeave}
      onDrop={onDropOnImpact}
    >
      {player ? (
        <>
          <PlayerCoin player={player} />
          <div className="pitch-name">{player.name}</div>
          <div className="pitch-badges">
            {player.is_foreign && <span className="badge badge-os">OS</span>}
            {player.injury_status !== "Fit" && <span className="badge badge-injury">{player.injury_status}</span>}
          </div>
        </>
      ) : (
        <div className="impact-slot-placeholder">+ Impact Player</div>
      )}
      <div className="impact-slot-label">IMPACT PLAYER</div>
    </div>
  );
}

function BenchSeat({ player, index, onDragStartBench, onDropOnBench, isDragOver, onDragEnter, onDragLeave }) {
  return (
    <div
      className={`bench-seat ${isDragOver ? "drag-over" : ""}`}
      draggable
      onDragStart={(e) => onDragStartBench(e, player)}
      onDragOver={(e) => e.preventDefault()}
      onDragEnter={() => onDragEnter(index)}
      onDragLeave={() => onDragLeave(index)}
      onDrop={(e) => onDropOnBench(e, index)}
    >
      <PlayerCoin player={player} />
      <div className="bench-seat-name">{player.name}</div>
      <div className="bench-seat-badges">
        {player.is_wicketkeeper && <span className="badge badge-wk">WK</span>}
        {player.is_foreign && <span className="badge badge-os">OS</span>}
        {player.injury_status !== "Fit" && <span className="badge badge-injury">{player.injury_status}</span>}
      </div>
    </div>
  );
}

function SquadBoard() {
  const { squad, teamType, user } = useOutletContext();
  const players = squad?.players || [];

  const [xi, setXi] = useState([]);
  const [bench, setBench] = useState([]);
  const [impactPlayer, setImpactPlayer] = useState(null);
  const [dragOver, setDragOver] = useState(null); // { zone: 'xi' | 'bench' | 'impact', index }
  const [pickedForPlayers, setPickedForPlayers] = useState(null);
  const [alert, setAlert] = useState("");

  useEffect(() => {
    if (!alert) return;
    const timer = setTimeout(() => setAlert(""), 3500);
    return () => clearTimeout(timer);
  }, [alert]);

  const lineupUrl =
    teamType === "opposition" && squad?.team_id
      ? `${API_BASE}/api/opposition-teams/${user.uid}/${squad.team_id}/lineup`
      : `${API_BASE}/api/squad/${user.uid}/own/lineup`;

  const saveLineup = (nextXi, nextBench, nextImpactPlayer) => {
    fetch(lineupUrl, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        xi: nextXi.map((p) => p.slot_number),
        bench: nextBench.map((p) => p.slot_number),
        impact_player: nextImpactPlayer ? nextImpactPlayer.slot_number : null,
      }),
    }).catch(() => {});
  };

  useEffect(() => {
    if (players.length !== 25 || players === pickedForPlayers) return;

    const saved = pickSavedXI(players);
    if (saved) {
      setXi(saved.xi);
      setBench(saved.bench);
      setImpactPlayer(saved.impactPlayer);
    } else {
      const picked = pickRandomXI(players);
      setXi(picked.xi);
      setBench(picked.bench);
      setImpactPlayer(picked.impactPlayer);
      saveLineup(picked.xi, picked.bench, picked.impactPlayer);
    }
    setPickedForPlayers(players);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [players]);

  if (players.length !== 25) {
    if (teamType === "opposition") {
      if (!squad?.team_id) {
        return (
          <div className="squad-empty-state">
            <p className="squad-empty-text">No opposition team selected yet.</p>
            <Link className="squad-empty-cta" to="/prometheus">
              Choose a Team
            </Link>
          </div>
        );
      }
      return (
        <div className="squad-empty-state">
          <p className="squad-empty-text">{squad.team_name} has no squad details yet.</p>
          <Link className="squad-empty-cta" to="/prometheus">
            Enter Details
          </Link>
        </div>
      );
    }

    return (
      <div className="squad-empty-state">
        <p className="squad-empty-text">Your squad isn't complete yet.</p>
        <Link className="squad-empty-cta" to="/prometheus">
          Enter Squad
        </Link>
      </div>
    );
  }

  const handleDragStartXi = (e, player) => {
    e.dataTransfer.setData("text/plain", JSON.stringify({ slotNumber: player.slot_number, source: "xi" }));
  };

  const handleDragStartBench = (e, player) => {
    e.dataTransfer.setData("text/plain", JSON.stringify({ slotNumber: player.slot_number, source: "bench" }));
  };

  const handleDragStartImpact = (e, player) => {
    e.dataTransfer.setData("text/plain", JSON.stringify({ slotNumber: player.slot_number, source: "impact" }));
  };

  const handleDropOnXi = (e, targetIndex) => {
    e.preventDefault();
    setDragOver(null);
    const data = JSON.parse(e.dataTransfer.getData("text/plain"));

    if (data.source === "bench") {
      const draggedPlayer = bench.find((p) => p.slot_number === data.slotNumber);
      if (!draggedPlayer) return;
      const displaced = xi[targetIndex];

      const nextTotalForeign =
        totalForeignCount(xi, impactPlayer) - (displaced?.is_foreign ? 1 : 0) + (draggedPlayer.is_foreign ? 1 : 0);
      if (nextTotalForeign > MAX_OVERSEAS_IN_XI) {
        setAlert(`Only ${MAX_OVERSEAS_IN_XI} overseas players allowed (Playing XI + Impact Player combined).`);
        return;
      }

      const newXi = [...xi];
      newXi[targetIndex] = draggedPlayer;

      if (!xiHasWicketkeeper(newXi)) {
        setAlert("Playing XI must include at least 1 wicketkeeper.");
        return;
      }

      const newBench = bench.filter((p) => p.slot_number !== data.slotNumber);
      if (displaced) newBench.push(displaced);
      setXi(newXi);
      setBench(newBench);
      saveLineup(newXi, newBench, impactPlayer);
    } else if (data.source === "xi") {
      // Swapping two XI slots never changes the overseas count in the XI —
      // including foreign-for-foreign — so no cap check is needed here.
      const draggedIndex = xi.findIndex((p) => p.slot_number === data.slotNumber);
      if (draggedIndex === -1 || draggedIndex === targetIndex) return;
      const newXi = [...xi];
      [newXi[draggedIndex], newXi[targetIndex]] = [newXi[targetIndex], newXi[draggedIndex]];
      setXi(newXi);
      saveLineup(newXi, bench, impactPlayer);
    }
  };

  const handleDropOnBench = (e, targetIndex) => {
    e.preventDefault();
    setDragOver(null);
    const data = JSON.parse(e.dataTransfer.getData("text/plain"));

    if (data.source === "xi") {
      const xiIndex = xi.findIndex((p) => p.slot_number === data.slotNumber);
      if (xiIndex === -1) return;
      const draggedPlayer = xi[xiIndex];
      const newBench = [...bench];
      const displaced = newBench[targetIndex];
      newBench[targetIndex] = draggedPlayer;
      const newXi = [...xi];
      newXi[xiIndex] = displaced;

      if (!xiHasWicketkeeper(newXi)) {
        setAlert("Playing XI must include at least 1 wicketkeeper.");
        return;
      }

      setXi(newXi);
      setBench(newBench);
      saveLineup(newXi, newBench, impactPlayer);
    } else if (data.source === "impact") {
      if (!impactPlayer || impactPlayer.slot_number !== data.slotNumber) return;
      const newBench = [...bench];
      const displaced = newBench[targetIndex];
      newBench[targetIndex] = impactPlayer;
      if (displaced) newBench.push(displaced);
      setBench(newBench);
      setImpactPlayer(null);
      saveLineup(xi, newBench, null);
    }
  };

  const handleDropOnImpact = (e) => {
    e.preventDefault();
    setDragOver(null);
    const data = JSON.parse(e.dataTransfer.getData("text/plain"));
    if (data.source !== "bench") return;

    const draggedPlayer = bench.find((p) => p.slot_number === data.slotNumber);
    if (!draggedPlayer) return;

    const nextTotalForeign =
      totalForeignCount(xi, impactPlayer) - (impactPlayer?.is_foreign ? 1 : 0) + (draggedPlayer.is_foreign ? 1 : 0);
    if (nextTotalForeign > MAX_OVERSEAS_IN_XI) {
      setAlert(`Only ${MAX_OVERSEAS_IN_XI} overseas players allowed (Playing XI + Impact Player combined).`);
      return;
    }

    const newBench = bench.filter((p) => p.slot_number !== data.slotNumber);
    if (impactPlayer) newBench.push(impactPlayer);
    setBench(newBench);
    setImpactPlayer(draggedPlayer);
    saveLineup(xi, newBench, draggedPlayer);
  };

  if (xi.length !== XI_SIZE) {
    return <div className="workspace-loading">Loading squad…</div>;
  }

  const foreignTotal = totalForeignCount(xi, impactPlayer);

  // Two bench graphics — split the bench roughly in half, in squad order,
  // so each one holds a manageable handful of seats.
  const benchMid = Math.ceil(bench.length / 2);
  const benchA = bench.slice(0, benchMid);
  const benchB = bench.slice(benchMid);

  const benchSeatProps = (player, index) => ({
    player,
    index,
    onDragStartBench: handleDragStartBench,
    onDropOnBench: handleDropOnBench,
    isDragOver: dragOver?.zone === "bench" && dragOver.index === index,
    onDragEnter: (i) => setDragOver({ zone: "bench", index: i }),
    onDragLeave: (i) => setDragOver((prev) => (prev?.zone === "bench" && prev.index === i ? null : prev)),
  });

  return (
    <div className="squad-board">
      {alert && <div className="squad-alert">{alert}</div>}

      <div className="pitch-wrap">
        <div className="pitch-oval">
          <ImpactSlot
            player={impactPlayer}
            onDragStartImpact={handleDragStartImpact}
            onDropOnImpact={handleDropOnImpact}
            isDragOver={dragOver?.zone === "impact"}
            onDragEnter={() => setDragOver({ zone: "impact" })}
            onDragLeave={() => setDragOver((prev) => (prev?.zone === "impact" ? null : prev))}
          />
          {xi.map((player, index) => (
            <PitchSlot
              key={player.slot_number}
              player={player}
              index={index}
              onDragStartXi={handleDragStartXi}
              onDropOnXi={handleDropOnXi}
              isDragOver={dragOver?.zone === "xi" && dragOver.index === index}
              onDragEnter={(i) => setDragOver({ zone: "xi", index: i })}
              onDragLeave={(i) =>
                setDragOver((prev) => (prev?.zone === "xi" && prev.index === i ? null : prev))
              }
            />
          ))}
        </div>
      </div>

      <div className="bench-wrap">
        <div className="bench-heading">
          Bench ({bench.length}) &nbsp;·&nbsp; Overseas (XI + Impact): {foreignTotal}/{MAX_OVERSEAS_IN_XI}
        </div>
        <div className="bench-groups">
          <div className="bench-group">
            <img src={benchImg} alt="" className="bench-image" />
            <div className="bench-seats">
              {benchA.map((player, i) => (
                <BenchSeat key={player.slot_number} {...benchSeatProps(player, i)} />
              ))}
            </div>
          </div>
          <div className="bench-group">
            <img src={benchImg} alt="" className="bench-image" />
            <div className="bench-seats">
              {benchB.map((player, i) => (
                <BenchSeat key={player.slot_number} {...benchSeatProps(player, benchMid + i)} />
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

export default SquadBoard;
