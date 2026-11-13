// Frontend-only persistence for Gentheus-generated matches — no backend
// involved. Scoped per Firebase uid, same pattern used elsewhere in the app.

const CHANGE_EVENT = "prometheus:matches-changed";

function storeKey(uid) {
  return `prometheus:matches:${uid}`;
}

export function getMatches(uid) {
  try {
    const raw = localStorage.getItem(storeKey(uid));
    const list = raw ? JSON.parse(raw) : [];
    return Array.isArray(list) ? list : [];
  } catch {
    return [];
  }
}

export function getMatch(uid, id) {
  return getMatches(uid).find((m) => m.id === id) || null;
}

export function saveMatch(uid, match) {
  const list = getMatches(uid).filter((m) => m.id !== match.id);
  list.unshift(match);
  localStorage.setItem(storeKey(uid), JSON.stringify(list));
  window.dispatchEvent(new Event(CHANGE_EVENT));
}

export function onMatchesChanged(callback) {
  window.addEventListener(CHANGE_EVENT, callback);
  window.addEventListener("storage", callback);
  return () => {
    window.removeEventListener(CHANGE_EVENT, callback);
    window.removeEventListener("storage", callback);
  };
}
