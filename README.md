# Simple expense update

This version adds multiple paid amounts to one expense and automatically splits
its total by each selected person's days in the chosen period. Each registered
member can change their own contribution. Owners and admins can enter everyone's
contributions and can change the people and dates for an open expense. Guests
have no login, so an owner or admin enters their contributions.

To upgrade an existing installation, first back up the database. Copy your
existing `.env` into this project root; keep the original `DATABASE_URL` and
`SECRET_KEY`. Install the requirements in your virtual environment and run
`alembic current`, `alembic upgrade head`, and `alembic current`. The new
head is `b2f70e43d1a8`. Start the matching updated frontend and backend
together. Legacy expenses remain readable and editable in their original form;
completed records remain locked. New simple expenses store contributions in the
new migration table and do not rewrite old expenses.

Example: three people paid 40, 20 and 60 for an equal 10-day stay. Each owes
40, so the person who paid 20 owes 20 to the person who paid 60. If three people
stayed 10 days and a fourth stayed 5 days, a total of 120 is split over 35
person-days: the fourth person's share is 17.14 and the remaining 102.86 is
split among the other three, with paise allocated deterministically.

Membership dates under People must reflect the actual stay; both joining and
leaving dates are inclusive. An owner can add a guest later and edit an open
simple expense to include them. Once a person's membership has been used in a
financial record, membership dates cannot be edited. The optional direct
PostgreSQL migration and concurrency checks should be run on a staging copy.

# RoomSplit / Hive16 backend

FastAPI and PostgreSQL API for household expenses, registered or name-only
roommates, item-wise splitting and manually completed hisaab cycles.

## Important: existing installation

This archive contains source code and database migrations, **not** your `.env`
file or database. Back up your existing PostgreSQL database before applying a
migration. Preserve your existing `.env`, particularly `DATABASE_URL` and
`SECRET_KEY`; changing the key invalidates existing tokens. Do not copy a new
sample over your existing credentials. From the project root:

```bash
source venv/bin/activate
pip install -r requirements.txt
alembic current
alembic upgrade head
alembic current
uvicorn app.main:app --reload
```

The latest revision in this package is `b2f70e43d1a8`. Alembic applies only
the missing revisions in order; it does not recreate your existing tables.
Swagger is at http://localhost:8000/docs. `/health` checks that the application
process is running; it is not a database health check.

## New local installation

Requirements: Python 3.11+ and PostgreSQL 15+. Create a PostgreSQL database and
user first, then:

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python3 -c "import secrets; print(secrets.token_urlsafe(32))"
```

Edit `.env`: set `DATABASE_URL` to your own PostgreSQL credentials and replace
`SECRET_KEY` with the generated value. URL-encode special characters in the
database password. Use the same `localhost` hostname for frontend and API in
local development. Never commit `.env`. Run `alembic upgrade head` and
`uvicorn app.main:app --reload`. The example credentials are placeholders.

For the optional **local-only** Docker setup, first fill in `.env` with a real
random secret and a URL-safe `POSTGRES_PASSWORD` (letters, digits, `_`, or `-`), then run
`docker compose up --build`. It uses its own PostgreSQL volume, not your host
database; do not use `docker compose down -v` if you want to keep its data.
Compose and Docker build were not exercised in this environment.

## How a hisaab works

1. Log in, create a group and add registered members or name-only guests.
2. Add expenses. A group member who creates an open expense, or an owner/admin,
   can replace it with `PUT` to change participants or split details.
3. For an expense item choose `equal`, `custom`, `percentage` or `person_day`.
   A person-day item includes inclusive `period_start` and `period_end` and
   membership IDs; each member's stay is counted within that period.
4. `GET /api/v1/groups/{id}/balances` shows the **current open cycle**.
   Positive net balance means receives; negative means pays. An optional preview
   proposes transfers; it does not make payments.
5. An owner or admin calls `POST /api/v1/groups/{id}/settlements/complete`.
   This manually declares the current cycle complete, stores a snapshot and
   starts the next balance at zero. It does not verify or transfer money.
   Pending payments must first be confirmed, rejected or cancelled.
6. Completed expense records cannot be edited. History preserves the balances,
   proposed transfers, expenses and confirmed payments as they appeared at
   completion. Additional expenses, including those dated the same day, belong
   to the new cycle. `period_start` and `period_end` in the history are the
   earliest/latest included record dates, not exclusive time windows.

Money uses decimal strings such as `"6000.00"`, Python `Decimal` and PostgreSQL
`NUMERIC`. Item totals use half-up rounding to paise; remainder allocation is
deterministic. Responses serialize decimal values as strings. `member_id`
always refers to the membership record returned by the group member endpoint,
not the user account ID. Joining and leaving dates are inclusive for person-day
allocation. A member with a leaving date loses group access immediately.

Name-only guests have no login. They can be payers or participants in expenses,
but the optional in-app payment confirmation flow requires active registered
users. The owner can manually settle and complete a cycle with guests without
recording in-app payments. Ownership transfer, editing closed records, audit
adjustments, PDF/spreadsheet exports, and former-member payment confirmation are
not implemented. Existing legacy settlements without a snapshot may return
`snapshot: null`; no prior financial data is deleted.

There is no built-in login rate limiting or password recovery in this version.
Add those and review deployment security before exposing it to the public.

## Main endpoints (all under `/api/v1`)

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/auth/register`, `/auth/login` | Register and obtain an access token |
| POST | `/auth/refresh`, `/auth/logout` | Restore or end the cookie session |
| GET | `/users/me` | Current user |
| POST/GET | `/groups` | Create or list groups |
| GET/PUT | `/groups/{id}` | View or update a group |
| POST/GET | `/groups/{id}/members` | Add registered member / list memberships |
| POST | `/groups/{id}/guests` | Add a roommate by name and dates |
| PATCH | `/groups/{id}/members/{member_id}/role` | Owner changes registered member role |
| PUT | `/groups/{id}/members/{member_id}/dates` | Correct dates before the member is used in financial records |
| POST | `/groups/{id}/members/{member_id}/leave` | Member leaves or authorized removal |
| POST/GET | `/groups/{id}/expenses` | Create or list expenses |
| GET/PUT | `/groups/{id}/expenses/{expense_id}` | Expense details / replace an open expense |
| GET | `/groups/{id}/balances` | Current cycle balances |
| GET | `/groups/{id}/settlement-preview` | Suggested transfers, no write |
| POST | `/groups/{id}/settlements/complete` | Finish and snapshot the current cycle |
| GET | `/groups/{id}/settlements` | Completed history |
| GET | `/groups/{id}/settlements/{settlement_id}` | Saved snapshot |
| POST/GET | `/groups/{id}/payments` | Record pending / list payments |
| POST | `/groups/{id}/payments/{payment_id}/confirm`, `/reject`, `/cancel` | Resolve pending payments |
| GET | `/groups/{id}/dashboard` | Current summary and transfer suggestions |
| GET | `/groups/{id}/analytics` | Category and monthly spending; optional `from_date`, `to_date` |

Expense listing supports `completed=true` or `completed=false`, `limit`, and
`offset`. Other paginated lists use `limit` and `offset`. All group data checks
current membership. Admins and owners can manage group members; only the owner
can change member roles or add admins. Financial values in a completed snapshot
are not recomputed when the next cycle changes.

## Authentication and browser use

The frontend sends the access token as `Authorization: Bearer <token>`.
Login also sets an HttpOnly cookie for a fixed 30-day session by default. Send
browser requests with credentials enabled. Refresh/logout require an `Origin`
matching `CORS_ORIGINS`. If a same-origin browser omits `Origin`, the backend
accepts a `Referer` only when its origin exactly matches `CORS_ORIGINS`.
`APP_ENV=production` enables `Secure` and
`SameSite=None` for the cookie and requires HTTPS. Browsers may block third-party
cookies when frontend and API use different sites; a same-site deployment or a
compatible authentication design is needed in that case. Configure exact trusted
origins; do not use a wildcard with credentials.

## Tests and migration checks

```bash
python -m pytest -q
alembic check
```

The default automated tests create a temporary SQLite database and never use
your configured PostgreSQL database. PostgreSQL-specific concurrency tests are
skipped under SQLite. An optional disposable PostgreSQL test database may be
used with `ROOMSPLIT_TEST_DATABASE_URL`, but the test fixture only accepts a
local database named `roomsplit_integration_test` because it drops and recreates
its tables. **Never use a database containing real data for tests.**

The original project plan is preserved in `docs/original_project_plan.md`.
No software can be guaranteed bug-free: verify migrations and run a full
end-to-end check on a staging copy before using real financial data or deploying.
