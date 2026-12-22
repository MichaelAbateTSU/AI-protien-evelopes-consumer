# Deployment

You need four parts: PostgreSQL, the API, one worker, and the website. The API and worker use the same image (`apps/api/Dockerfile`, built from the repository root). The website runs on Vercel (root directory `apps/web`) or from `apps/web/Dockerfile`.

## Steps

1. Create a PostgreSQL database.
2. Set the variables below on the API and the worker.
3. On every release, before starting the new version, run `alembic upgrade head && python -m app.seed`. In production, seeding adds only ingredient names and unreviewed claim proposals.
4. Start the API with the image's default command, and one worker with `python -m app.worker`.
5. Set `API_URL` on the website and deploy it.
6. Import your catalog, then run the quality checks under **Admin > Overview**.

## Required in production

The API will not start if these are missing or unsafe.

| Variable | Value |
|---|---|
| `ENVIRONMENT` | `production` |
| `DATABASE_URL` | PostgreSQL connection string |
| `WEB_BASE_URL` | Public https address of the website |
| `ADMIN_API_KEY` | 32+ random characters: `openssl rand -hex 32` |
| `TRUSTED_PROXY_HOPS` | See below |

`TRUSTED_PROXY_HOPS` tells the rate limiter which `X-Forwarded-For` entry is the visitor. Count the proxies that add an entry between the visitor and the API. An edge proxy that overwrites the header counts as one. The website passes the header on without adding to it, so it does not count. If the API can also be reached directly, a caller can fake this value, so keep the API private or add a rate limit at your edge.

## Optional services

Each feature stays off, and the site says so, until it is configured.

**Stripe.** Set `STRIPE_SECRET_KEY` and `STRIPE_WEBHOOK_SECRET`. Point a webhook at `https://your-site/api/v1/webhooks/stripe` with these events:

- `checkout.session.completed`, `checkout.session.async_payment_succeeded`, `checkout.session.async_payment_failed`, `checkout.session.expired`
- `invoice.paid`, `invoice.upcoming`
- `customer.subscription.updated`, `customer.subscription.deleted`
- `charge.refunded`

Test with a test-mode key first, including one recurring order, a skip and a refund. Automated tests cover the request formats, not Stripe's live behavior.

Stripe does not link a refund on a recurring delivery to our order, so record those by hand under **Admin > Orders**.

**Email.** Set `SMTP_HOST`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `EMAIL_FROM` and `BUSINESS_POSTAL_ADDRESS`. The server must support STARTTLS. Until this is set, production email waits in the queue.

**Accounts.** Set `SUPABASE_URL` on the API (plus `SUPABASE_JWT_SECRET` if the project uses a shared secret). Set `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_ANON_KEY` when *building* the website. Add `https://your-site/account` to the allowed redirect URLs.

**AI text.** Set `LLM_API_KEY`, `LLM_MODEL`, and `LLM_BASE_URL` if you do not use OpenAI. Set the two price variables to track cost. By default, half of visitors get AI summaries and half get the standard one, so you can compare ratings under **Admin > Insights**.

**Sentry.** Set `SENTRY_DSN`. Request bodies, local variables and personal data are not sent.

## Operating notes

- The rate limiter counts per process. Add an edge limit if you run several.
- The worker deletes unsaved assessments after 365 days (`ANONYMOUS_RETENTION_DAYS`).
- If the worker stops while sending, that message stays in `sending` and is not repeated.
- Everyone who signs in to `/admin` shares one key. Rotate it if someone leaves. API calls can instead use a Supabase account with `app_metadata.role` set to `admin`.
- Turn on database backups and test a restore.
