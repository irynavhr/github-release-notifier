# GitHub Release Notifier

A monolithic Python service that lets users subscribe to email notifications for new GitHub repository releases.

## Architecture & Logic

### Components

```
┌─────────────────────────────────────────────────────┐
│                    FastAPI App                       │
│                                                      │
│  ┌──────────┐  ┌──────────────┐  ┌───────────────┐  │
│  │  REST API │  │   Scanner    │  │   Scheduler   │  │
│  │  /api/*   │  │  (poll GH)  │  │  (APScheduler)│  │
│  └──────────┘  └──────────────┘  └───────────────┘  │
│       │               │                              │
│  ┌──────────┐  ┌──────────────┐  ┌───────────────┐  │
│  │  GitHub  │  │    Email     │  │  Subscription │  │
│  │  Service │  │   Service    │  │    Service    │  │
│  └──────────┘  └──────────────┘  └───────────────┘  │
│       │                                 │            │
│  ┌──────────┐                    ┌──────────────┐   │
│  │  Redis   │                    │  PostgreSQL  │   │
│  │  Cache   │                    │  (SQLAlchemy)│   │
│  └──────────┘                    └──────────────┘   │
└─────────────────────────────────────────────────────┘
```

### Flow

1. **Subscribe** (`POST /api/subscribe`):
   - Validates `owner/repo` format (400 if invalid)
   - Calls GitHub API to verify repo exists (404 if not, 429 if rate-limited)
   - Fetches the current latest release and stores it as `last_seen_tag` — this prevents sending notifications for releases that already existed when the user subscribed
   - Saves subscription to PostgreSQL

2. **Scanner** (runs every N minutes via APScheduler):
   - Loads all active subscriptions from DB
   - Groups by repo to avoid duplicate GitHub API calls
   - For each repo: fetches latest release from GitHub (with Redis caching, TTL 10 min)
   - If `new_tag != last_seen_tag` → sends email and updates `last_seen_tag`
   - If email delivery fails → does NOT update `last_seen_tag` (will retry next scan)
   - Stops scanning on rate limit (429) to avoid burning remaining quota

3. **Unsubscribe** (`DELETE /api/unsubscribe`):
   - Soft-deletes: sets `is_active = false`, keeps the record for auditing

### Key Design Decisions

- **Soft delete**: subscriptions are deactivated, not deleted — easier to audit and reactivate
- **last_seen_tag set on subscribe**: avoids flooding new subscribers with old release notifications
- **Per-repo deduplication in scanner**: if 100 people subscribe to `golang/go`, only 1 GitHub API call is made per scan cycle
- **Email failure = no tag update**: ensures at-least-once delivery — if SMTP fails, the notification will be retried on next scan
- **Redis cache with 10 min TTL**: stays within GitHub's rate limit (60 req/hr unauthenticated, 5000 with token)

---

## Quick Start

### With Docker (recommended)

```bash
# 1. Clone the repo
git clone https://github.com/your-org/github-release-notifier
cd github-release-notifier

# 2. Copy and fill in environment variables
cp .env.example .env
# Edit .env — set SMTP credentials and optionally GITHUB_TOKEN

# 3. Start everything
docker compose up --build

# API available at http://localhost:8000
# Swagger UI at http://localhost:8000/docs
```

### Local Development

```bash
# Requires: Python 3.12+, PostgreSQL, Redis

python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# Edit .env with your local DB/Redis/SMTP settings

# Run migrations
alembic upgrade head

# Start the server
uvicorn app.main:app --reload --port 8000
```

---

## API Reference

See [`swagger.yaml`](./swagger.yaml) — paste it into [editor.swagger.io](https://editor.swagger.io) for interactive docs.

Also available at `http://localhost:8000/docs` when running.

### Endpoints

| Method   | Path               | Description                         |
|----------|--------------------|-------------------------------------|
| `POST`   | `/api/subscribe`   | Subscribe to repository releases    |
| `DELETE` | `/api/unsubscribe` | Unsubscribe from repository releases|
| `GET`    | `/health`          | Health check                        |
| `GET`    | `/metrics`         | Prometheus metrics                  |

### Subscribe

```bash
curl -X POST http://localhost:8000/api/subscribe \
  -H "Content-Type: application/json" \
  -d '{"email": "you@example.com", "repo": "golang/go"}'
```

**Response 201:**
```json
{
  "id": 1,
  "email": "you@example.com",
  "repo": "golang/go",
  "last_seen_tag": "go1.22.3",
  "is_active": true
}
```

### Unsubscribe

```bash
curl -X DELETE http://localhost:8000/api/unsubscribe \
  -H "Content-Type: application/json" \
  -d '{"email": "you@example.com", "repo": "golang/go"}'
```

**Response 200:**
```json
{"message": "Successfully unsubscribed."}
```

---

## Configuration

All configuration is via environment variables (see `.env.example`):

| Variable                | Default                        | Description                              |
|-------------------------|--------------------------------|------------------------------------------|
| `DATABASE_URL`          | postgres://...@db/...          | Async PostgreSQL URL                     |
| `DATABASE_URL_SYNC`     | postgres://...@db/...          | Sync URL (for Alembic migrations)        |
| `GITHUB_TOKEN`          | *(empty)*                      | GitHub PAT — raises rate limit to 5000/hr|
| `SMTP_HOST`             | `smtp.gmail.com`               | SMTP server hostname                     |
| `SMTP_PORT`             | `587`                          | SMTP port (STARTTLS)                     |
| `SMTP_USER`             | *(empty)*                      | SMTP username                            |
| `SMTP_PASSWORD`         | *(empty)*                      | SMTP password / app password             |
| `SMTP_FROM`             | `noreply@example.com`          | From address for notifications           |
| `REDIS_URL`             | `redis://redis:6379/0`         | Redis connection URL                     |
| `REDIS_CACHE_TTL`       | `600`                          | GitHub API cache TTL in seconds          |
| `API_KEY`               | *(empty)*                      | If set, all endpoints require `X-API-Key`|
| `SCAN_INTERVAL_MINUTES` | `10`                           | How often the scanner polls GitHub       |

### Gmail SMTP Setup

1. Enable 2FA on your Google account
2. Go to **Google Account → Security → App passwords**
3. Generate a password for "Mail"
4. Use that as `SMTP_PASSWORD`

---

## Running Tests

```bash
# Unit tests only (no external dependencies needed)
pytest app/tests -v

# With coverage
pytest app/tests -v --cov=app --cov-report=term-missing
```

Test coverage includes:
- `test_github_service.py` — repo format validation, API calls, cache hits, error handling
- `test_subscription_service.py` — subscribe/unsubscribe logic, duplicate detection, error propagation
- `test_scanner_service.py` — new release detection, no-op when tag unchanged, rate-limit handling, per-repo deduplication, email-failure retry safety

---

## Extra Features Implemented

| Feature                   | Status | Notes                                              |
|---------------------------|--------|----------------------------------------------------|
| Redis caching (10 min TTL)| ✅     | `app/services/github.py` — gracefully degrades if Redis unavailable |
| API key authentication    | ✅     | Set `API_KEY` env var; header `X-API-Key`          |
| Prometheus metrics        | ✅     | `GET /metrics` — subscriptions, notifications, scanner runs, HTTP stats |
| GitHub Actions CI         | ✅     | `.github/workflows/ci.yml` — lint + tests on push  |
| Swagger spec              | ✅     | `swagger.yaml` — paste into editor.swagger.io      |

---

## Database Schema

```sql
CREATE TABLE subscriptions (
    id          SERIAL PRIMARY KEY,
    email       VARCHAR NOT NULL,
    repo        VARCHAR NOT NULL,        -- format: owner/repo
    last_seen_tag VARCHAR,               -- NULL = no releases yet
    is_active   BOOLEAN NOT NULL DEFAULT TRUE,
    created_at  TIMESTAMPTZ DEFAULT now(),
    updated_at  TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX ix_subscriptions_email ON subscriptions(email);
CREATE INDEX ix_subscriptions_repo  ON subscriptions(repo);
```

Migrations are managed with **Alembic** and run automatically on container startup via `entrypoint.sh`.

---

## Project Structure

```
github-release-notifier/
├── app/
│   ├── api/
│   │   ├── auth.py          # API key middleware
│   │   ├── routes.py        # FastAPI route handlers
│   │   └── schemas.py       # Pydantic request/response models
│   ├── core/
│   │   ├── dependencies.py  # FastAPI DI helpers
│   │   ├── metrics.py       # Prometheus metrics
│   │   └── scheduler.py     # APScheduler setup
│   ├── db/
│   │   └── models.py        # SQLAlchemy models + async engine
│   ├── services/
│   │   ├── email.py         # SMTP email sender
│   │   ├── github.py        # GitHub API client with Redis cache
│   │   ├── scanner.py       # Release scanner (core polling logic)
│   │   └── subscription.py  # Subscription business logic
│   ├── tests/
│   │   ├── test_github_service.py
│   │   ├── test_scanner_service.py
│   │   └── test_subscription_service.py
│   ├── config.py            # Pydantic settings
│   └── main.py              # FastAPI app + lifespan hooks
├── migrations/
│   ├── versions/
│   │   └── 0001_initial.py  # Create subscriptions table
│   └── env.py               # Alembic configuration
├── .github/
│   └── workflows/
│       └── ci.yml           # GitHub Actions CI
├── alembic.ini
├── docker-compose.yml
├── Dockerfile
├── entrypoint.sh            # Runs migrations then starts server
├── pytest.ini
├── requirements.txt
├── swagger.yaml
└── .env.example
```
