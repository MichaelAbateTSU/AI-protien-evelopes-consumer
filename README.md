# AI Protein Envelopes Consumer

A skincare recommendation service for US adults. Customers share their preferences and budget and get three products or fewer, with the reason for each pick. The longer-term question is whether protein-based microcapsules ("protein envelopes") are worth building a product around. The software helps answer that before you spend money on one.

"Protein envelope" here means a cosmetic microcapsule with a protein shell. It has nothing to do with viruses.

## Status

The software MVP works. It is **not ready for real customers**: the included products are fictional, the legal pages are drafts, and no scientific claim has been reviewed. See the [launch checklist](docs/launch-checklist.md).

## Run it

With Docker:

```bash
docker compose up --build
```

Open http://localhost:3000. The admin area is at http://localhost:3000/admin and the local key is `local-operator-key`. Emails appear in `docker compose logs worker`.

Without Docker, you need [uv](https://docs.astral.sh/uv/) and Node 24:

```bash
cd apps/api
uv sync
export ADMIN_API_KEY=local-operator-key
uv run alembic upgrade head && uv run python -m app.seed
uv run uvicorn app.main:app --reload

# In a second terminal
cd apps/web
npm ci && npm run dev
```

## What it does

| Area | Behavior |
|---|---|
| Recommendations | Fixed rules remove unsuitable products, then a weighted score ranks the rest. The scoring code never sees commission |
| AI summaries | Optional. AI describes the chosen products and cannot change them. Text that does not match the facts is replaced |
| Research | Searches PubMed and stores results as unreviewed evidence |
| Claims | Need acceptable wording, an accepted source and a named reviewer |
| Marketing | Drafts copy and flags risky wording. Never publishes |
| Insights | Shows unmet demand and stop-or-continue rules. Hides groups smaller than five |
| Retention | Schedules opt-in follow-up email. Reaction reports always go to a person |
| Commerce | Affiliate links, Stripe checkout, recurring deliveries, batch tracking and recalls |
| Privacy | No account needed. Download, deletion and automatic expiry |

AI, payments, email and accounts are off until you [configure them](docs/deployment.md).

## Where things are

```
apps/api/app/services   Business rules, one file per area
apps/api/app/routers    Public and admin endpoints
apps/api/app/worker.py  Scheduled email and data expiry
apps/web                Website and admin area
data                    Ingredients, demo catalog, proposed claims, test cases
docs                    Launch checklist, deployment, catalog format
```

It is one API and one website instead of the many services in the original plan, because the plan also calls for a modular monolith.

## Test it

```bash
cd apps/api
uv run ruff check . && uv run pytest
uv run python -m app.evaluation   # 100 synthetic customers, claims and AI-output cases

cd apps/web
npm run typecheck && npm run lint
npx playwright install chromium && npm run test:e2e
```

CI runs the same checks against PostgreSQL and Stripe's mock server.
