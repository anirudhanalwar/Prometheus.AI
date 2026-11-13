# Prometheus.AI — Product Requirements Document

**Status:** Draft v1 · **Date:** 2026-11-10 · **Owner:** Anirudh Analwar

Supersedes `plan.md` as the canonical product spec. `plan.md` is kept as-is (do not delete) because
its engineering checklist and "what's already built" audit are still accurate and useful as a
build-order reference — this document is the fuller, current scope: it folds in three pieces that
`plan.md` did not cover (the 3D ground viewer, the RAG design behind Prometheus, and a personalized
performance pipeline), and restates everything else in PRD form.

---

## 1. One-line pitch

A cricket social network where a community you build with friends can generate real match
scorecards and AI commentary, watch the lineup on a 3D ground view, and ask "Prometheus" — an
AI that's tagged like Meta AI in WhatsApp — anything about cricket in general or about their own
performance specifically.

## 2. Why this pivot

The project started as a coach/squad-analysis tool (retired — see `plan.md` line 1-6, old docs
only recoverable via `git log`). Two ML assets from that era are strong and reusable (a fine-tuned
commentary SLM, a pitch-image classifier); what was missing was a reason for people to keep coming
back. A social layer wrapped around those assets — plus a conversational cricket assistant and a
way to see *your own* numbers — gives the product a consumer hook instead of three disconnected ML
demos.

## 3. What's already built (verified by direct inspection, 2026-11-10)

| Asset | Status | Where |
|---|---|---|
| Fine-tuned commentary SLM (Qwen2.5-1.5B-Instruct + LoRA, merged/GGUF, served as Ollama model `cricket-commentator`) | Trained, deployed locally via Ollama. **Not wired into the web app yet** — `backend/main.py`'s `generate_match` endpoint currently fakes this step with a cleaned echo of the raw input line. | `engines/slm-commentary/finetune_qwen_lora.py` (training script), `engines/slm-commentary/training_run_results.md` (real Kaggle run results), `engines/slm-commentary/inputformat.md` (exact rigid input contract the model needs — see §6.1), `engines/slm-commentary/research.md` (the full "burger" multi-agent architecture this model is one layer of) |
| Burger architecture design (3 LLM/SLM agents + TTS) | Designed, documented, **not implemented end-to-end** — only the "Centre Patty" (the SLM) is actually trained | `engines/slm-commentary/research.md` |
| Pitch detector + classifier (YOLOv8-nano gate + MobileNetV3 classifier) | **Wired end-to-end**, live in the app today | `engines/pitch-classification/pitch_detector.py`, `engines/pitch-classification/pitch_model.py`, weights in `datas/pitch-classification-dataset/weights/`, backend route `backend/main.py::pitch_analysis` (`POST /api/pitch-analysis`), frontend `frontend/src/prometheus/PitchAnalysis.jsx` + `frontend/src/workspace/PitchReport.jsx` |
| Firebase auth (Google/email sign-in) | Working | `frontend/src/firebase.js`, `frontend/src/login/` |
| FastAPI backend | Exists — match setup, rule-based ball resolution (strike rotation, over-based bowler rotation, next-batsman-on-wicket — real cricket logic, not ML), scorecard aggregation (batting/bowling cards, economy, strike rate), all keyed by Firebase UID | `backend/main.py`, schema in `backend/schema.sql` (`matches`, `match_players`, `match_balls`) |
| 2D lineup/ground visual | Built — static oval image with 11 fixed coin positions per side, no drag/3D | `frontend/src/match/MatchPlayers.jsx` (`PITCH_POSITIONS` array), `frontend/src/assets/ground.png`, `frontend/src/assets/bench.png` |
| Social feed UI shell | Built — Twitter/X-style feed layout, seeded/mock posts, no backend persistence yet | `frontend/src/workspace/SocialFeed.jsx`, `frontend/src/workspace/socialFeed.css` |
| Match setup wizard | Built — team names, 11-a-side roster entry with roles + photos, raw commentary paste box | `frontend/src/setup/MatchSetupWizard.jsx` |
| Match viewing pages (scorecard / commentary / players tabs) | Built, consuming the real backend endpoints below | `frontend/src/match/MatchLayout.jsx`, `MatchScorecard.jsx`, `MatchCommentary.jsx`, `MatchPlayers.jsx` |
| Reference datasets | Collected, not yet wired into any live pipeline | `datas/agents-dataset/IPL.csv` (raw ball-by-ball), `datas/player-reference-dataset/` (player/team stat CSVs — batting/bowling/partnership/FOW cards, `t20i_*` and `smat_*` archives), `datas/commentary-dataset/` (cleaned commentary training data + build notes) |
| Live backend routes today | `GET /health`, `POST /api/matches/{uid}`, `GET /api/matches/{uid}/{match_id}`, `POST /api/matches/{uid}/{match_id}/generate`, `GET /api/matches/{uid}/{match_id}/scorecard`, `GET /api/matches/{uid}/{match_id}/commentary`, `POST /api/pitch-analysis` | `backend/main.py` |

**Not yet started, anywhere in the codebase:** RAG/Cohere integration, any 3D rendering, Firestore
communities/chat/invites, the `@Prometheus` mention handler, and the personalized-performance
pipeline. (`grep` for `cohere`, `rag`, `three.js`/`r3f` across the repo returns nothing besides a
lockfile hit and unrelated doc text.)

## 4. Product pillars (v1 scope)

1. **Social community layer** — invite-based groups, group chat, a main feed.
2. **Commentary & Scorecard Generator** — paste ball-by-ball text, get a real scorecard +
   SLM-generated commentary (the burger architecture), shareable to the feed.
3. **Pitch Classifier** — upload a pitch photo, get a CNN-based read on how it'll play. (Done;
   just needs to be pulled out of the match-setup flow into its own route per `plan.md` §Page 2.)
4. **3D Ground Viewer** *(new in this PRD)* — view a match's two XIs as positioned 3D figures on
   a ground model instead of the current flat 2D coin layout.
5. **Prometheus — the RAG assistant** *(new in this PRD)* — tag `@Prometheus` anywhere (feed post,
   comment, community chat) and get an answer grounded in cricket data, via a retrieval-augmented
   pipeline currently backed by Cohere's free-tier API.
6. **Personalized performance pipeline** *(new in this PRD)* — upload your own match scorecards /
   ball-by-ball data; ask Prometheus questions about your own or your team's performance, answered
   from *your* uploaded data specifically, not the general cricket corpus.

## 5. User stories

- As a user, I can generate an invite link for a friend's Gmail address; once they sign in with
  that Google account, they're added to my community.
- As a community member, I can chat in real time with other members.
- As any user, I can paste ball-by-ball text for a match and get a scorecard + AI commentary back,
  and share it as a post.
- As any user, I can upload a pitch photo and get a classification of how it'll play.
- As any user, I can open a match and see both XIs as 3D figures positioned on a ground, instead
  of a flat image.
- As any user, I can tag `@Prometheus` in a feed post or chat message and ask a general cricket
  question ("who has the most IPL centuries at Chepauk?") and get a grounded answer in-thread.
- As a user who has uploaded my own scorecards, I can tag `@Prometheus` and ask "how did I perform
  against pace bowling this season?" and get an answer scoped to *my* uploaded data.

## 6. Technical architecture

### 6.1 Commentary & Scorecard Generator — the Burger Architecture

Already fully designed in `engines/slm-commentary/research.md`; restated here because it's the
backbone of pillar 2 and the model pillar 6 reuses for narrative generation.

```
Raw ball-by-ball match data
        |
        v
AGENT 1 — Top Bun (existing general LLM)
  Match Understanding Agent: reads full ball-by-ball input, extracts
  key events/wickets/partnerships/momentum shifts
        |
        v
Structured Match Event Ledger (JSON)
        |
        v
AGENT 2 — Centre Patty (our fine-tuned SLM, Qwen2.5-1.5B + LoRA)
  Cricket Storytelling Agent: turns structured events into commentary
  — ALREADY TRAINED, served locally via Ollama as `cricket-commentator`
        |
        v
Generated commentary + original match evidence
        |
        v
AGENT 3 — Bottom Bun (LLM + Python)
  Fact Verification Agent: checks runs/wickets/overs/names against the
  original data, corrects fabrications, independent of Agent 1's output
        |
        v
Factually verified commentary
        |
        v
(Stretch) TTS layer — Piper/Coqui — narrated audio
```

**Critical constraint** (from `engines/slm-commentary/inputformat.md`): the SLM was fine-tuned on
one exact, rigid sentence template —
`batting team is {X} bowling team is {Y} total runs on delivery is {N} bowler name is {A}
batsman name is {B} dismissal is {True/False} dismissal type is {D}` — repeated identically across
every training row. It cannot take free text. The missing link today is the free-text →
structured-ball parser that turns a pasted human commentary line into that exact template per
ball; `backend/main.py`'s current `_resolve_ball`/`_generate_balls` regex logic already resolves
runs/wickets/dismissal-type from raw text for the *scorecard*, so it's the natural place to also
emit the SLM's template string per ball once the real Ollama call replaces today's placeholder
echo. Ollama needs an always-on host reachable from the backend in production (it's local-only
today) — a small VPS/Fly.io/Render box, not serverless.

### 6.2 Pitch Classifier

No new work needed technically. YOLOv8-nano (`pitch_detector.py`) gates on "is this actually a
pitch photo," MobileNetV3 (`pitch_model.py`) classifies it. Only remaining work is moving the
frontend entry point so upload has no prerequisite setup step (`plan.md` §Page 2).

### 6.3 3D Ground Viewer (new)

**Goal:** replace the static 2D oval (`MatchPlayers.jsx`'s `PITCH_POSITIONS` coin layout) with an
actual 3D scene for viewing a match's two XIs on a ground.

- **Stack:** `three.js` via `@react-three-fiber` + `@react-three/drei` (React-idiomatic, fits the
  existing Vite/React frontend without a separate rendering runtime).
- **Scene content, v1 (static formation, not animated replay):** a ground mesh (oval field +
  pitch strip texture, can reuse the existing `ground.png` art as a texture or replace with a flat
  procedural green plane), 11+11 simple player markers (low-poly capsule/billboard figures are
  enough for v1 — no need for rigged humanoid models), positioned using fielding-position logic
  derived from `role` (Batsman/Bowler/Wicketkeeper/All-Rounder) the same way `PITCH_POSITIONS`
  does today, just projected into 3D (x, z ground-plane coordinates + a fixed y). Orbit controls
  (`OrbitControls` from drei) let the user rotate/zoom around the ground.
- **Data needed:** none beyond what already exists — team/player/role data already comes back
  from `GET /api/matches/{uid}/{match_id}` (`team1_players`/`team2_players`). The 3D viewer is a
  frontend-only change; no backend/schema change required for v1.
- **Stretch (post-v1):** animate fielder/batter positions ball-by-ball using `match_balls` data
  (who's on strike, basic field placement per delivery) for a lightweight "replay" feel. This is
  explicitly out of scope for v1 — ball-by-ball fielding position isn't captured anywhere in the
  current schema or dataset, and would need new data modeling.
- **Where it lives:** new component under `frontend/src/match/`, e.g. `MatchGround3D.jsx`,
  swapped in as (or alongside, behind a toggle) the current `MatchPlayers.jsx` tab.

### 6.4 Prometheus — the RAG Assistant (new)

Prometheus is scoped as **a RAG API, nothing more** at this stage — not a general chat agent, not
the commentary SLM. It answers cricket questions grounded in retrieved data, currently generating
with **Cohere's free-tier API**.

**Pipeline:**

```
@Prometheus mention (feed post / comment / community chat)
        |
        v
Trigger: Firestore onCreate Cloud Function (fires identically regardless
of collection — main feed or community chat, same function)
        |
        v
Context assembly: pull the surrounding thread/post text + mention query
        |
        v
Retrieval: embed the query (Cohere embed endpoint), similarity search
against a vector index built from the cricket knowledge corpus
        |
        v
Generation: Cohere generate/chat endpoint, grounded with the retrieved
passages as context, cricket-assistant system prompt
        |
        v
Reply written back into the same thread/chat, authored by a
"Prometheus" bot account — identical rendering path for feed and chat
```

**Corpus for the general-knowledge RAG index** (all already sitting in `datas/`, none indexed
yet): `datas/agents-dataset/IPL.csv` (ball-by-ball), `datas/player-reference-dataset/` (player and
team stat CSVs: batting/bowling/partnership/fall-of-wicket cards, `t20i_*` and `smat_*` archives,
`teams.md`), `datas/agents-dataset/chepauk-pitch-reports-legacy/` (pitch report text), plus every
match generated inside the app itself (scorecards + commentary become retrievable knowledge over
time, not just a one-off output).

**Why Cohere specifically (today):** free-tier API, has both embedding and generation endpoints
needed for a RAG loop without paying for a vector DB-hosted embedding model separately. This is
explicitly a swappable choice — the retrieval layer (whatever vector store is chosen — start with
something embeddable/cheap like a local FAISS index or a free-tier hosted vector DB, not a new
infra commitment) is provider-agnostic; only the embed/generate calls are Cohere-specific, isolated
behind one small client module so the model/provider can change later without touching retrieval
logic or the Cloud Function trigger.

**Where it should live:** a new module, likely `backend/prometheus_rag.py` or a standalone
`engines/prometheus-rag/` (mirroring the `engines/` pattern used for the other two ML assets) —
decide based on whether it's called from the Python FastAPI backend or directly from a Firebase
Cloud Function (Node/Python). Given the rest of pillar 1 is Firebase-native (§6.6), the mention
handler likely lives as a Firebase Cloud Function that calls out to a small FastAPI endpoint
(`backend/main.py`, e.g. `POST /api/prometheus/ask`) so all Cohere/retrieval code stays in Python
next to the rest of the ML code, rather than duplicated in a Node Cloud Function.

### 6.5 Personalized Performance Pipeline (new)

**Goal:** let a user upload their own match scorecards / ball-by-ball data, then ask Prometheus
questions about their own or their team's performance — answered from *that user's* data, not the
general corpus.

This is **the same Prometheus RAG engine as §6.4, with a scoped retrieval index**, not a separate
model or pipeline:

```
User uploads a scorecard / ball-by-ball CSV (own matches, outside the
in-app generator — e.g. their local league's data)
        |
        v
Parse + normalize into the same shape as match_balls/scorecard
(reuse backend/main.py's existing _build_scorecard aggregation logic —
it's already generic over any (team1_players, team2_players, balls) input)
        |
        v
Store per-user, tagged with firebase_uid (and team, if the user
tags which team is "theirs")
        |
        v
Index: embed per-user aggregates (batting/bowling cards, per-match
summaries) into the SAME vector index as §6.4, but with a uid/team
metadata filter
        |
        v
@Prometheus query from that user -> retrieval step filters to that
uid's (+ their team's) vectors only, before falling back to general
corpus if the question isn't personal ("who am I" vs "who holds the
world record for...")
        |
        v
Generation: same Cohere call path as §6.4
```

**Router logic needed:** a lightweight intent check (keyword/pronoun heuristic first — "my",
"I", "our team" — escalate to a cheap classification call only if ambiguous) to decide whether a
mention should retrieve from the personal-data partition, the general corpus, or both. This is new
logic, not present anywhere today.

**Data model:** extends `backend/schema.sql`. The existing `matches`/`match_players`/`match_balls`
tables (already keyed by `firebase_uid`) are *almost* the right shape for uploaded data too — the
gap is that today a match is created only via the in-app setup wizard + raw-commentary paste
(`POST /api/matches/{uid}`). A new ingestion path (`POST /api/matches/{uid}/upload`, accepting a
CSV/structured file matching `datas/player-reference-dataset/`'s card formats) is needed so
external scorecards land in the same tables and the same `_build_scorecard` aggregation and the
same RAG index can serve them.

### 6.6 Social Community Layer

Per `plan.md` §Page 3 (unchanged by this PRD, restated for completeness): **Firebase (Firestore +
Storage)**, since auth is already Firebase — avoids a second backend for chat/feed/images. Python
backend stays scoped to ML/RAG endpoints only.

- **Invites:** store a pending-invite doc keyed by invitee email + community id. Since the
  invite is inherently Gmail-identity-based (the user's own framing — "send a link using Gmail as
  an invite"), the accept flow is: invitee opens the link → signs in with Google → on sign-in,
  check for pending invites matching the logged-in account's email → accept/decline prompt → add
  to community membership list.
- **Chat:** one Firestore collection per community, `onSnapshot` real-time listeners — no custom
  WebSocket server needed.
- **Feed:** global posts + each community's own scoped feed; a post can be plain text/image or a
  shared scorecard+commentary snapshot from pillar 2.
- **`@Prometheus` tagging:** see §6.4 — same Cloud Function regardless of whether the mention is
  in the main feed or inside a community.
- Firestore security rules need real design work: community membership gates chat/post visibility
  (not done anywhere yet).

## 7. Non-goals for v1

- Animated ball-by-ball 3D replay (stretch, §6.3).
- A second innings / full-match simulation beyond single-innings (noted as future work directly in
  `backend/main.py`'s comments already).
- Voice/TTS narration layer (bottom of the burger stack's "final layer" — designed, not built).
- General-purpose (non-cricket) chat from Prometheus — it is a cricket RAG API only, by explicit
  product decision.
- Moderation beyond basic report/block (flagged as needed in `plan.md` item 12, still true).

## 8. Open questions / risks

- **Ollama hosting in production** — needs an always-on box; not resolved yet (§6.1).
- **Vector store choice for RAG** — not yet decided; needs to support per-user metadata filtering
  for §6.5 to work (plain cosine search over a flat index isn't enough once personalization needs
  partitioning).
- **Cohere free-tier limits** — rate limits/quota need checking against expected `@Prometheus`
  mention volume once the social layer has real traffic; the provider-agnostic isolation in §6.4
  is specifically so this can be swapped without a redesign.
- **Scope risk, inherited from `plan.md`:** the social/community layer plus now two new pieces
  (3D viewer, RAG + personalization) make the unbuilt surface larger than either original ML asset.
  Treat each of pillars 4, 5, 6 as its own build phase with its own timeline.

## 9. Suggested build order

Builds on `plan.md`'s existing 13-item checklist (items 1–13 unchanged — decommission old
squad workspace, extract pitch classifier, build the SLM parser/scorecard pipeline, stand up
Ollama, build the Firebase social layer). New items from this PRD, additive:

14. Stand up the RAG retrieval index (embed the existing `datas/` corpus via Cohere) and a single
    `POST /api/prometheus/ask` endpoint — general-knowledge only, no personalization yet.
15. Wire the `@Prometheus` Cloud Function (item 11 in `plan.md`) to call item 14's endpoint instead
    of a bare LLM call.
16. Build the uploaded-scorecard ingestion path (`POST /api/matches/{uid}/upload`) reusing
    `_build_scorecard`.
17. Add the personal-data index partition + router logic (§6.5) on top of item 14's index.
18. Build the 3D ground viewer component (§6.3) — independent of 14–17, can be built in parallel.

## 10. Success metrics (directional, not committed)

- A community can be created, invited into via Gmail link, and chatted in, end to end.
- A pasted match produces a real (non-placeholder) SLM-generated commentary feed.
- `@Prometheus`, tagged in a feed post, returns a factually grounded answer citing retrieved data.
- `@Prometheus`, tagged by a user who has uploaded their own scorecards, correctly answers a
  question about that specific user's own numbers and does not leak another user's data.
- A match's lineup renders as a navigable 3D scene instead of the flat 2D image.
