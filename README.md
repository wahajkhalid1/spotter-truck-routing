# Spotter Route Planner

Weather-aware truck routing. A driver enters origin, destination, departure time and load weight; the app compares three routes by forecast weather along each one and recommends the safest.

- `backend/`: Django + DRF API
- `frontend/`: React, Vite and TypeScript

## Risk and recommendation rules

The thresholds and load rules follow the assessment brief. Where the brief leaves room, these are the choices made:

- Band edges are lower-inclusive, so 35 mph is High and 0.25 in/hr of rain is High. For rain and snow, No Travel starts strictly above the Severe upper bound (above 1.00 in/hr of rain and above 3.0 in/hr of snow).
- Wind risk uses sustained wind at 10 m, not gusts. Gusts are shown next to each checkpoint for context.
- Load weight only changes the wind band. A checkpoint's risk is the worst of its wind, rain and snow levels.
- Each checkpoint stands for the road halfway to its neighbours, so a route's miles at each level add up to its total distance.
- The brief's ranking doesn't mention No Travel, so routes rank by No Travel miles first, then Severe miles, High miles, distance-weighted average risk and travel time. If every route has No Travel miles, the least-bad one is still returned but flagged as not passable.

## Weather and the heatmap

- Forecasts come from Open-Meteo in mph and inches. Wind uses the forecast hour nearest the truck's arrival at a checkpoint. Rain (including showers) and snow use the hourly total for the hour the truck is in, because Open-Meteo reports precipitation as the total for the preceding hour.
- Times on screen are in the viewer's time zone, which is shown next to the departure field and in checkpoint details.
- Departures in the past or more than 15 days ahead are rejected, since no forecast covers them.
- The heatmap covers a 0.5 degree grid around all three routes. The slider runs from the departure hour to 48 hours later. Each cell is coloured by its own risk score, which includes the load rules, so a single Severe cell shows as Severe instead of being averaged away. All 49 hours are loaded at once, so moving the slider never calls the server.

## Routing providers

With `HERE_API_KEY` set, routes come from HERE Routing v8 in truck mode with the load as gross vehicle weight, and places from HERE geocoding with autocomplete.

Without a key, routes come from the public Valhalla server on OpenStreetMap data, also in truck mode with the load weight, and places from Nominatim (no autocomplete). That server only routes trips up to 1,500 km; for longer trips the app falls back to OSRM car routes and says so on screen.

If the router returns fewer than three routes, the app shows the ones it has and says how many it found.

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

The frontend dev server proxies `/api` to `http://127.0.0.1:8000`. For a deployed frontend, set `VITE_API_URL` to the API's origin.

## Checks

```bash
cd backend && uv run pytest && uv run ruff check .
cd frontend && pnpm lint && pnpm build
```

## Deployment

The app deploys to Vercel as one project with two services (`vercel.json`): the Vite build serves the page, and `/api/*` goes to Django. Because both share one origin, the frontend calls `/api` directly and needs no CORS setup.

Environment variables on Vercel: `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=0`, `DJANGO_ALLOWED_HOSTS=.vercel.app` (plus any custom domain) and `HERE_API_KEY`.
