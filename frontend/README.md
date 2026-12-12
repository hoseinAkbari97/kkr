# Konkoor Mini App (Frontend)

React 19 + Vite + TypeScript frontend for the Konkoor Bale Mini App. The UI is
Persian/RTL, renders LaTeX with KaTeX, and talks to the FastAPI backend through
`src/lib/api.ts`.

## Scripts

| Task | Command |
| --- | --- |
| Dev server | `npm run dev` |
| Production build | `npm run build` (`tsc -b` + `vite build`) |
| Unit tests | `npm run test` (Vitest, jsdom) |
| Lint | `npm run lint` |

The dev server runs at <http://localhost:5173>; open
<http://localhost:5173/?tenant=default> to pass a tenant slug. Vite proxies
`/api` to `http://localhost:8000`, override the API base with
`VITE_API_BASE_URL` when needed.

## Structure

```text
src/
├── components/
│   ├── BottomNav.tsx
│   └── MathText.tsx          # inline $...$ / block $$...$$ KaTeX in RTL prose
├── context/AuthContext.tsx   # Bale initData -> JWT, dev fallback login
├── features/
│   ├── drills/DrillSolver.tsx
│   ├── home/Home.tsx
│   ├── review/ReviewQueue.tsx
│   ├── teacher/
│   │   ├── RequireTeacher.tsx    # role gate for /teacher/*
│   │   ├── TeacherDrills.tsx    # authoring, publishing, item builder
│   │   └── TeacherAnalytics.tsx # RTL cohort-weakness heatmap
│   └── vault/MistakeVault.tsx
├── lib/
│   ├── api.ts                # typed backend client
│   └── bale.ts               # safe Bale WebApp SDK wrapper
├── test/setup.ts             # jest-dom + cleanup
├── __tests__/                # Vitest + Testing Library suites
├── index.css                 # Tailwind v4 + RTL/math styles
└── main.tsx                  # router, auth provider, layout
```

`public/manifest.webmanifest` declares `dir: "rtl"`, `lang: "fa"` and
`display: "standalone"` for the installed Mini App experience.

## Authentication flow

1. Inside Bale, `window.Bale.WebApp.initData` is read by `src/lib/bale.ts`.
2. `AuthContext` exchanges it with `POST /api/v1/auth/bale-miniapp` (snake_case
   `tenant_slug` / `init_data` payload) and stores the returned JWT in
   `sessionStorage`.
3. On later loads the stored JWT is validated with `GET /api/v1/auth/me`.
4. Outside Bale, with no stored token, a dev fallback login screen is rendered.

## Testing

Vitest runs with `jsdom` and `@testing-library/jest-dom` (configured in
`vitest.config.ts`). Coverage includes:

- `MathText` — Persian prose mixed with inline and display LaTeX inside
  `dir="ltr"` containers.
- `AuthContext` — `initData` → JWT storage and user exposure; dev fallback.
- `DrillSolver` — MCQ and True/False submission, solution display and the
  "به دفتر خطا اضافه شد" auto-capture badge.
- `ReviewQueue` — reveal SM-2 ratings, call `reviewMistake` with the exact card
  ID and rating, advance cards and reach the empty state.
- `RequireTeacher` — students are redirected from `/teacher/*` to `/drills`;
  teachers and admins pass.
- `TeacherDrills` — drill creation, curriculum-node selection, publish toggle
  and an MCQ item submission with a KaTeX prompt.
- `TeacherAnalytics` — RTL heatmap rows, severity data attributes, dominant
  error-tag labels and the empty state.

```bash
npm run test
npm run build
```
