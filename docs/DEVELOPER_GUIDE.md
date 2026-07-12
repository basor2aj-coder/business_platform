# Developer Guide — Responsibilities & Practices

Companion to [ARCHITECTURE.md](./ARCHITECTURE.md). This document defines how we build, ship, and operate this codebase. It's written for a solo developer working with AI coding agents today, in a way that scales cleanly to a small team later.

## 1. Team model

Right now: one developer, using AI coding agents (e.g., Claude Code) for implementation support. That changes the usual division of labor:

- The developer is responsible for **architecture decisions, review, and judgment calls** — not necessarily for typing every line.
- AI-generated code is still the developer's responsibility. "The agent wrote it" is not a defense for a bug or a security issue in review or in an incident.
- Because there's no second engineer to catch mistakes in real time, **automated checks (tests, linting, CI) carry more weight than they would on a larger team** — they're the substitute for a second pair of eyes on every change.
- When the team grows, responsibilities split roughly as: backend/data (scheduling, billing, tenancy correctness), AI/prompt engineering (the `ai_assistant` module, cost/quality tuning), and frontend/UX (HTMX templates, mobile responsiveness). Until then, one person owns all of it, and this guide should make it possible for a new hire to onboard by reading it.

## 2. Environment setup

- **Local dev:** Docker Compose running Django, Postgres, and a local stand-in for the SQS broker (e.g., ElasticMQ) so the full async pipeline works without touching real AWS resources.
- **Secrets:** `.env.local` (git-ignored) for local dev, populated from a `.env.example` template that's committed and kept current. Never commit real API keys, even to a private repo.
- **Anthropic API key:** each developer uses their own key locally (or `ant auth login` for CLI-based work); production uses a dedicated key stored in AWS Secrets Manager, scoped to the production workspace.
- **Database:** local Postgres seeded via a management command with realistic-but-fake multi-tenant data (at least 2 businesses, so tenant-isolation bugs are visible in local dev, not just in tests).

## 3. Coding standards

- **Formatting/linting:** `ruff` (lint + format) and `mypy` for type checking, run in pre-commit hooks and CI. No manual style debates — the tool decides.
- **Django app structure:** one app per bounded concern (`accounts`, `scheduling`, `customers`, `billing`, `ai_assistant`, `notifications`, `core`). Don't let `core` become a dumping ground — if something belongs to a specific domain, put it there.
- **The AI boundary:** all Claude API calls go through `ai_assistant` — no `anthropic.Anthropic()` calls scattered in views or other apps' Celery tasks. This keeps model choice, prompt versions, and safety rules in one auditable place, and makes it possible to swap or version prompts without hunting through the codebase.
- **No premature abstraction:** don't build a generic "AI provider interface" until we actually have a second provider to support. Direct use of the Anthropic SDK inside `ai_assistant` is correct for now.
- **Commits:** small, reviewable commits with messages that explain *why*, not just *what* (the diff already shows what). This matters even solo — it's how you'll debug your own decisions in six months.
- **Follow the `claude-api` skill's guidance for any Claude API code** — model IDs, thinking/effort configuration, and tool-use patterns drift over time, and that skill is the source of truth, not memory.

## 4. Testing requirements

- **Unit + integration tests:** `pytest-django`. Every model, every view, every Celery task gets coverage — this is the safety net for a solo dev shipping without a second reviewer.
- **Tenant isolation tests are mandatory, not optional.** For every new tenant-scoped model or endpoint, add a test that creates two businesses, and asserts that Business A can never see or modify Business B's data — via the ORM, the API, and the admin UI. This is the single highest-value test category in a multi-tenant app; a leak here is a trust-destroying incident, not a bug.
- **AI feature testing:** mock the Anthropic API in unit tests (deterministic, fast, no cost). Separately, maintain a small set of "golden" prompts/transcripts per AI feature that are run against the real API periodically (not on every CI run) to catch prompt regressions when a model is upgraded — see the migration guidance in the `claude-api` skill before ever changing a model ID.
- **Coverage target:** aim for high coverage on `billing`, `scheduling`, and the tenancy-enforcing parts of `core` — this is where a bug costs a customer money or exposes their data. Coverage on presentational template logic matters less.

## 5. AI integration responsibilities

- **Human-in-the-loop is a hard rule, not a preference, for v1:** no AI-drafted quote, invoice, or customer-facing message is sent without an explicit human action, except the booking assistant's own conversational replies (which are themselves constrained by tools/guardrails, not free-form). If you're tempted to remove a review step to "make it faster," that's a product decision to raise explicitly, not a refactor.
- **Cost visibility:** every Claude API call logs token usage and latency, tagged with the tenant and feature. Before enabling a new AI feature for all customers, look at what it's actually costing per business, per month.
- **Model changes are deliberate:** don't bump a model version casually. Follow the migration checklist in the `claude-api` skill (breaking changes, prompt re-tuning, cost re-baselining) and test against the golden transcripts first.
- **Secrets:** the Anthropic API key is a production secret like any other — Secrets Manager only, rotated if ever exposed, never logged.
- **Prompt injection awareness:** customer-supplied text (chat messages, job notes) flows into prompts. Treat it as untrusted input — don't let customer text override system-level instructions or trigger tool calls it shouldn't be able to trigger. Use the mid-conversation system-message pattern (not string-concatenated "reminders" inside user content) wherever the model supports it, since it's not forgeable by user-supplied text the way a text block is.

## 6. Database & migrations discipline

- Migrations are reviewed like code, because they are code, and because a bad migration on a multi-tenant table affects every customer at once.
- Never edit a migration that's already been merged and applied anywhere (including staging) — write a new one.
- Every tenant-scoped table must have `business_id` indexed; every query path must be reachable only through the tenant-scoped manager (no raw `Model.objects.all()` on tenant data in application code — that's a code-review blocker).
- Destructive migrations (dropping a column/table) go through staging first, with a rollback plan written down before running in production.

## 7. Security responsibilities

- Dependency updates: run automated dependency scanning (e.g., `pip-audit` or GitHub Dependabot alerts) and don't let known-vulnerable packages sit unpatched.
- No secrets in git — enforced by a pre-commit secret-scanning hook, checked again in CI as a backstop.
- Least-privilege IAM: the app's ECS task role gets only the permissions it needs (S3 bucket, Secrets Manager secrets, SES send, SQS queue) — not broad AWS admin access.
- Audit logging: quote/invoice status changes, and any action a staff member takes on an AI-drafted item (approve/edit/reject), are recorded with who and when — this is both a security and a customer-trust requirement.
- Before onboarding the first real customer's data: confirm backups are running, confirm TLS is enforced everywhere, confirm SMS opt-out (STOP) actually works end-to-end.

## 8. Deployment process

- **Branching:** trunk-based with short-lived feature branches; `main` is always deployable.
- **CI (on every PR):** lint, type-check, full test suite, tenant-isolation tests.
- **CD:** merge to `main` → CI build → image pushed to ECR → automatic deploy to `staging` → manual promotion to `prod` after a quick smoke check. Don't auto-deploy straight to prod until there's enough test coverage and monitoring to trust it — get there deliberately, don't skip the staging step to move faster.
- **Migrations in deploy:** run as a separate step before the new app version receives traffic, not implicitly on container start.
- **Rollback:** keep the previous ECS task definition revision one click away; know the rollback command before you need it, not while an incident is happening.

## 9. On-call / incident response (even solo)

- **Alerts that must page someone (you):** 5xx spike, RDS storage/connection exhaustion, SQS queue depth growing unbounded (workers stuck or Claude API failing), backup job failure.
- **Runbook basics:** for each alert above, write down — before it happens — what the likely cause is and the first two things to check. A five-line runbook beats debugging from scratch during an incident.
- **Backup/DR drill:** actually restore a backup to a scratch environment at least once before the first paying customer signs up, and again periodically. An untested backup is not a backup.
- **Claude API outages/degradation:** AI features should fail gracefully — if the scheduling optimizer or booking assistant can't reach the API, the app falls back to manual scheduling/booking, not a broken page. Design this in from the start, not as an afterthought.

## 10. Documentation upkeep

- `ARCHITECTURE.md` is a living document — when a real architectural decision diverges from what's written there (new AWS service, new data model concept, model provider change), update it in the same PR, not "later."
- Keep a lightweight `CHANGELOG.md` once there are paying customers, so support conversations can reference "what changed and when."

## 11. Definition of done (per feature)

A feature is done when:
- [ ] Tests pass, including a tenant-isolation test if it touches tenant-scoped data.
- [ ] No secrets or tenant data leaked into logs.
- [ ] If it involves AI: human-review step is in place (unless explicitly exempted per §5), token/cost logging is wired up.
- [ ] Deployed to staging and manually verified.
- [ ] Architecture doc updated if the feature changed a documented decision.
