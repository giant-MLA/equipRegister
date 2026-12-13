# Equipment Register

A small register of company equipment. People sign in, browse and search the company's
items, and (if they are an editor) bulk-load items from a CSV that is processed in the
background while they watch it.

- `api/` — Django 6 + Django REST Framework, PostgreSQL, Celery + Redis, JWT auth,
  OpenAPI schema via drf-spectacular, dependencies managed with uv.
- `web/` — Next.js 16 (App Router), React 19, TypeScript, TanStack Query, Tailwind CSS.
  The API client types are generated from the API's OpenAPI schema.

## Run it

You need Docker Desktop with Compose v2. Nothing else — no Python or Node on the host.

```bash
docker compose up --build
```

The first start builds two images, runs migrations, and creates the demo accounts. Give
it a minute; the API reports healthy at `http://localhost:8000/api/health/` when it is
ready, and the web app waits for that.

| What | Where |
|---|---|
| Web app | http://localhost:3000 |
| API root | http://localhost:8000/api/ |
| API docs (Swagger) | http://localhost:8000/api/schema/docs/ |
| Django admin | http://localhost:8000/admin/ |
| PostgreSQL | `localhost:5433` (published so you can point a client at it) |

### Ports

Defaults are `3000` for the web app and `8000` for the API. If either is taken:

```bash
WEB_PORT=3100 docker compose up --build
```

`WEB_PORT` moves the published port *and* the CORS origin the API accepts, so they cannot
drift apart. If you move the API instead, set both variables, because the browser URL is
baked into the web build:

```bash
API_PORT=9000 NEXT_PUBLIC_API_URL=http://localhost:9000 docker compose up --build
```

### Stopping / resetting

```bash
docker compose down        # stop, keep the database and uploaded files
docker compose down -v     # stop and wipe both
```

## Sign in

Four accounts, seeded on every start from `api/accounts/demo_users.json`:

| Kind | Email | Password | Can do |
|---|---|---|---|
| Viewer | `viewer@example.com` | `ViewerPass123!` | Browse and search the register. No import. |
| Editor | `editor@example.com` | `EditorPass123!` | Everything above, plus CSV imports. |
| Viewer | `grace.mutiso@example.com` | `GracePass123!` | Browse and search the register. No import. |
| Editor | `samuel.kamau@example.com` | `SamuelPass123!` | Everything above, plus CSV imports. |

The list is data, not code — add a person or change a role by editing that JSON and restarting
(`uv run python manage.py ensure_demo_users` applies it to a running database). The command is
idempotent: it creates what is missing and leaves existing accounts, including changed
passwords, alone. `--force` resets the listed passwords; `--file` seeds a different file.

Both editors are *staff* users, so they can sign in to Django admin at `/admin/`, but they have
no model permissions there — for real admin work, create a superuser:

```bash
docker compose exec api python manage.py createsuperuser
```

Set `SEED_DEMO_USERS=0` to skip seeding the demo accounts altogether.

## Using it

- **Equipment** — search across SKU, name, category and manufacturer; filter by category
  and by ownership; sort by SKU, name, quantity or price; paginate. Every column from the
  register is on screen, including who is responsible for the item. Editors can also add,
  edit or delete a single item by hand, and every item carries a change history: what
  moved, from what to what, by whom, and whether it came from this screen or an import.
- **Imports** — editors see an upload card they can drop files onto, one or a batch. Each file
  becomes its own import, uploaded one at a time, with its own row in the list and its own
  result — open one to watch it run and see the totals plus every row that was rejected and
  why. Anything that is not a `.csv` is refused in the browser before it costs an upload.
- **Template** — the "Download template" button gives you a CSV with the exact header and
  two example rows, so the column names cannot be guessed wrong.

## The CSV format

```
sku,name,category,manufacturer,quantity,unit_price,ownership,assigned_to,department,custodian
LT-0001,ThinkPad T14 Gen 4,LAPTOP,Lenovo,12,1450.00,owned,A. Mwangi,IT,A. Mwangi
```

| Column | Required | Rules |
|---|---|---|
| `sku` | yes | Unique item code. Upper-cased on the way in, so `lt-0001` and `LT-0001` are the same item. Letters, digits, `.`, `_`, `-`. |
| `name` | yes | Up to 255 characters. |
| `category` | yes | Upper-cased. Free text — a new category just appears in the filter. |
| `manufacturer` | yes | Up to 128 characters. |
| `quantity` | yes | Whole number, zero or more. |
| `unit_price` | yes | Number, zero or more, stored to 2 decimals. Thousands separators are tolerated. |
| `ownership` | yes | One of `owned`, `leased`, `rented`, `borrowed` (case-insensitive). |
| `assigned_to` | one of the three | Who is answerable for the item. |
| `department` | one of the three | |
| `custodian` | one of the three | |

Every row needs at least one of the three assignment columns filled in. The header must
contain every required column plus at least one assignment column; extra columns are
ignored, and column names are matched case-insensitively with spaces or hyphens treated
as underscores (`Unit Price` = `unit_price`).

**Import policy**

- Up to 50 MB and 200,000 data rows.
- Every row is checked and recorded before anything is written. If more than **5%** of
  rows fail, the whole file is rejected and **nothing** is imported — a file that is
  broadly broken is a file that needs fixing, not patching.
- Under the threshold, the good rows are imported and the bad ones are listed.
- Rows are upserted by SKU, so a newer export updates the existing items instead of creating
  duplicates.
- The **same bytes can only be imported once**. Re-uploading a file the API has already taken
  is refused with `409` and a message naming the original import, because replaying an older
  export silently puts its values back over everything changed since. `allow_reimport=true` —
  the "Import anyway" button — overrides it deliberately. The check is byte-exact: an export
  re-saved through Excel is a different file and will get through, which is why the counters
  below matter.
- A row that matches a stored item but moves no field is counted as **unchanged**, not
  updated, so a no-op import reads `0 created, 0 updated, 200,000 unchanged` instead of
  pretending it did a day's work.
- The same SKU twice inside one file is an error on the second occurrence.

The percentage and the row ceiling are configurable (`IMPORT_MAX_INVALID_RATIO`,
`IMPORT_MAX_ROWS`, `IMPORT_MAX_FILE_BYTES`).

## Running the tests

The API has the test suite (66 tests, pytest + pytest-django). It needs a PostgreSQL to
run against.

**In Docker** (uses the database from the compose stack):

```bash
docker compose up -d db
docker compose run --rm test
```

**On the host with uv** (faster loop):

```bash
docker compose start db          # the suite needs a database
cd api
uv sync
uv run pytest -q
```

That works without exporting anything because `api/config/settings.py` reads a `.env` at the
repo root: copy `.env.example` to `.env` once and set `POSTGRES_PORT=5433` (the port compose
publishes). Real environment variables always win over the file.

To point the app at a Postgres of your own instead, set one variable in `.env` — it wins over
every `POSTGRES_*` value:

```
DATABASE_URL=postgresql://user:password@localhost:5432/yourdatabase
```

The database has to exist already; the tables do not. `uv run python manage.py migrate` then
`uv run python manage.py ensure_demo_users` gives you the schema and the two demo logins.

**Running the API on the host** rather than in a container, for a faster edit loop:

```bash
docker compose start db redis    # Postgres on 5433, Redis on 6380
cd api
uv run python manage.py migrate
uv run python manage.py runserver 8000
```

and the worker, in a second shell:

```bash
cd api
uv run celery -A config worker --loglevel=info --pool=solo
```

Both read the same `.env`. On Windows keep `--pool=solo`: the default prefork pool does not
work under the platform's process model.

**Running the web app in dev**, with the API on 8000 already up:

```bash
cd web
npm install
npm run dev
```

`next dev` asks for port 3000 and quietly moves to 3001 if something else holds it — watch the
`- Local:` line it prints, that is the URL to open. Both are trusted by the API as long as
`CORS_ALLOWED_ORIGINS` in `.env` lists them, which it does by default. To pin the port instead:

```bash
npm run dev -- -p 3100
```

Signing in with a different port than the one listed in `CORS_ALLOWED_ORIGINS` looks like a
wrong password: the request is blocked at the browser, not rejected by the API. Add the origin
to `.env` and restart `runserver`.

Lint and format check:

```bash
cd api
uv run ruff check .
uv run ruff format --check .
```

The web app is checked by its compiler rather than by tests:

```bash
cd web
npm install
npm run typecheck     # tsc --noEmit
npm run build         # production build
```

Regenerate the typed client after changing the API (the API must be running):

```bash
cd web
npm run gen:api       # reads http://localhost:8000/api/schema/
```

## How an import runs

1. `POST /api/imports/` stores the file, creates an `ImportJob` row, queues a Celery task
   and returns `202` with the job.
2. The worker counts the data rows, then checks each one and writes a verdict to
   `ImportRow` (that is the per-row table the UI shows), keeping the job's counters
   current as it goes.
3. If too many rows failed, the job is marked `rejected` and the register is untouched.
   Otherwise the good rows are upserted into `Item` in batches of 1,000.
4. The web app polls `GET /api/imports/{id}/` once a second while the job is running.

A 20,000-row, 1.5 MB file imports in about 3 seconds on this machine.

## Layout

```
api/
  config/       settings, urls, celery app, pagination, health check
  accounts/     custom user model (email login, viewer/editor), JWT login, permissions
  inventory/    Item model, search + write API, item change history (ItemAudit)
  imports/      CSV contract and per-row validation, import pipeline, Celery task, job API
  tests/        pytest suite (models, parsing, pipeline, API, broker failure)
web/
  app/          (app) route group: items, imports, import detail; login
  components/   app shell, providers, small UI pieces
  lib/api/      schema.d.ts (generated) and the typed client built on it
docker-compose.yml
```

## Notes

Decisions, trade-offs and known gaps are in [NOTES.md](NOTES.md).
