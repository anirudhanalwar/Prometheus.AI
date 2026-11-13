import { useRef, useState } from "react";
import { resizeImageFile } from "../gentheus/imageUtils";
import pitchExampleImg from "../assets/pitch-example.jpg";
import "./pitchLab.css";

const API_BASE = import.meta.env.VITE_API_BASE || "http://127.0.0.1:8000";

const CLASS_LABELS = {
  batting_friendly: "Batting Friendly",
  bowling_friendly: "Bowling Friendly",
  seam_friendly: "Seam Friendly",
  spin_friendly: "Spin Friendly",
};

function formatPercent(v) {
  return `${Math.round(v * 100)}%`;
}

function PitchLab() {
  const fileInputRef = useRef(null);
  const [imageDataUrl, setImageDataUrl] = useState(null);
  const [fileName, setFileName] = useState("");
  const [analyzing, setAnalyzing] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);

  const handleFileChange = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setResult(null);
    setError(null);
    try {
      const dataUrl = await resizeImageFile(file);
      setImageDataUrl(dataUrl);
      setFileName(file.name);
    } catch {
      setError({ reason: "unreadable_file", message: "Couldn't read that image — try a different file." });
    }
  };

  const handleAnalyze = async () => {
    if (!imageDataUrl || analyzing) return;
    setAnalyzing(true);
    setError(null);
    setResult(null);

    let res;
    try {
      res = await fetch(`${API_BASE}/api/pitch-analysis`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ image_base64: imageDataUrl }),
      });
    } catch {
      setError({
        reason: "network",
        message: "Couldn't reach the pitch-analysis backend. Make sure it's running.",
      });
      setAnalyzing(false);
      return;
    }

    const data = await res.json().catch(() => null);
    if (!res.ok) {
      setError(data?.detail || { reason: "unknown", message: `Analysis failed (${res.status}).` });
      setAnalyzing(false);
      return;
    }

    setResult(data);
    setAnalyzing(false);
  };

  const handleRemove = () => {
    setImageDataUrl(null);
    setFileName("");
    setResult(null);
    setError(null);
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  const sortedProbs = result ? Object.entries(result.probabilities).sort((a, b) => b[1] - a[1]) : [];

  return (
    <div className="pl-page">
      <div className="pl-head">
        <h1 className="pl-heading">Pitch Lab</h1>
        <p className="pl-sub">Upload a photo of the pitch surface to get an AI-generated pitch report.</p>
      </div>

      <div className="pl-card">
        <div
          className={`pl-dropzone ${imageDataUrl ? "has-image" : ""}`}
          role="button"
          tabIndex={0}
          onClick={() => fileInputRef.current?.click()}
          onKeyDown={(e) => e.key === "Enter" && fileInputRef.current?.click()}
        >
          {imageDataUrl ? (
            <img src={imageDataUrl} alt="Selected pitch" className="pl-preview-img" />
          ) : (
            <div className="pl-dropzone-placeholder">
              <span className="pl-dropzone-icon" aria-hidden="true">📷</span>
              <span className="pl-dropzone-text">Click to upload a pitch photo</span>
              <span className="pl-dropzone-hint">A tight shot with the pitch filling most of the frame works best</span>
            </div>
          )}
        </div>
        <input
          ref={fileInputRef}
          type="file"
          accept="image/*"
          className="pl-file-input"
          onChange={handleFileChange}
        />

        {imageDataUrl && (
          <div className="pl-filebar">
            <span className="pl-filename">{fileName}</span>
            <button type="button" className="pl-btn pl-btn-ghost" onClick={handleRemove}>
              Remove
            </button>
          </div>
        )}

        <button
          type="button"
          className="pl-btn pl-btn-cta"
          onClick={handleAnalyze}
          disabled={!imageDataUrl || analyzing}
        >
          {analyzing ? "Analyzing…" : "Analyze Pitch"}
        </button>

        {error?.reason === "bad_framing" ? (
          <div className="pl-framing-guide">
            <p className="pl-framing-guide-text">{error.message}</p>
            <div className="pl-framing-guide-example">
              <img
                src={pitchExampleImg}
                alt="Example of a correctly framed pitch photo, with the pitch strip filling most of the frame"
                className="pl-framing-guide-img"
              />
              <span className="pl-framing-guide-caption">
                Upload something like this — the pitch strip filling most of the frame
              </span>
            </div>
          </div>
        ) : (
          error && <div className="pl-error">{error.message}</div>
        )}
      </div>

      {result && (
        <div className="pl-card pl-result">
          <div className="pl-result-top">
            <span className="pl-result-label">Predicted</span>
            <span className="pl-result-class">
              {CLASS_LABELS[result.predicted_class] || result.predicted_class}
            </span>
            <span className="pl-result-confidence">{formatPercent(result.confidence)} confidence</span>
          </div>

          <div className="pl-bars">
            {sortedProbs.map(([cls, p]) => (
              <div className="pl-bar-row" key={cls}>
                <span className="pl-bar-label">{CLASS_LABELS[cls] || cls}</span>
                <div className="pl-bar-track">
                  <div
                    className={`pl-bar-fill ${cls === result.predicted_class ? "top" : ""}`}
                    style={{ width: formatPercent(p) }}
                  />
                </div>
                <span className="pl-bar-value">{formatPercent(p)}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

export default PitchLab;
