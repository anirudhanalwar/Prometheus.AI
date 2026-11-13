import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import PitchAnalysis from "../prometheus/PitchAnalysis";
import "../prometheus/prometheus.css";
import "./pitchReport.css";

const PITCH_REPORT_KEY = "prometheusPitchReport";

function PitchReport() {
  const [result, setResult] = useState(undefined); // undefined = not read yet

  useEffect(() => {
    const raw = sessionStorage.getItem(PITCH_REPORT_KEY);
    setResult(raw ? JSON.parse(raw) : null);
  }, []);

  if (result === undefined) return null;

  if (result === null) {
    return (
      <div className="pitch-report-empty">
        <p>No pitch analysis has been run yet.</p>
        <Link to="/prometheus" className="pitch-report-link">
          Run an analysis
        </Link>
      </div>
    );
  }

  if (result.error) {
    return (
      <div className="pitch-report-empty">
        <h2 className="pitch-report-empty-heading">
          {result.notDetected ? "Pitch Not Detected" : "Analysis Failed"}
        </h2>
        <p className="pitch-report-error-text">{result.error}</p>
        <Link to="/prometheus" className="pitch-report-link">
          Try again
        </Link>
      </div>
    );
  }

  return (
    <div className="pitch-report-page">
      <div className="pitch-report-heading">
        <h2>Pitch Report</h2>
        <p>Live output from the pitch-detector and pitch-classifier models — no generated commentary.</p>
      </div>
      <PitchAnalysis data={result.data} />
    </div>
  );
}

export default PitchReport;
