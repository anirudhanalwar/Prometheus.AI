# Prometheus.AI — Login Page: Full Report

This folder is a self-contained export of the login page from `frontend/src/login/`
so it can be dropped into another React project and look/behave identically.

```
login-page-export/
├── login.jsx          # the component (copy of frontend/src/login/login.jsx)
├── login.css          # all styling (copy of frontend/src/login/login.css)
├── assets/
│   ├── logo.png        # 1024×1024 — Greek-god/Prometheus flame mark, white on black
│   ├── stadium.png      # 1024×1024 — B&W cricket crowd photo, right-panel background
│   └── stars-bg.svg      # 640×640 tiled starfield, used on the global <body>, not the login page itself
└── README.md           # this file
```

## 1. Layout overview

Full-viewport, two-panel split screen (50/50), row flex, `min-height: 100vh`, no page scroll.

```
┌─────────────────────────────┬─────────────────────────────┐
│          LEFT PANEL          │         RIGHT PANEL          │
│      (black, content)        │   (stadium photo, cover)     │
│                               │                               │
│   [Prometheus flame logo]    │                               │
│                               │                               │
│   "hit the six                │     full-bleed B&W            │
│    or take the wicket"        │     cricket-crowd photo        │
│                               │     + left-edge dark gradient  │
│   ┌─────────────────────┐    │     overlay so it blends into  │
│   │  description text    │    │     the black left panel       │
│   │  [Continue w/ Google] │    │                               │
│   │  ── OR ──             │    │                               │
│   │  [email input]        │    │                               │
│   └─────────────────────┘    │                               │
│   [Continue with email]       │                               │
│   [Learn more ↓]              │                               │
└─────────────────────────────┴─────────────────────────────┘
```

Below **900px** viewport width it stacks vertically (left panel on top, stadium
image becomes a fixed 320px-tall strip below it) — see the `@media (max-width: 900px)`
block at the bottom of `login.css`.

## 2. Component structure (`login.jsx`)

React functional component, no external UI library — just plain JSX + CSS classes.

- `<main className="login-page">` — flex row wrapper
  - `.login-left` → `.login-content` (max-width 420px, centered column)
    - `.login-logo` → `<img>` of `logo.png` (80px wide)
    - `.login-heading` (`<h1>`) — "hit the six / or take the wicket" (`<br/>` for the line break)
    - `.login-card` — dark rounded card containing:
      - `.login-description` — tagline paragraph
      - `.google-button` — white pill button with **inline SVG** Google "G" logo (official 4-color mark, hand-coded `<svg>` — no external asset/icon font) + "Continue with Google" text
      - `.login-divider` — "OR" text with left/right horizontal rule pseudo-elements
      - `.email-input` — styled `<input type="email">`
    - `.email-button` — solid white "Continue with email" button (outside the card)
    - `.learn-more-button` — pill ghost button "Learn more ↓"
  - `.login-right` → `.stadium-image` (`<img>` of `stadium.png`, `object-fit: cover`) + `.stadium-overlay` (gradient div)

### Behavior / state
- `email` — controlled input state (`useState`)
- `handleGoogleLogin` — calls Firebase `signInWithPopup(auth, provider)`; on success currently just `console.log`s the user (TODO redirect); on failure shows a browser `alert`
- `handleEmailLogin` — currently just `console.log`s the email (not implemented)
- `handleLearnMore` — currently just `console.log`s (not implemented)

### External deps used by this component
- `react` (`useState`)
- `firebase/auth` → `signInWithPopup`
- a local `../firebase` module exporting `auth` and `provider` (a `GoogleAuthProvider`)

## 3. How it's wired into the app

In `App.jsx`, this is the **gate** for the whole app — not a route:

```jsx
if (!authChecked) return <div className="auth-loading" />
if (!user) return <Login />
// otherwise render the authenticated <BrowserRouter> app
```

Auth state comes from `onAuthStateChanged(auth, ...)` in a top-level `useEffect`.

### `firebase.js` (auth setup)

```js
import { initializeApp } from "firebase/app";
import { getAuth, GoogleAuthProvider, setPersistence, browserLocalPersistence } from "firebase/auth";
import { getAnalytics } from "firebase/analytics";

const firebaseConfig = {
  apiKey:            import.meta.env.VITE_FIREBASE_API_KEY,
  authDomain:        import.meta.env.VITE_FIREBASE_AUTH_DOMAIN,
  projectId:         import.meta.env.VITE_FIREBASE_PROJECT_ID,
  storageBucket:     import.meta.env.VITE_FIREBASE_STORAGE_BUCKET,
  messagingSenderId: import.meta.env.VITE_FIREBASE_MESSAGING_SENDER_ID,
  appId:             import.meta.env.VITE_FIREBASE_APP_ID,
  measurementId:     import.meta.env.VITE_FIREBASE_MEASUREMENT_ID,
};

const app      = initializeApp(firebaseConfig);
const auth     = getAuth(app);
const provider = new GoogleAuthProvider();
setPersistence(auth, browserLocalPersistence);
```

Env vars live in `frontend/.env` (Vite requires the `VITE_` prefix to expose
them to the browser) — **this file is not included here since it contains
project secrets/keys; the other project needs its own Firebase project + its
own `.env` with these 7 keys**, or you point it at the same Firebase project
if you want shared auth.

## 4. Visual design tokens

| Element | Value |
|---|---|
| Page background (left panel) | transparent → shows through to black `<body>` (`#000000`) |
| Card background | `#111111`, border `#2e2e2e`, `border-radius: 24px` |
| Heading font | `Georgia, "Times New Roman", serif`, 44px, `letter-spacing: -1.5px` |
| Logo/description font | same Georgia serif stack |
| Body/UI font (buttons, input) | `Arial, sans-serif` (Google button specifically uses `'Roboto', Arial, sans-serif`) |
| Primary text color | `#ffffff` |
| Secondary/muted text | `#aaaaaa` / `#888888` / `#555555` (graduated grays) |
| Google button | white bg, `#3c4043` text, `1px solid #dadce0` border, 10px radius, 52px tall |
| Email input | `#1a1a1a` bg, `1px solid #333`, focus border → `#ffffff`, 52px tall, 10px radius |
| "Continue with email" button | solid white bg, black bold text, 52px tall, 10px radius |
| "Learn more" button | transparent, `#888` text, `1px solid #2e2e2e`, fully-rounded pill (30px radius) |
| Global page background (body, behind everything) | `#000000` + tiled `stars-bg.svg` (640×640, repeating, `background-attachment: fixed`) |
| Scrollbars | hidden globally (`::-webkit-scrollbar { display: none }` + `scrollbar-width: none`) |

No external font files/CDN — everything uses system/web-safe font stacks
(Georgia/Times New Roman serif for headings, Arial/Roboto sans-serif for UI).

## 5. Assets

| File | Dimensions | Format | Used for |
|---|---|---|---|
| `assets/logo.png` | 1024×1024 | JPEG-encoded, `.png` extension | Brand mark — white line-art of a robed, laurel-crowned figure holding a flame (Prometheus), on transparent-looking black. Rendered at 80px wide in the UI. |
| `assets/stadium.png` | 1024×1024 | JPEG-encoded, `.png` extension | Black-and-white photo of a packed cricket stadium crowd at a night match, used full-bleed with `object-fit: cover` on the right panel, plus `filter: brightness(0.85) contrast(1.05)` and a left-edge dark gradient overlay so it blends into the black left panel. |
| `assets/stars-bg.svg` | 640×640 viewBox | SVG | Tiled starfield (random small white circles, varying opacity, on black) applied to the **global `<body>` background** (`index.css`), not the login component itself — include it only if you want the same page backdrop app-wide. |

Note: both PNGs are actually JPEG data saved with a `.png` extension (confirmed via `file`) — harmless, but worth knowing if the other codebase has strict image-type validation.

The Google "G" icon is **not an asset file** — it's an inline multi-path SVG
hard-coded directly in `login.jsx` (official 4-brand-color Google logo, viewBox `0 0 48 48`).

## 6. Dependencies to install in the target project

```json
"firebase": "^12.19.0",
"react": "^19.2.8",
"react-dom": "^19.2.8"
```

(`react-router-dom` is only needed if you're also replicating the auth-gate
routing pattern from `App.jsx`, not for the login page in isolation.)

## 7. Minimal integration steps elsewhere

1. Copy `login.jsx`, `login.css`, and the three files in `assets/` into the
   target project (e.g. `src/login/` and `src/assets/`).
2. Adjust the two `import ... from "../assets/..."` paths in `login.jsx` if
   your folder layout differs.
3. Create a `firebase.js` in the target project exporting `auth` and
   `provider` (see §3 above) — needs its own Firebase project config/env vars.
4. Render `<Login />` wherever you gate on auth state (or just drop it in as
   a standalone page/route).
5. Optional: copy the relevant bit of `index.css` (global reset + black body
   + `stars-bg.svg` tiling + hidden scrollbars) if you want the exact same
   page chrome outside the component itself.
