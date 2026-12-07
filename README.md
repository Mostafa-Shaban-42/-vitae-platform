# VITAE Health Platform

VITAE is a FastAPI and React platform for clinic scheduling, patient records, and staff workflows.

## Local Development

1. Copy `backend/.env.example` to `backend/.env` and replace every `replace-with-*` value with a unique secret. The PostgreSQL and Redis URL credentials must match their corresponding service passwords.
2. Set `VITAE_ADMIN_EMAIL` and `VITAE_ADMIN_PASSWORD` in `backend/.env` before creating the first local administrator.
3. From `backend/`, start the services with `docker compose up -d --build`. The API container runs Alembic migrations and synchronizes RBAC on startup.
4. Create the initial administrator with `cd backend && .venv/bin/python -m app.scripts.create_superadmin`.
5. Set `VITAE_PUBLIC_ORGANIZATION_ID` to the clinic organization UUID to enable public doctor, branch, and availability reads.
6. Copy `frontend/.env.example` to `frontend/.env.local`, then run `cd frontend && npm ci && npm run dev`.

The portal workflow is staff-authenticated: configure a real doctor and weekly schedule, register the patient, then book an available slot. Doctor sign-in is disabled until a separate authorized account is provisioned.

This repository includes local-development settings only. A production deployment still requires organization-approved privacy and terms text, real clinic data, production secrets, a least-privilege database role, and deployment-specific HTTPS/CORS configuration.