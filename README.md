# Spotter Route Planner

Weather-aware truck routing. A driver enters origin, destination, departure time and load weight; the app compares three routes by forecast weather along each one and recommends the safest.

- `backend/`: Django + DRF API
- `frontend/`: React, Vite and TypeScript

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
