# Prometheus.AI — Full Context (as of 2026-11-12)

This file exists as a single reference point: what's actually built in this repo right now
(verified by direct inspection, not just docs), and the new product direction decided on
2026-11-12 (the two-site split + avatar builder). `plan.md` is the prior planning doc (dated
2026-11-09) — parts of it are now out of date; this file supersedes it where they conflict,
and says so explicitly below.

---

## 1. What this repo is today

**Prometheus.AI** — a cricket app built around two trained ML assets, currently a single
full-stack app (not yet split in two). Repo layout: `frontend/` (React 19 + Vite + Firebase
auth), `backend/` (FastAPI), `engines/` (the ML code, standalone), `datas/` (datasets).

### Local dev

- Backend: `cd backend && source venv/bin/activate && uvicorn main:app --reload --port 8000`
- Frontend: `cd frontend && npm run dev` → `http://localhost:5173`
- DB: local MySQL (`prometheus_ai` DB, schema in `backend/schema.sql`), credentials in
  `backend/.env`.
- Commentary SLM requires Ollama running locally and serving the `cricket-commentator` model.

### Pages / routes (`frontend/src/App.jsx`)

| Route | Component | Status |
|---|---|---|
| `/matches` | `pages/Matches.jsx` | Built — match list |
| `/matches/new` | `gentheus/GentheusWizard.jsx` (660 lines) | Built — the real generation wizard |
| `/matches/:id` | `pages/MatchDetail.jsx` | Built (thin, 44 lines) |
| `/pitch-lab` | `pages/PitchLab.jsx` | Built (184 lines) — pitch photo upload + CNN result |
| `/communities` | `pages/Communities.jsx` | **Stub only** (7 lines) |
| `/you` | `pages/You.jsx` | **Stub only** (7 lines) |

Nav shell: `frontend/src/shell/AppShell.jsx` — top bar with Communities / Matches / Pitch Lab
(center) and You (right). Auth gate is Firebase (`frontend/src/firebase.js`,
`frontend/src/login/`) — working.

### Backend (`backend/main.py`) — two live ML-backed systems

**1. Commentary generation — "Gentheus" pipeline (real, SLM-backed, already wired in).**

This is the key correction to `plan.md`, which still says the fine-tuned SLM is "not wired into
the web app yet" — that's now false. `POST /api/gentheus/stream` (SSE) drives
`engines/commentary-engine/pipeline.py`'s real per-ball pipeline:

```
Agent 1 (regex-first, Cohere fallback) -> resolves ball outcome (runs/wicket/dismissal)
Agent 2 (Ollama SLM, cricket-commentator)  -> drafts commentary in the fine-tuned voice
sanitize (zero-cost, every ball)
non-LLM fabrication filter (zero-cost, every ball)
Agent 3 (Cohere, wicket balls + flagged balls only) -> fact-only correction pass, never style
```

Falls back to a templated line if Ollama is unreachable (`SlmUnavailableError`). Frontend:
`frontend/src/gentheus/GentheusWizard.jsx` drives this via SSE, with `matchStore.js` doing
localStorage persistence client-side. This is the actual product-critical path — the fine-tuned
Qwen2.5-1.5B-Instruct + LoRA model doing real work, not a demo stub.

There is also an **older, simulated** match flow (`POST /api/matches/{uid}/{id}/generate`,
`_generate_balls` in `main.py`) that fakes commentary as a cleaned echo of the input line —
this predates Gentheus and is legacy; real cricket-rule resolution (strike rotation, bowler
rotation) but fake AI text. Worth deciding whether to delete it now that Gentheus replaces it.

**2. Pitch Classifier — fully built, three-stage, all own-trained models, no LLM.**
`POST /api/pitch-analysis`:
1. `pitch_detector` (YOLOv8-nano) — gates "is a pitch present at all"
2. `framing_gate` (YOLOv8n-cls) — gates "is this framed like training data" (tight pitch-strip
   shot vs wide broadcast shot), so the classifier isn't run out-of-distribution
3. `pitch_model` (MobileNetV3) — the actual 4-class pitch-behavior classifier

Weights in `datas/pitch-classification-dataset/weights/`. This is the more "finished" ML
feature of the two.

### Database (`backend/schema.sql`)

`matches` (one-off, lineups entered fresh per match, not a persistent squad library) →
`match_players` (XI per side, role, optional photo as base64 data URL) → `match_balls` (one row
per delivery: batsman/bowler by slot_number — not name, since two players can share a first
name — runs, wicket, dismissal type, raw text, commentary text).

### Not yet built (per `plan.md`, still accurate)

- Community & social feed (Communities page is a stub) — profiles, invite-by-email, real-time
  chat, main feed, `@Prometheus` tagging via Cloud Function. This was planned as Firebase
  (Firestore/Storage)-only, keeping FastAPI scoped to the two ML endpoints.
- "You" page (stats/profile) is a stub.
- Production deployment target for Ollama (local-only today; not serverless-friendly).

---

## 2. New direction, decided 2026-11-12: split into two websites

**Why:** this repo's core value (fine-tuned SLM + CV pipeline) requires local inference
(Ollama) and can't be hosted free. Rather than compromise a single deployment, split into two
separately-deployed products with two separate codebases (new repo for #2 — decided below).

### Site A — "Generator" (this repo, stays local/demo-only)

Unchanged from what's built today: pick XI, paste commentary, generate via the Gentheus
pipeline (fine-tuned SLM + Cohere agents), pitch classifier. Never gets hosted — demoed locally
or via recording, since it needs Ollama.

New requirement: when tagging a player into an XI, the player should be tagged by **username**
against Site B's registered users (not a free-text name as today) — needs a lookup API against
Site B. On "Publish," the generated match (scorecard + ball-by-ball commentary + tagged player
usernames) gets pushed to Site B so it shows up in Site B's Matches tab.

### Site B — "Viewer" (new repo, free-hosted)

A lightweight product: user registration, a Snapchat-Bitmoji-style avatar per user, and two
tabs — **stats/profile** (top right) and **Matches** (browse all published/random matches,
filter by match UID or team-vs-team). Deliberately **no pitch detector** and no local-model
dependency on this side — that's what makes it free-hostable. When a tagged player (by
username) appears in a published match from Site A, their avatar auto-shows as their profile
photo in that match's display.

**Integration surface between the two sites** (the only new engineering beyond each site's own
features):
1. Player/username lookup API — Site A queries Site B when tagging the XI.
2. Secured "publish" endpoint on Site B — accepts the match + commentary + tagged-usernames
   payload from Site A.
3. Shared contract for that payload's shape — not a shared package (separate repos), just a
   schema both sides agree on and keep in sync by hand.

### Avatar builder (Site B), decided approach: build our own, simple, layered

Not using a hosted/SaaS avatar platform (Ready Player Me — shut down Jan 31 2026; Avaturn/
MetaPerson — paid, photo-to-3D-realistic, wrong style and overkill) and not pulling in a
pre-built *library* either (react-nice-avatar / DiceBear were considered and are viable
fallbacks, but the decision was to build it ourselves for full ownership). The shutdown of
Ready Player Me was itself the cautionary example for not depending on a third-party avatar
service here.

Planned approach:
- A React component that stacks a handful of absolutely-positioned SVG/PNG layers — base body,
  hairstyle, shirt, pants, shoes — with per-layer recoloring via SVG `fill`.
- Config stored as one JSON blob per user, e.g.
  `{ hairStyle: 2, hairColor: "#...", shirtColor: "#...", pantsStyle: 1 }`.
- Art source: don't hand-draw from scratch — start from CC0 modular pieces (e.g. Open Peeps) as
  a base layer set, restyle/trim to a consistent flat look. The real cost here is art assets,
  not code — the rendering/layering/recoloring logic is straightforward and fully owned.
- This is the profile photo shown wherever that username is tagged, including inside matches
  published from Site A.

### Decided: separate codebase/repo for Site B

Confirmed 2026-11-12. Reasoning: the two sites have different deployment targets (Site A never
hosted, needs local Ollama/GPU; Site B must deploy free to something like Vercel/Render),
different and much lighter dependency footprints for Site B (no torch/ultralytics/cohere), and
read better as two distinct, independently-explainable portfolio projects rather than one
monorepo. Trade-off accepted: the publish-payload contract between them has to be kept in sync
by hand (no shared package across repos) — to be written down as a small schema doc once Site B
exists.

### Resume framing (carried over from `plan.md`, still the core pitch)

The fine-tuned SLM + the CV pitch pipeline are the centerpiece and already real engineering
work (model training, a 3-agent correction pipeline with real production reasoning, a
from-scratch CV gating system). The two-site split doesn't dilute that story — it demonstrates
it cleanly as "the AI product" while Site B is "the consumer app the AI product feeds into," a
believable, coherent two-project narrative instead of one overloaded demo.

---

## 3. Open questions / not yet decided

- Exact shape of the publish payload contract (Site A → Site B).
- Auth model for Site B (its own, presumably — Site A already uses Firebase auth; unclear if
  Site B reuses Firebase or is independent).
- Whether the legacy simulated match-generation path in `main.py` (`_generate_balls` /
  `/api/matches/{uid}/{id}/generate`) gets deleted now that Gentheus is the real path.
- Site B hosting target (Vercel/Render/etc. — not chosen yet).
- Whether Communities/You pages (Site A, currently stubs) still belong on Site A at all given
  the new split, or whether that social-layer plan from `plan.md` effectively moves to Site B.
