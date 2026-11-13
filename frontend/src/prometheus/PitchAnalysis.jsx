const CLASS_LABELS = {
  batting_friendly: "Batting Friendly",
  bowling_friendly: "Bowling Friendly",
  seam_friendly: "Seam Friendly",
  spin_friendly: "Spin Friendly",
};

function formatPercent(value) {
  return `${Math.round(value * 100)}%`;
}

// Renders the classifier's raw output — predicted class, its confidence,
// and the full probability spread — nothing generated or paraphrased.
function PitchAnalysis({ data }) {
  const entries = Object.entries(data.probabilities || {}).sort((a, b) => b[1] - a[1]);

  return (
    <div className="pitch-analysis">
      <div className="pitch-analysis-head">Model Prediction</div>

      <div className="pitch-analysis-result">
        <span className="pitch-analysis-predicted">
          {CLASS_LABELS[data.predicted_class] || data.predicted_class}
        </span>
        <span className="pitch-analysis-confidence">{formatPercent(data.confidence)} confidence</span>
      </div>

      {entries.length > 0 && (
        <div className="pitch-analysis-bars">
          {entries.map(([cls, prob]) => (
            <div className="pitch-analysis-bar-row" key={cls}>
              <span className="pitch-analysis-bar-label">{CLASS_LABELS[cls] || cls}</span>
              <div className="pitch-analysis-bar-track">
                <div className="pitch-analysis-bar-fill" style={{ width: formatPercent(prob) }} />
              </div>
              <span className="pitch-analysis-bar-value">{formatPercent(prob)}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export default PitchAnalysis;
