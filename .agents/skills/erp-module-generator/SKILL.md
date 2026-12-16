---
name: erp-module-generator
description: Generate standard FastAPI 6-file module structure for ImportFlow ERP following AGENTS.md guidelines.
---

# ERP Module Generator Skill

Use this skill when scaffolding a new business module in ImportFlow ERP.

## Module Structure

Every module under `modules/<module_name>/` MUST contain:

1. `model.py` - SQLAlchemy models, foreign keys, constraints, indexes.
2. `schemas.py` - Pydantic request & response schemas.
3. `repository.py` - Database CRUD operations and queries (No business logic).
4. `service.py` - Business logic, transactions, workflow orchestration.
5. `validators.py` - Business validation, duplicate checks, stage rules.
6. `router.py` - FastAPI endpoints (No direct database or complex business logic).

## Guidelines
- Always use explicit Python type hints.
- Never hardcode dynamic tax/duty rates.
- Maintain soft-delete support (`is_active`, `deleted_at`).
- Single-language storage (Tier 2 English Constants): Always use English for all status codes, stage identifiers, enum values, and system constants stored in DB / returned by API (e.g. `PENDING`, `CUSTOMS_RELEASE`). Never store localized Arabic strings in DB columns. Localized representation is strictly the responsibility of the frontend UI layer.
- Protect each route with `Depends(require_permission("<module>.<action>"))` and verify the code
  in `modules/auth/seed_rbac.py`. Derive the actor from the authenticated user.
- Follow `.claude/rules/backend.md` for migrations, legacy responses and service transactions.
  Check protected paths before editing shared registrations.
- Test the service, validators and route permissions on an isolated database per `AI_WORKFLOW.md`.
