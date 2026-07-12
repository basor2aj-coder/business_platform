# Architecture — Business Platform

Status: **Initial scaffold implemented**, matching the design below (multi-tenant models, DRF, Celery, Docker Compose dev stack verified working end-to-end). AI features, AWS deployment, and third-party integrations (Stripe/Twilio/SES) are not yet built.

## 1. Product summary

A multi-tenant SaaS scheduling platform for small home-service businesses (HVAC, window tinting, and similar trades). Each business ("tenant") manages jobs, technicians, customers, quotes, and invoices, and gets AI features that save them time and help them win more work:

1. **AI scheduling/dispatch assistant** — suggests optimal appointment slots and technician routing.
2. **AI customer-facing booking assistant** — lets prospects and customers book, reschedule, or ask questions by web chat or SMS, 24/7, without calling the office.
3. **AI marketing & lead follow-up** — automated review requests and re-engagement messages after jobs complete.
4. **AI office-admin assistant** — drafts quotes, invoices, and job summaries from short notes.

Goal: real, recurring revenue from paying small-business customers, starting with one or two design-partner shops. "Enterprise-grade" here means: multi-tenant data isolation, auditability, backups/DR, secure secrets handling, and a deployment pipeline we trust — not unnecessary complexity for a one-shop MVP.

## 2. Non-goals (for now)

- No native mobile app at launch (the web app must be mobile-responsive; a technician-facing PWA is a fast-follow, not a v1 requirement).
- No support for enterprise field-service customers with hundreds of technicians — the data model should not *preclude* that later, but we are not optimizing for it now.
- No in-house SMS/telephony infrastructure — use a provider (Twilio).
- No payment processing of our own — use Stripe; we never store card data.

## 3. Tech stack

| Layer | Choice | Why |
|---|---|---|
| Language / backend framework | Python 3.12, Django 5 + Django REST Framework | Batteries-included (auth, admin, ORM, migrations) — fastest path to a correct, secure, multi-tenant CRUD app for a solo/small team. DRF gives us a real API for free, which we'll want later for a mobile app. |
| Frontend | Django templates + HTMX + Alpine.js + Tailwind CSS, FullCalendar.js for the schedule view | One codebase, one language, no separate SPA build/deploy pipeline to maintain. HTMX gives a modern, responsive feel without hand-rolling a JS framework. Revisit a dedicated React/Next.js frontend only if/when we have frontend-focused engineers and UI complexity that outgrows this. |
| Database | PostgreSQL 16 (Amazon RDS) | Relational integrity for scheduling/billing data; JSONB where flexible schema is genuinely useful (e.g., AI conversation transcripts). |
| Background jobs / scheduling | Celery, broker = Amazon SQS, results = Postgres (`django-celery-results`), periodic tasks = Celery Beat | Handles AI calls, reminder sends, and follow-up campaigns without blocking web requests. SQS as broker avoids running and patching a Redis cluster. |
| AI | Anthropic Claude API (official Python SDK) | See §7. |
| File storage | Amazon S3 | Photos, signed quotes/invoices (PDF), uploaded documents. |
| Email | Amazon SES | Quote/invoice delivery, notifications. |
| SMS / two-way texting | Twilio | AWS's SMS offering is not well suited to two-way conversational messaging; Twilio is the standard choice here and is what the AI booking assistant talks through. |
| Payments | Stripe (Checkout + Connect or direct, TBD per business model) | Keeps us out of PCI-DSS card-data scope entirely. |
| Hosting | AWS: ECS Fargate (web + worker services), Application Load Balancer, RDS Postgres, S3, SQS, Secrets Manager, CloudWatch | See §8. Chosen because the team's existing AWS experience outweighs the marginal cost/complexity savings of a generic PaaS, and it avoids a future re-platforming migration. |
| IaC | Terraform | Reproducible environments, code-reviewable infra changes. |
| CI/CD | GitHub Actions → Amazon ECR → ECS | |
| Error tracking | Sentry | |

## 4. High-level architecture

```
                                   ┌─────────────────────────┐
                                   │        Customers         │
                                   │  (web browser / SMS)      │
                                   └────────────┬─────────────┘
                                                │
                     ┌──────────────────────────┼──────────────────────────┐
                     │                          │                          │
              HTTPS (ALB)                Twilio webhook               Stripe webhook
                     │                          │                          │
                     ▼                          ▼                          ▼
              ┌───────────────────────────────────────────────────────────────┐
              │                    Django + DRF (ECS Fargate)                  │
              │  ─ tenant-aware auth & permissions                             │
              │  ─ scheduling, customers, quotes/invoices, admin UI (HTMX)     │
              │  ─ REST API (for future mobile app / integrations)             │
              │  ─ AI service boundary (ai_assistant app) — never calls        │
              │    Claude directly from a request path for anything slow;     │
              │    synchronous calls only for latency-tolerant, bounded work   │
              └───────────────┬─────────────────────────────┬────────────────┘
                              │                              │
                     enqueue jobs (SQS)                 read/write
                              │                              │
                              ▼                              ▼
              ┌───────────────────────────────┐   ┌───────────────────────┐
              │   Celery workers (ECS Fargate) │   │  RDS PostgreSQL (Multi │
              │  ─ AI scheduling optimizer     │   │  -AZ) — tenant-scoped  │
              │  ─ AI chat/booking turns       │◄──┤  data, row-level       │
              │  ─ AI admin-assistant drafting │   │  tenant isolation      │
              │  ─ AI review/follow-up sender  │   └───────────────────────┘
              │  ─ reminder & notification jobs│
              └───────────────┬────────────────┘
                              │
                              ▼
              ┌───────────────────────────────┐
              │      Anthropic Claude API       │
              │  (tool use for scheduling data, │
              │   quote data, customer history) │
              └───────────────────────────────┘

              Supporting: S3 (files), SES (email), Secrets Manager (API keys),
              CloudWatch (logs/metrics/alarms), Sentry (errors)
```

## 5. Multi-tenancy

Single database, shared schema, **row-level tenancy**: every tenant-owned table carries a `business_id` foreign key, and a request-scoped middleware/manager enforces `business_id = current_tenant` on every query (via a custom Django manager, not developer discipline alone — see the developer guide's "tenant leakage" testing requirement).

Why shared schema over schema-per-tenant: far simpler migrations, backups, and operational tooling for a solo developer; scales comfortably into the hundreds of tenants. If a future customer requires strict physical data isolation (e.g., a compliance-driven enterprise account), we can migrate that one tenant to a dedicated database without redesigning the app — the tenancy boundary is already explicit in the data model.

### Core entities

- **Business** (tenant) — company profile, service area, business hours, branding, Stripe account.
- **Staff** — users belonging to a Business (owner, dispatcher, technician roles).
- **Customer** — a Business's client; contact info, service address(es), communication preferences (SMS opt-in is tracked explicitly for TCPA compliance).
- **Job / Appointment** — scheduled work: service type, address, assigned technician(s), time window, status.
- **Quote** — line items, price, status (draft/sent/accepted), optionally AI-drafted with an `ai_generated` + `reviewed_by` audit trail.
- **Invoice** — generated from an accepted quote or completed job; payment status via Stripe.
- **Conversation** — a chat/SMS thread (customer ⇄ AI assistant ⇄ optionally a human staff member who can take over), stored with full message history for audit and for improving prompts.
- **FollowUpCampaign** — review requests / re-engagement sends tied to job completion.

## 6. AI feature architecture

All AI features go through one internal module (`ai_assistant`) so prompts, tool definitions, model choice, and safety rules live in one place rather than being scattered through views and tasks.

| Feature | Trigger | Runs where | Notes |
|---|---|---|---|
| Scheduling optimizer | Dispatcher requests suggestions, or nightly re-optimization job | Celery task | Given open jobs + technician locations/skills/availability, returns ranked slot suggestions via Claude tool use. A human always confirms before anything is booked. |
| Customer booking assistant | Inbound web chat message or SMS | Celery task, triggered from the Twilio/chat webhook | Tools: `check_availability`, `create_appointment_hold`, `get_service_pricing`, `escalate_to_human`. Never auto-confirms a booking that touches payment or unusual pricing without a rule-based guardrail; escalates ambiguous requests to a staff member. |
| Admin assistant | Staff clicks "draft quote/invoice from notes" or "summarize this job" | Synchronous call *or* Celery task depending on expected latency | Drafts only — a human must review and send. This is a hard rule for v1: no AI-generated customer-facing quote or invoice goes out without a human click. |
| Marketing / follow-up | Celery Beat schedule, keyed off job-completion events | Celery task | Drafts a review-request or re-engagement message per completed job; batched, so the Batches API is a good fit for cost if volume grows. Respects SMS/email opt-out status — this is enforced in code, not left to the model. |

**Model selection:** default to `claude-opus-4-8` for anything where quality matters and volume is moderate (admin assistant, scheduling optimization). For the customer-facing chat assistant, start on Opus 4.8 for correctness while we tune prompts, and revisit `claude-sonnet-5` (roughly 40% of Opus's per-token cost, lower latency) once we have real conversation volume and can measure whether Sonnet-tier quality is sufficient for that specific job. This is a deliberate cost/quality tradeoff to make with data, not a default to assume.

**Guardrails common to every AI feature:**
- Every AI-initiated action that costs the customer money, sends an external message, or modifies a schedule is either (a) reviewed by a human before it takes effect, or (b) constrained by a non-AI rule engine (e.g., "never book outside business hours" is a code check, not a prompt instruction).
- All model inputs/outputs relevant to a business decision are logged (conversation table, quote audit trail) for debugging and dispute resolution.
- API keys live in AWS Secrets Manager, never in code or environment files committed to the repo.
- Cost is tracked per-tenant (token usage attached to the business record) so we can see unit economics per customer before pricing plans are finalized.

## 7. Security & compliance

- **Auth:** Django's built-in auth + `django-allauth` or similar for staff login; separate, more restricted flow for customers interacting via booking links (no password required — magic link / SMS code).
- **Secrets:** AWS Secrets Manager, injected as environment variables at container start. Nothing sensitive in git, ever (enforced by pre-commit secret scanning — see developer guide).
- **Transport & at-rest encryption:** TLS everywhere (ALB terminates TLS via ACM); RDS and S3 encrypted at rest by default.
- **PII:** customer names, addresses, phone numbers are PII. Minimize what's sent to the Claude API (structured job/customer context only, not raw unrelated data); document data flows for a future privacy policy / DPA.
- **SMS/email compliance:** explicit opt-in tracking per customer, opt-out handling (STOP keyword) enforced in code before any send — not a "nice to have," this is a legal requirement (TCPA/CAN-SPAM).
- **Tenant isolation:** enforced at the ORM layer (custom manager scoping every query to the authenticated business), plus an automated test suite that specifically tries to leak data across tenants (see developer guide).
- **Backups/DR:** RDS automated backups + point-in-time recovery enabled from day one; documented restore drill before onboarding the first paying customer.

## 8. AWS deployment topology

- **Compute:** ECS Fargate — one service for the Django web app (behind an Application Load Balancer, autoscaled on CPU/requests), one service for Celery workers, plus a scheduled Celery Beat task. No EC2 instances to patch.
- **Images:** built in CI, pushed to Amazon ECR, deployed via ECS rolling deployment.
- **Database:** RDS PostgreSQL, Multi-AZ once there's a paying customer (single-AZ is fine pre-revenue to control cost).
- **Networking:** app and DB in private subnets; ALB in public subnets; NAT gateway for outbound (Claude API, Twilio, Stripe, SES calls from private subnets).
- **Environments:** `dev` (local Docker Compose), `staging` (mirrors prod, used for QA and demoing to design-partner customers), `prod`.
- **Secrets/config:** Secrets Manager + Systems Manager Parameter Store, distinct per environment.
- **Cost note:** this topology is intentionally low-ops rather than lowest-cost. At near-zero traffic it costs more than a pure PaaS (Render/Railway); the tradeoff is zero future migration risk and use of AWS skills the team already has. Revisit only if cost becomes a real constraint, not preemptively.

## 9. Observability

- **Logs:** application logs to CloudWatch Logs (structured JSON logging from Django).
- **Errors:** Sentry, wired into both the Django app and Celery workers, with tenant/business ID attached to every event for triage.
- **Metrics/alarms:** CloudWatch alarms on: 5xx rate, ECS service health, RDS CPU/storage/connections, SQS queue depth (a growing queue means Celery workers are falling behind), Claude API error rate.
- **AI-specific observability:** log token usage and latency per AI call, tagged by feature and tenant, so we can see cost and quality trends over time.

## 10. Scaling path

This architecture is sized for "first handful of paying customers," not for scale problems we don't have yet. When/if they show up:

- **More traffic:** ECS services already autoscale; RDS can move to a larger instance class or read replicas.
- **More AI volume:** the Batches API cuts cost ~50% for non-latency-sensitive work (follow-up drafting); prompt caching cuts cost for repeated context (e.g., a business's service catalog reused across many quote-drafting calls).
- **Stricter tenant isolation for one enterprise customer:** migrate that tenant to a dedicated RDS instance/schema; the app's tenancy boundary already supports this without a rewrite.
- **Mobile app:** DRF API already exists for the web frontend's data needs; extending it for a technician mobile app is additive, not a redesign.

## 11. Open questions for review

- Payment model: Stripe Checkout (simplest) vs. Stripe Connect (if we ever take a cut of customer payments) — decide before billing/invoicing is built.
- SMS provider contract and A2P 10DLC registration (required by carriers for business SMS) — has lead time, should be started early if SMS booking is in the v1 scope.
- Whether the technician-facing experience needs a lightweight PWA at launch or can wait — affects frontend scope.
