import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { getMatch } from "../gentheus/matchStore";
import MatchTabs from "../components/MatchTabs";
import "./matchDetail.css";

function MatchDetail({ user }) {
  const { matchId } = useParams();
  const navigate = useNavigate();
  const [match, setMatch] = useState(undefined);

  useEffect(() => {
    setMatch(getMatch(user.uid, matchId));
  }, [user.uid, matchId]);

  if (match === undefined) {
    return <div className="md-loading">Loading match…</div>;
  }

  if (match === null) {
    return (
      <div className="md-loading">
        Match not found.{" "}
        <button type="button" className="md-back-link" onClick={() => navigate("/matches")}>
          Back to Matches
        </button>
      </div>
    );
  }

  return (
    <div className="md-page">
      <div className="md-header">
        <button type="button" className="md-back-btn" onClick={() => navigate("/matches")}>
          ← Matches
        </button>
      </div>

      <MatchTabs match={match} />
    </div>
  );
}

export default MatchDetail;
