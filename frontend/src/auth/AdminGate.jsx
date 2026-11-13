import { useState } from "react";
import "./adminGate.css";

// Cosmetic gate only — hardcoded client-side, visible to anyone reading the
// bundle. Keeps casual visitors out of this single-admin tool; it is not
// what protects the shared database (Firestore's own rules, backed by a
// real signed-in Firebase session, do that — see App.jsx).
const ADMIN_USERNAME = "admin123";
const ADMIN_PASSWORD = "admin123";
const STORAGE_KEY = "prometheus:admin-unlocked";

function AdminGate({ children }) {
  const [unlocked, setUnlocked] = useState(() => localStorage.getItem(STORAGE_KEY) === "true");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");

  if (unlocked) return children;

  const handleSubmit = (e) => {
    e.preventDefault();
    if (username === ADMIN_USERNAME && password === ADMIN_PASSWORD) {
      localStorage.setItem(STORAGE_KEY, "true");
      setUnlocked(true);
    } else {
      setError("Wrong username or password.");
    }
  };

  return (
    <div className="admin-gate">
      <form className="admin-gate-card" onSubmit={handleSubmit}>
        <span className="admin-gate-brand">PROMETHEUS</span>
        <h1 className="admin-gate-heading">Admin access</h1>

        <input
          className="admin-gate-input"
          type="text"
          placeholder="Username"
          value={username}
          onChange={(e) => {
            setUsername(e.target.value);
            setError("");
          }}
          autoFocus
        />
        <input
          className="admin-gate-input"
          type="password"
          placeholder="Password"
          value={password}
          onChange={(e) => {
            setPassword(e.target.value);
            setError("");
          }}
        />

        {error && <p className="admin-gate-error">{error}</p>}

        <button type="submit" className="admin-gate-btn">
          Enter
        </button>
      </form>
    </div>
  );
}

export default AdminGate;
