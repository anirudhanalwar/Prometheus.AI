import { useState } from "react";
import logo from "../assets/logo.png";
import PitchAnalysis from "./PitchAnalysis";
import "./prometheus.css";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";
const MAX_DIM = 1280;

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

function Prometheus({ user, onLogout }) {
  const [pitchImage, setPitchImage] = useState(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [analysis, setAnalysis] = useState(null);
  const [error, setError] = useState("");

  const resetResult = () => {
    setAnalysis(null);
    setError("");
  };

  const handlePitchImageChange = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    resetResult();
    try {
      setPitchImage(await resizeImageFile(file));
    } catch {
      setError("Could not read that image. Try a different file.");
    }
  };

  const handleRemoveImage = () => {
    setPitchImage(null);
    resetResult();
  };

  const handleAnalyze = async () => {
    if (!pitchImage || analyzing) return;
    setAnalyzing(true);
    resetResult();
    try {
      const res = await fetch(`${API_BASE}/api/pitch-analysis`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ image_base64: pitchImage }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        throw new Error(body?.detail || "Analysis failed. Try again.");
      }
      setAnalysis(await res.json());
    } catch (err) {
      setError(err.message || "Could not reach the server. Is the backend running?");
    } finally {
      setAnalyzing(false);
    }
  };

  return (
    <main className="prometheus-page">
      <header className="prometheus-header">
        <h1 className="prometheus-title">Prometheus</h1>
        <div className="prometheus-header-right">
          <span className="user-email">{user.email}</span>
          <button className="logout-button" onClick={onLogout}>Log out</button>
        </div>
      </header>

      <section className="prometheus-hero">
        <div className="pitch-upload">
          <span className="field-label">Pitch Image</span>
          <p className="pitch-upload-hint">
            Works best on a close-up photo of the bare pitch surface — not a wide shot of the match.
          </p>
          {pitchImage ? (
            <div className="pitch-upload-preview-wrap">
              <img src={pitchImage} alt="Uploaded pitch" className="pitch-upload-preview" />
              <div>
                <button
                  type="button"
                  className="pitch-upload-change"
                  onClick={() => document.getElementById("pitch-image-input").click()}
                >
                  Change Image
                </button>
                <button type="button" className="pitch-upload-remove" onClick={handleRemoveImage}>
                  Remove
                </button>
              </div>
            </div>
          ) : (
            <button
              type="button"
              className="pitch-upload-dropzone"
              onClick={() => document.getElementById("pitch-image-input").click()}
            >
              + Upload a pitch photo
            </button>
          )}
          <input
            id="pitch-image-input"
            type="file"
            accept="image/*"
            className="pitch-upload-input"
            onChange={handlePitchImageChange}
          />
        </div>

        <button
          type="button"
          className="call-prometheus-btn"
          onClick={handleAnalyze}
          disabled={!pitchImage || analyzing}
        >
          <img src={logo} alt="" className="call-prometheus-logo" />
          <span>{analyzing ? "Analyzing…" : "Call Prometheus"}</span>
        </button>

        {error && <div className="pitch-analysis-error">{error}</div>}
        {analysis && <PitchAnalysis data={analysis} />}
      </section>
    </main>
  );
}

export default Prometheus;
