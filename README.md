# MicroFlex Commerce Platform (v1.0.0)

Full-stack commerce, customer portal, RBAC admin dashboard, AI assistant gateway, Bangladesh localization, membership & loyalty engine, phased BNPL/fintech ledger module, and production DevOps stack.

## Architecture Overview

- **Backend**: Python 3.12, FastAPI, SQLAlchemy 2.0 Async, Pydantic v2, PostgreSQL 16 (`pgvector`, `citext`, `pg_trgm`, `pgcrypto`), Alembic (8 linear migrations `0001`–`0008`), Redis 7.2, ARQ background worker.
- **Frontend**: Next.js 16 App Router (`output: "standalone"`), React 19, TypeScript, Tailwind CSS v4, shadcn/ui, Radix UI (Storefront, Customer Portal `/account/*`, Admin Portal `/admin/*`).
- **Infrastructure**: Multi-stage non-root Dockerfiles (`backend/Dockerfile`, `Dockerfile.frontend`), `docker-compose.yml` (dev), `docker-compose.prod.yml` (prod with isolated `internal_net`), Nginx reverse proxy, GitHub Actions CI/CD, and operational scripts.

## Quick Start (Local Development)

```bash
cp .env.example .env
bash scripts/generate-secrets.sh
docker compose up -d
cd backend && pip install -e ".[dev]" && alembic upgrade head && python -m app.db.seed_rbac
uvicorn app.main:app --reload
```

In a second terminal:
```bash
npm install && npm run dev
```

## Production Deployment

See [docs/PRODUCTION_DEPLOYMENT_RUNBOOK.md](docs/PRODUCTION_DEPLOYMENT_RUNBOOK.md) for the complete preflight, migration, backup, smoke-test, and rollback procedure.

## Verification Suites

Run all offline verification & security regression tests (zero external services required):
```bash
python3 -m unittest \
  backend/tests/verify_phase05_06_offline.py \
  backend/tests/verify_phase07_offline.py \
  backend/tests/verify_phase08_offline.py \
  backend/tests/verify_phase09_qa_security.py \
  backend/tests/verify_phase10_deployment_offline.py \
  backend/tests/verify_phase11_offline.py -v
```

## Documentation Index

- [Database Schema Inventory](docs/DATABASE_SCHEMA_INVENTORY.md)
- [Migration Workflow](docs/MIGRATION_WORKFLOW.md)
- [ChatterMate.ai Integration](docs/CHATTERMATE_INTEGRATION.md)
- [MicroFlex Business Guide](docs/MICROFLEX_BUSINESS_GUIDE.md)
- [MicroFlex Layer B Extensions](docs/MICROFLEX_EXTENSIONS.md)
- [BNPL Compliance & Phased Rollout](docs/BNPL_COMPLIANCE_AND_ROLLOUT.md)
- [Production Deployment Runbook](docs/PRODUCTION_DEPLOYMENT_RUNBOOK.md)
