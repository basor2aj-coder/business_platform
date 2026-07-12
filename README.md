# Business Platform

AI-augmented scheduling SaaS for small home-service businesses (HVAC, window tinting, and similar trades).

Status: **initial scaffold in place.** Core Django apps (accounts, customers, scheduling, billing, ai_assistant, notifications), tenant isolation, settings, Docker Compose stack, and initial migrations exist and are verified working. Not yet deployed; AI features are stubbed pending integration work.

## Documentation

- [Architecture](docs/ARCHITECTURE.md) — system design, tech stack, AI feature architecture, AWS deployment topology.
- [Developer Guide](docs/DEVELOPER_GUIDE.md) — developer responsibilities, coding standards, testing, security, deployment, and on-call practices.
- [User Guide](docs/USER_GUIDE.md) — how a customer business uses the platform day-to-day.

## Local development

```
cp .env.example .env
docker compose up -d db elasticmq
docker compose run --rm web python manage.py migrate
docker compose up web
```
