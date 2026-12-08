# Spotter Route Planner

Weather-aware truck routing. A driver enters origin, destination, departure time and load weight; the app compares three routes by forecast weather along each one and recommends the safest.

- `backend/`: Django + DRF API
- `frontend/`: React, Vite and TypeScript

## Risk and recommendation rules

The thresholds and load rules follow the assessment brief. Where the brief leaves room, these are the choices made:

- Band edges are lower-inclusive, so 35 mph is High and 0.25 in/hr of rain is High. For rain and snow, No Travel starts strictly above the Severe upper bound (above 1.00 in/hr of rain and above 3.0 in/hr of snow).
- Load weight only changes the wind band. A checkpoint's risk is the worst of its wind, rain and snow levels.
- Each checkpoint stands for the road halfway to its neighbours, so a route's miles at each level add up to its total distance.
- The brief's ranking doesn't mention No Travel, so routes rank by No Travel miles first, then Severe miles, High miles, distance-weighted average risk and travel time. If every route has No Travel miles, the least-bad one is still returned but flagged as not passable.

## Local setup

Requirements: Python 3.13 with [uv](https://docs.astral.sh/uv/), Node 22 with pnpm.

```bash
cd backend
cp .env.example .env
uv sync
uv run python manage.py runserver
```

```bash
cd frontend
pnpm install
pnpm dev
```

The frontend dev server proxies `/api` to `http://127.0.0.1:8000`.

## Checks

```bash
cd backend && uv run pytest && uv run ruff check .
cd frontend && pnpm lint && pnpm build
```
