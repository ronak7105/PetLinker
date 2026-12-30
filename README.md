# PetLinker

PetLinker is a database-first pet adoption management system. It connects adopters with shelters while giving administrators a safe, auditable workflow for reviewing applications and recording successful adoptions.

This is an independent implementation inspired by the public concept of [vaibhavsorot/PetLinker](https://github.com/vaibhavsorot/PetLinker). The reference project was described as a React, Node.js, Express and PostgreSQL shelter platform. This implementation uses React, FastAPI and PostgreSQL, and does not modify or push to the reference repository.

## Features

- Public pet discovery with search, filters, sorting and pagination.
- JWT authentication with adopter and admin roles.
- Adoption applications with duplicate prevention and status tracking.
- Transactional admin approval: locks the application and pet, updates availability, records history, and rolls back on failure.
- Admin dashboard for pet CRUD, application review and adoption statistics.
- Normalized relational schema with constraints, indexes, triggers, views and stored functions.
- Dedicated SQL examples for joins, aggregates, `EXISTS`/`NOT EXISTS`, correlated subqueries, CTEs and window functions.
- Advanced pet discovery with multi-criteria filtering, popularity/application sorting and pagination.
- Per-user favourites/watchlists with popularity counts and explainable recommendations.
- Application lifecycle management with `under_review`, withdrawals, transition validation and immutable status history.
- Shelter profiles, adoption-rate rankings and PostgreSQL-backed admin analytics.
- Admin action auditing and a documented advanced SQL interview workbook.

## Architecture

```text
React + Vite
    | JSON over REST / JWT
FastAPI routes -> service layer -> SQLAlchemy connection pool
                                      |
                              PostgreSQL 16
                    schema + views + functions + triggers
```

## Public deployment

- Frontend: https://petlinker.vercel.app
- Backend API: https://petlinker-api.onrender.com
- Database: hosted PostgreSQL on Neon

The Vercel production build uses `VITE_API_URL=https://petlinker-api.onrender.com/api`. Render uses the hosted database connection string, a generated `JWT_SECRET`, and the Vercel origin in `FRONTEND_ORIGIN`; none of these secrets are stored in the repository.

## Relational model

```mermaid
erDiagram
    USERS ||--o{ ADOPTION_APPLICATIONS : submits
    USERS ||--o{ ADOPTION_HISTORY : adopts
    PETS }o--|| BREEDS : has
    PETS }o--|| PET_CATEGORIES : belongs_to
    PETS }o--|| SHELTERS : lives_at
    PETS ||--o{ ADOPTION_APPLICATIONS : receives
    ADOPTION_APPLICATIONS ||--o| ADOPTION_HISTORY : becomes
    SHELTERS ||--o{ PETS : lists
    SHELTERS ||--o{ ADOPTION_HISTORY : completes
```

The schema is in [`database/schema.sql`](database/schema.sql), realistic records are in [`database/seed.sql`](database/seed.sql), and explainable examples are in [`database/queries.sql`](database/queries.sql).
The additive production migration is [`database/migrations/001_advanced_features.sql`](database/migrations/001_advanced_features.sql), and the advanced SQL documentation is [`database/advanced_queries.sql`](database/advanced_queries.sql).

## Run locally

### 1. Start PostgreSQL

Docker is the quickest option:

```bash
docker compose up -d postgres
```

Or create a PostgreSQL database and run `database/schema.sql`, followed by `database/seed.sql`.

### 2. Start the API

```bash
cd backend
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy ..\\.env.example ..\\.env  # Windows
# cp ../.env.example ../.env      # macOS/Linux
uvicorn app.main:app --reload --port 8000
```

The API docs are available at http://localhost:8000/docs.

### 3. Start the React client

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. Set `VITE_API_URL` only when the API is not at `http://localhost:8000/api`.

## Demo accounts

The seed script creates these accounts with the password `PetLinker123!`:

- Admin: `admin@petlinker.dev`
- Adopter: `maya@example.com`

Change these credentials before any public deployment.

## API overview

| Method | Endpoint | Access | Purpose |
| --- | --- | --- | --- |
| POST | `/api/auth/register` | Public | Create an adopter account |
| POST | `/api/auth/login` | Public | Issue a JWT |
| GET | `/api/pets` | Public | Search available pets |
| GET | `/api/pets/{id}` | Public | Read pet and shelter details |
| POST | `/api/pets/{id}/applications` | Adopter | Submit an application |
| GET | `/api/applications/me` | Adopter | Track applications and history |
| GET | `/api/admin/stats` | Admin | Adoption dashboard metrics |
| POST | `/api/admin/pets` | Admin | Add a pet |
| PATCH | `/api/admin/applications/{id}` | Admin | Approve or reject an application |

FastAPI generates the complete OpenAPI reference at `/docs`.

## Deployment checklist

1. Create a hosted PostgreSQL database, run the two base database scripts, then apply the additive migrations in `database/migrations/` in filename order. The included [`render.yaml`](render.yaml) and [`vercel.json`](vercel.json) are production deployment manifests.
2. Deploy `backend/` to Render with `DATABASE_URL`, `JWT_SECRET` and `FRONTEND_ORIGIN` set.
3. Deploy `frontend/` to Vercel with `VITE_API_URL` set to the deployed API `/api` URL.
4. Configure production CORS and HTTPS-only cookies/tokens according to the host.
5. Verify health, registration, login, pet browsing, favourites, recommendations, shelter statistics, application submission, admin approval and adoption history against the public URLs before claiming the deployment is live.

No deployment credentials or secrets are stored in this repository.

