// Looks up registered players directly from Firestore — Site A and Site B
// ("promotheus2") share one Firebase project now, so this is just a normal
// query against the same `players` collection Site B's own app reads,
// gated by "you must be signed in" (see promotheus2/firestore.rules), not
// a public-everyone rule and not a separate backend/admin-key bridge.
import { collection, doc, getDoc, query, orderBy, startAt, endAt, limit, getDocs } from "firebase/firestore";
import { db } from "../firebase";

function toPlayerCard(uid, data) {
  return {
    uid,
    name: data?.profile?.name || "",
    role: data?.profile?.role || "",
    bowlingType: data?.profile?.bowlingType || "",
    portrait: data?.portrait || null,
  };
}

// Prefix search over the players collection's document IDs (the Player ID
// shown on Site B's profile page). Ordering by document ID and
// range-bounding [prefix, prefix+) gives exact "starts with" matching with
// no extra Firestore index required.
export async function searchPlayersByIdPrefix(prefix, max = 6) {
  const trimmed = prefix.trim();
  if (!trimmed) return [];

  const playersRef = collection(db, "players");
  const q = query(playersRef, orderBy("__name__"), startAt(trimmed), endAt(trimmed + ""), limit(max));

  const snap = await getDocs(q);
  return snap.docs.map((d) => toPlayerCard(d.id, d.data()));
}

export async function getPlayerById(uid) {
  const snap = await getDoc(doc(db, "players", uid));
  return snap.exists() ? toPlayerCard(uid, snap.data()) : null;
}
