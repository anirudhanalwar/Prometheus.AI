# Prometheus.AI — Product Pivot: Cricket Social App (2026-11-09)

Supersedes the earlier squad-management/coach-analysis-report plans (dropped entirely; their
docs were removed from the working tree during the 2026-11-09 repo restructure, still readable
via `git log`). New direction: a cricket app for viewers and local-league players, built around
the ML assets already trained in this repo, with a social layer wrapped around them.

**Repo layout** (as of the 2026-11-09 restructure, 4 top-level folders only): `frontend/`
(React+Vite+Firebase), `backend/` (FastAPI wiring + agents code), `engines/` (the ML code
itself — `pitch-classification/`, `slm-commentary/`), `datas/` (every dataset, split by what
it feeds). Every doc lives inside whichever of the 4 folders it's actually about; this file
and `README.md` are the only two loose files at the top level. See root `README.md` for the
full layout description.

## The three pages

1. **Commentary & Scorecard Generator** — paste/type human-written ball-by-ball text for a
   match; get back a full scorecard plus AI-generated ball-by-ball commentary in the trained
   voice. Shareable/postable into the social feed.
2. **Pitch Classifier** — upload a pitch photo, get CNN-based insights on pitch behavior.
   Already built end-to-end; needs to move out from behind the old squad-picker flow.
3. **Community & Social Feed** — a social-media surface for cricket: profile photos, a main
   feed of posts, the ability to form a community by inviting others via email, join/chat inside
   that community once accepted. "Prometheus" (the AI) responds when tagged, in both the main
   feed and inside communities.

## What's already built (verified by direct inspection, 2026-11-09)

| Asset | Status | Where |
|---|---|---|
| Fine-tuned commentary SLM (Qwen2.5-1.5B-Instruct + LoRA, merged/GGUF, served as Ollama model `cricket-commentator`) | Trained, deployed locally via Ollama. **Not wired into the web app yet.** | code: `engines/slm-commentary/finetune_qwen_lora.py`, results: `engines/slm-commentary/training_run_results.md`, contract: `engines/slm-commentary/inputformat.md`, architecture: `engines/slm-commentary/research.md`; dataset build docs: `datas/commentary-dataset/refined-architecture-for-cleanup.md`, `datas/commentary-dataset/commentary-storyteller-notes.md` |
| Pitch CNN / YOLOv8 pitch detector | Wired end-to-end already | `engines/pitch-classification/pitch_detector.py`, `engines/pitch-classification/pitch_model.py` (weights in `datas/pitch-classification-dataset/weights/`), `backend/main.py` `/api/pitch-analysis`, `frontend/src/prometheus/PitchAnalysis.jsx`, `frontend/src/workspace/PitchReport.jsx` |
| Firebase auth (Google/email sign-in) | Working | `frontend/src/firebase.js`, `frontend/src/login/` |
| FastAPI backend | Exists, but currently 100% squad/opposition-team CRUD for the retired coach workflow | `backend/main.py` (all routes except `/api/pitch-analysis` are being removed) |

**Critical constraint on the commentary model** (see `engines/slm-commentary/inputformat.md`): it was fine-tuned on one
exact, rigid input sentence shape, repeated identically across every training row —
`batting team is {X} bowling team is {Y} total runs on delivery is {N} bowler name is {A}
batsman name is {B} dismissal is {True/False} dismissal type is {D}`. It cannot take free text
directly. Free-form human-written commentary must be converted into that exact structured shape,
per ball, before every call to the model. This conversion step does not exist yet and is the
single most important missing piece for Page 1.

## What's being retired

Squad/opposition-team management, lineup builder, the "slide to start analysis" flow, and the
coach-style `ReportPage`/`AgentPanel`/`SquadBoard` workspace. These were built for the old
Chepauk Coach Agent product direction and don't serve the new product. Decommission the squad
CRUD routes in `backend/main.py` and the corresponding components/routes in
`frontend/src/workspace/` once Page 1/2/3 replace them.

## Architecture per page

### Page 1 — Commentary & Scorecard Generator

```
Human-written ball-by-ball text (textarea or paste)
        |
        v
Parser/extraction step (NEW, not built)
  turns each ball's free text into the model's rigid template fields:
  batting_team, bowling_team, runs, bowler, batsman, dismissal, dismissal_type
  (start rule-based/regex for common phrasings — "X to Y, FOUR" etc. —
   fall back to a cheap general LLM call for ambiguous lines; do not
   invent fields that aren't recoverable from the input)
        |
        v
Scorecard engine (NEW, deterministic, no ML)
  accumulates structured balls into: total runs/wickets/overs, batting
  card (runs/balls/4s/6s/SR per batter), bowling card (overs/runs/
  wickets/economy per bowler), partnerships, fall of wickets
        |
        v
Commentary generation (BUILT — Ollama `cricket-commentator`)
  one call per ball using the exact template + system prompt from
  `engines/slm-commentary/inputformat.md`
        |
        v
Output: scorecard + ball-by-ball commentary feed, rendered together,
with a "Share to feed" action that posts a snapshot into Page 3
```

Needs a real deployment target for Ollama in production — it's local-only today, and Ollama
isn't a good fit for serverless hosting, so this needs a small always-on box (cheap VPS /
Fly.io / Render) the FastAPI backend can call over HTTP.

### Page 2 — Pitch Classifier

Mostly done. Remaining work is extraction, not new ML:
- Pull `PitchAnalysis.jsx`/`PitchReport.jsx` out of the old squad-selection flow in
  `frontend/src/prometheus/Prometheus.jsx` into their own standalone top-level route — upload
  should have no prerequisite step.
- Keep `/api/pitch-analysis` as-is in the backend; it doesn't depend on any of the squad routes
  being removed.

### Page 3 — Community & Social Feed

Recommended stack: **Firebase (Firestore + Storage)** for everything in this page, since auth is
already on Firebase — this avoids standing up a second backend just for chat/feed/images. Keep
the Python/FastAPI backend scoped to the two ML endpoints only (commentary generation, pitch
analysis). All of the below is new, nothing exists yet:

- **Profiles** — display name, profile photo (Firebase Storage), bio. Keyed on the existing
  Firebase `uid`.
- **Communities** — create a community; invite others by email (store a pending-invite doc
  keyed by invitee email + community id; on sign-in, check for pending invites matching the
  logged-in user's email and surface an accept/decline prompt). Membership list per community.
- **Community chat** — one Firestore collection per community, real-time `onSnapshot` listeners
  for live updates. No need for a custom WebSocket server.
- **Main feed** — global posts (text/image) plus each community's own scoped feed. A post can be
  a plain text/image post, or a shared scorecard+commentary snapshot from Page 1.
- **"@Prometheus" tagging** — when a post, comment, or chat message contains an `@Prometheus`
  mention, a Firestore `onCreate` Cloud Function fires, assembles the surrounding thread/post as
  context, calls a general-purpose LLM (Gemini or Cohere were the two evaluated earlier; the
  local fine-tuned SLM is commentary-voice-only and not the right model for open-ended replies),
  and writes the reply back into the same thread as a message/comment
  authored by a "Prometheus" bot account. Must work identically in community chat and in the
  main feed — same Cloud Function, dispatched on mention regardless of collection.

## Engineering checklist (what's left, roughly in build order)

1. Decommission the old squad/coach workspace (frontend routes + backend CRUD routes) or
   explicitly fence it off if any of it is wanted later as a separate feature — confirm before
   deleting, since lineup/team code is nontrivial and already working.
2. Pull Page 2 (pitch classifier) out into its own standalone route.
3. Build the free-text → structured-ball parser for Page 1 (the real missing link; biggest
   unbuilt piece on the ML side).
4. Build the deterministic scorecard aggregation engine.
5. Wire Page 1's UI: input → scorecard + commentary feed → share-to-feed action.
6. Stand up Ollama somewhere the backend can reach in production.
7. Build Firebase data model for profiles/communities/invites/chat/feed (Firestore rules need
   real thought here — community membership gates chat/post visibility).
8. Build the invite flow (email-based) and accept/decline UX.
9. Build the main feed UI + community feed UI + post composer (including "share scorecard" post
   type from Page 1).
10. Build the chat UI inside a community.
11. Build the `@Prometheus` Cloud Function + bot-authored reply rendering.
12. Minimal moderation (report/block) — a public social feed will get tested adversarially by
    anyone who sees it, including recruiters.
13. Mobile-responsive pass — this product will mostly be opened on a phone.

## Resume framing

This is a stronger resume project than the old coach-analysis direction: it ships three
genuinely different skills (LLM fine-tuning + deployment, a CV model in production, a full-stack
real-time social app with a conversational-AI feature) under one coherent consumer product
story instead of three disconnected demos. The main execution risk is scope, not idea quality —
the social/community layer (items 7–13 above) is now the single largest unbuilt surface in the
project, bigger than either ML piece. Treat it as its own build phase with its own timeline
rather than "frontend work to wrap around the ML we already have."
