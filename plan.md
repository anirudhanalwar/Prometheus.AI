# Chepauk Coach Agent — Full System Architecture Plan

## Context

The user wants to build a cricket-analysis product on top of the existing Prometheus.AI frontend (React/Vite, Firebase auth, login page already built). The vision: a "Chepauk agent" dedicated to the MA Chidambaram Stadium (Chennai) that, given an upcoming match, pulls together pitch/weather/historical/player-form data through MCP-style tools, runs it through an LLM analysis agent, and produces a coach's command center with three surfaces — player-by-player insights, best-XI + bowling plan, and a "what if" match simulator — end to end, the way a coaching staff would prepare for a game.

Right now almost none of the backend exists: the repo has only the React frontend (login done, no routing, no state library, no backend) plus a raw 295k-row IPL ball-by-ball CSV sitting in the static `public/` folder. This document is the full plan: data layer, MCP tools, agent orchestration, frontend, schemas, phases, and every decision made or still open — written so it can be read on its own as the system's architecture reference, not just as a planning transcript.

## Current State (verified by direct inspection)

- `prometheus-ai/` — React 19 + Vite 8 frontend. Plain CSS (no Tailwind/CSS-in-JS), no router, no global state library. Firebase (`firebase/auth`) wired for Google sign-in; email login is a stub with a `// TODO: redirect to dashboard` left in place.
- `prometheus-ai/public/IPL.csv` — 295,733 rows, 63 columns, ball-by-ball IPL T20 data 2008–2026. Venue field has 3 unraveled spellings for Chepauk (`MA Chidambaram Stadium`, `..., Chepauk`, `..., Chepauk, Chennai`) that need normalizing during ingestion. This file is **IPL-only** — no domestic/international data, which is exactly why a separate `player_recent_form` data source (below) is needed for "recent form across any tournament."
- Stray root-level `package.json`/`node_modules` (just `firebase`) outside `prometheus-ai/` — an accidental `npm install` run from the wrong directory. Harmless but not part of the real app; delete during Phase 1 cleanup.
- No backend, no database server, no MCP server, no LLM integration anywhere yet.
- `skills/frontendskills.md` already exists in the repo — generic (not project-specific) visual-design guidance to follow when building the 3 new pages: distinctive, subject-grounded design, not a templated SaaS-dashboard look.

## Decisions already made (verified, not just proposed)

### Recent-form data source: Cricbuzz Cricket API (RapidAPI)

Tested live against the real API, not just researched:

- **Host:** `cricbuzz-cricket.p.rapidapi.com`
- **Flow:** `GET /stats/v1/player/search?plrN={name}` → returns a player ID → `GET /stats/v1/player/{id}` → response includes `recentBatting` and `recentBowling`, each a clean 5-row table: `[score/wickets, opponent, format, date]`, plus a deep link to the scorecard.
- **Verified against two real players:** MS Dhoni (recentBatting showed IPL 2025 matches) and Jasprit Bumrah (recentBowling showed October 2026 T20Is vs Pakistan/Sri Lanka in the Asian Games and a September series vs Afghanistan) — confirming the data is current and spans formats/tournaments, not just IPL.
- **Known constraint:** the subscribed plan caps at **200 requests/month** (confirmed via `x-ratelimit-requests-limit` response header), not per-day. One full match pipeline (search + profile for ~22 players across both squads) costs ~40–44 requests — roughly 4–5 matches/month before the quota runs out, unless mitigated (see fallback chain below).

**Three-tier fallback chain for `player_recent_form`, in order:**

1. **Primary:** Cricbuzz API as above.
2. **Cache:** store each player's looked-up recent-form by player + lookup-date (a JSON blob or a small table in the same DuckDB/SQLite store used for the historical engine) so re-querying the same player within the same week doesn't burn another monthly request. This is what actually stretches the 200/month quota — more than the fallback tier does.
3. **Fallback:** the chosen LLM provider's built-in web-search tool (see "LLM provider" below) kicks in only when Cricbuzz fails or the monthly quota is exhausted. Query pattern: `"<player name> last 5 matches cricket <year>"`, read results directly — no custom scraper or search infrastructure to build or maintain.

A second structured cricket API (CricAPI, SportMonks) stays as a documented fallback option, not a committed build — only worth adding if the web-search fallback proves too inconsistent in practice. Scraping Cricbuzz/ESPNcricinfo pages directly remains the last resort, not the default: both sites restrict automated scraping in their ToS, and it's the most fragile, highest-maintenance option of everything listed here.

### LLM provider: deferred, confirmed NOT Anthropic

The user has a Claude Pro **chat subscription** (₹1999/month) — that's claude.ai / Claude Code usage, and does not include Claude Developer API access, which is separately billed pay-per-token. The user has explicitly ruled out using the Claude API for this project.

- **Candidates considered:** Cohere (user already has a trial key), Google Gemini, OpenAI.
- **Standing recommendation when this gets decided: Google Gemini** — a genuine free tier (not just trial credit, so it survives repeated testing), a built-in Google Search grounding tool (doubles as the `player_recent_form` web-search fallback above, at no extra integration cost), and solid tool-calling + JSON-schema structured-output support for the 3-page output this agent needs to produce.
- **Cohere** (the user's current key) is usable for early experimentation, but RapidAPI-style trial keys are rate-limited and explicitly meant for evaluation, not for running a repeating production pipeline — expect to need a paid key before this runs "for real," same as any other provider.
- **Decision deliberately deferred** — see Sequencing below for why this doesn't block the rest of the build.

## Full System Architecture

```
┌──────────────────────────────┐
│   React frontend (Vite)      │  Pages: Player Insights / Best XI & Bowling / Match Simulator
│   (existing login + new      │  Trigger: "Run analysis for match X"
│    routes via react-router)  │
└───────────────┬───────────────┘
                │ REST (JSON over HTTP)
┌───────────────▼───────────────────────────────────────────┐
│   Backend (Python, FastAPI)                                │
│   - POST /api/analysis/:matchId   → runs full pipeline,    │
│                                       returns 3-page JSON  │
│   - GET  /api/historical/venue/:venueKey                   │
│   - GET  /api/historical/player/:playerId/at/:venueKey     │
│   - GET  /api/historical/matchup?batter=&bowler=            │
└───────┬───────────────────────────────────┬────────────────┘
        │                                   │
┌───────▼─────────────────┐   ┌─────────────▼──────────────────┐
│ Historical engine        │   │ Tool layer (3 tools, MCP-style  │
│ (DuckDB, ingested once   │   │ via LangChain/LangGraph,        │
│ from IPL.csv)            │   │ orchestration framework decided)│
│                           │   │                                  │
│ - venue aggregates        │   │ - weather(location, date)        │
│ - batter-vs-bowler        │   │ - pitch_report(venueKey)         │
│   matchup history         │   │     → reads historical engine    │
│ - phase-wise economy      │   │ - player_recent_form(playerName) │
│ - player-at-venue stats   │   │     → Cricbuzz → cache → web-search│
└───────────────────────────┘   └─────────────┬────────────────────┘
                                               │
                                 ┌─────────────▼─────────────────┐
                                 │  Agent synthesis step          │
                                 │  (mocked until Phase 3;        │
                                 │   real LLM call once provider  │
                                 │   is chosen — structured JSON  │
                                 │   output per the 3 schemas)    │
                                 └─────────────────────────────────┘
```

### 1. Data layer — historical engine

- **Move `IPL.csv` out of `public/`** into a backend-only location (e.g. `backend/data/`). Shipping a 109MB file to every browser load is a correctness bug, not just a size concern — it must never be reachable by the frontend build.
- **Ingest once into DuckDB** (embedded, zero ops — no separate database server to run or manage, and built for exactly this kind of analytical aggregation over a few hundred thousand rows).
- **Venue normalization during ingestion:** collapse the 3 Chepauk spellings (`MA Chidambaram Stadium`, `..., Chepauk`, `..., Chepauk, Chennai`) into one canonical `venue_key` (e.g. `chepauk`).
- **Representative queries this engine needs to support** (used by both the backend's `/api/historical/*` routes and the `pitch_report` tool):
  - Venue aggregate: average 1st-innings score at Chepauk, pace-vs-spin economy split, toss-decision win/loss trends, chase-vs-defend success rate.
  - Player-at-venue: a given player's career batting/bowling stats specifically at Chepauk (strike rate, average, dismissal patterns).
  - Batter-vs-bowler matchup: head-to-head ball-by-ball outcomes between two named players across the dataset.
  - Phase-wise economy: bowler economy rate broken down by powerplay / middle / death overs at this venue.
- This is the "ground truth" layer — every other piece of the system (pitch_report tool, best-XI reasoning, simulation) grounds its claims in queries against this engine rather than LLM-invented numbers.

### 2. Backend

- **Python, FastAPI** — decided. The agent orchestration layer uses LangChain/LangGraph for the MCP-style tool layer and RAG, both Python-native; FastAPI keeps the whole backend in one language instead of bridging that tooling into Node. DuckDB's Python client is also the more natural fit for the historical engine under this choice.
- **Databases — decided:**
  - **DuckDB** — the historical engine (bulk analytical queries over IPL/SMAT/T20I CSVs). Embedded, zero-ops, free.
  - **Supabase (Postgres + `pgvector`)** — everything else: app-level data (squad lists, cached `player_recent_form` blobs, saved analysis-report JSON via `JSONB` columns) *and* the RAG vector store, in one free service. Chosen over Pinecone/MongoDB deliberately — at this project's scale (a solo coach-dashboard RAG corpus, not tens of thousands of documents), consolidating into one SQL-consistent service (matching DuckDB) beats running three separate free services with three dashboards/SDKs. Note: Supabase free projects auto-pause after 7 days of inactivity — needs a manual resume if the project goes quiet for a stretch. Revisit Pinecone/MongoDB only if Supabase's 500MB free tier or `pgvector` performance actually becomes a bottleneck.
- Thin REST surface:
  - `POST /api/analysis/:matchId` — triggers the full pipeline (gather context → query historical engine → synthesis) and returns the combined 3-page JSON.
  - `GET /api/historical/*` — read endpoints the frontend can hit directly for supplementary views (e.g. a "Chepauk at a glance" stat strip) without running the full agent pipeline.
- **Secrets handling:** RapidAPI key (Cricbuzz), weather API key, and whichever LLM provider's key, all live in a `.env` file (gitignored, matching the existing `prometheus-ai/.env` pattern used for Firebase) — never committed, never placed in a tracked file.

### 3. Tool layer (3 tools)

| Tool                 | Input                         | Source                                               | Output shape (sketch)                                                                                                                                                       |
| -------------------- | ----------------------------- | ---------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `weather`            | `{ location, matchDateTime }` | Real weather API (OpenWeatherMap or similar)         | `{ condition, tempC, humidity, windKph, rainChancePercent }`                                                                                                                |
| `pitch_report`       | `{ venueKey }`                | Historical engine (DuckDB) — no live external source | `{ avgFirstInningsScore, paceEconomy, spinEconomy, tossDecisionTrend, chaseWinRate }`                                                                                       |
| `player_recent_form` | `{ playerName }`              | Cricbuzz API → cache → LLM web-search fallback       | `{ playerId, recentBatting: [{score, opponent, format, date}] (5), recentBowling: [{figures, opponent, format, date}] (5), source: "cricbuzz" \| "cache" \| "web_search" }` |

All three tools return the same shape regardless of which internal tier actually served the data (relevant for `player_recent_form`'s fallback chain) — the agent and the frontend never need to know or care which source answered.

### 4. Agent orchestration

**Sequencing principle: don't let the LLM-provider decision block the rest of the build.** The data layer and the 3 tools can be built and tested now with zero LLM involvement. The "agent synthesis" step — the part that actually turns gathered match context into the 3 output pages — gets **stubbed with hand-written mock JSON** matching the real schemas (below) until a provider is chosen and billed. This unblocks data-layer and frontend work immediately.

**Pipeline flow (once the real LLM call replaces the mock):**

1. Given a `matchId` (or manually specified teams + venue + date), resolve both playing squads.
2. In parallel: call `weather`, `pitch_report`, and `player_recent_form` for every player in both squads.
3. Query the historical engine for specific batter-vs-bowler matchups relevant to the two squads facing each other.
4. Send the assembled context to the chosen LLM with the task + the 3 JSON schemas, using that provider's tool-use + structured-output mode.
5. Return the combined JSON to the frontend.

**Match simulator — a scoped expectation, not a limitation to hide:** an LLM-produced "win probability if you play 2 spinners" is a reasoned, stats-grounded _estimate_, not a calibrated predictive model. If more rigor is wanted later, a lightweight statistical model (e.g. logistic regression trained on historical features from the DuckDB engine) can produce the actual probability number, with the LLM used to explain/contextualize it rather than invent it — tracked as a stretch item, not required for v1.

### 5. The three output pages — JSON schema sketches

These are the contracts the mock data (Phase 2) must conform to, and what the real LLM call (Phase 3) must produce via structured output.

**Page 1 — Player Insights**

```json
{
  "players": [
    {
      "name": "string",
      "team": "string",
      "role": "batter | bowler | all-rounder | wicketkeeper",
      "keyInsight": "one-line summary",
      "bowlToPlan": "where/how to bowl at this player (if opposition)",
      "battingPlan": "how this player should approach batting here",
      "weakness": "short, specific, grounded in the matchup/historical data"
    }
  ]
}
```

**Page 2 — Best XI & Bowling Plan**

```json
{
  "bestXI": [{ "name": "string", "role": "string", "battingOrder": "number" }],
  "bench": ["string"],
  "bowlingPlan": [
    {
      "bowler": "string",
      "overs": "number",
      "phase": "powerplay | middle | death",
      "rationale": "string"
    }
  ],
  "fieldingNotes": "string",
  "rationale": "why this XI, grounded in historical + recent-form data"
}
```

**Page 3 — Match Simulator**

```json
{
  "scenario": "string (e.g. 'play 2 spinners instead of 1')",
  "baselineWinProbability": "number (0-1)",
  "scenarioWinProbability": "number (0-1)",
  "keyFactors": ["string"],
  "caveat": "explicit note that this is a reasoned estimate, not a calibrated model"
}
```

### 6. Frontend additions

- **Needs a router** (`react-router`) — none installed yet — for the 3 new pages/routes alongside the existing login.
- Each page renders its corresponding JSON payload from the backend (mock data in Phase 2, real in Phase 3 — same schema, so this is a drop-in swap).
- The Match Simulator page additionally lets the user pick a scenario (playing-XI variant, bowling combination) and re-request a simulation for that scenario.
- Visual design: follow `skills/frontendskills.md` (already in the repo) — distinctive, cricket/coaching-specific visual identity grounded in the subject matter, not a generic SaaS dashboard.

## Build Phases

1. **Data engine** — move `IPL.csv` out of `public/`, build DuckDB ingestion + Chepauk venue normalization + the representative queries above, delete the stray root `package.json`.
2. **Tool layer + mock synthesis** — `weather`, `pitch_report` (reads DuckDB), `player_recent_form` (Cricbuzz API, tested live, with cache). Define the 3 JSON schemas above precisely and hand-write mock payloads conforming to them, so the data layer and frontend can be built/tested end-to-end before an LLM provider is wired in.
3. **Agent orchestration (real)** — once the LLM provider is chosen and billed: backend wiring for that provider's tool-use + structured-output API, swap the mock synthesis step for a real call using the same schemas, run one end-to-end pipeline against a real upcoming or historical Chepauk match.
4. **Frontend** — add `react-router`, build the 3 pages against the schemas (works against Phase 2 mock data, doesn't need to wait for Phase 3), wire the "run analysis" trigger.
5. **Stretch** — statistical model for simulation probabilities; recent-form scraper as a further fallback, if still wanted once the API-based path is running in practice.

## Open decisions

- **Weather API key:** OpenWeatherMap key generated, pending activation (new keys can take up to ~2 hours to go live) — retest `current.json`/`forecast.json` before wiring it into the `weather` tool.
- **LLM provider for agent synthesis:** still deferred by design (see Agent Orchestration above) — this is the model provider plugged into LangChain/LangGraph, separate from the orchestration-framework decision itself (now resolved). Gemini recommended when decided; Cohere trial key usable for early experiments but not production-ready as-is.

## Verification plan (once Phases 1–3 land)

- Run the DuckDB ingestion and query a known Chepauk match to confirm venue normalization worked (all 3 spelling variants collapse to one `venue_key`).
- Hit each of the 3 tools in isolation against a real upcoming or historical Chepauk fixture and confirm well-formed output in the documented shape.
- Run the full pipeline once against a real match and manually sanity-check the 3 JSON outputs against what a human analyst would say — does the bowling plan make cricketing sense, do the win-probability deltas move in a sane direction for the scenario given.
