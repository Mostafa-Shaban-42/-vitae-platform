# Vitae Platform

> A full-stack, multi-tenant healthcare and clinical operations platform combining modular backend services, transactional outbox processing, Redis caching, AI-assisted workflows, and a modern TypeScript/React frontend.

---

## Table of Contents

1. [Overview](#overview)
2. [Key Features](#key-features)
3. [Architecture & Directory Structure](#architecture--directory-structure)
4. [Tech Stack](#tech-stack)
5. [Prerequisites](#prerequisites)
6. [Getting Started (Running Locally or on a Teammate's Machine)](#getting-started-running-locally-or-on-a-teammates-machine)
   - [Option A: Docker Compose (Recommended)](#option-a-docker-compose-recommended)
   - [Option B: Manual Local Setup](#option-b-manual-local-setup)
7. [Database Migrations & Seeding](#database-migrations--seeding)
8. [Running Tests](#running-tests)
9. [Environment Configuration](#environment-configuration)
10. [Pre-Deployment Checklist](#pre-deployment-checklist)

---

## Overview

**Vita** is a full-stack clinical and healthcare management platform engineered for reliability, concurrency safety, and extensibility. It covers end-to-end clinical workflows—including appointment scheduling, waitlist automation, electronic medical records (EMR), billing, doctor discovery, real-time updates, audit logging, and an integrated AI assistant (`Vita Assistant`) with privacy redaction and consent controls.

---

## Key Features

- **Clinical & Operational Modules:**
  - **Appointments & Booking Engine:** Concurrency-safe slot generation, booking state machine, race-condition protection, and `.ics` calendar exports.
  - **Waitlist Management:** Automated waitlist engine and offer dispatching.
  - **EMR, Patients & Doctors:** Electronic medical records, patient profiles, specialty catalogs, and doctor discovery metadata.
  - **Billing & Analytics:** Clinical billing workflows and operational analytics endpoints.
- **Enterprise-Grade Backend Reliability:**
  - **Multi-Tenancy & RBAC:** Tenant isolation, role-based access control, permissions management, and Row-Level Security (RLS) audit trails.
  - **Transactional Outbox & Workers:** Reliable event publishing/relaying with background workers and scheduled tasks (email notifications, timeline updates).
  - **Caching & Resilience:** Redis-backed cache manager, invalidation rules, rate limiting, and circuit breaker protection.
- **AI-Assisted Workflows (`Vita AI`):**
  - Integrated AI service layer (`Gemini` provider support) with streaming responses, prompt management, PII redaction, user consent enforcement, and clinical insights.
- **Modern Frontend Experience:**
  - Responsive React + TypeScript interface styled with Tailwind CSS, featuring dedicated admin dashboards, login flows, and the `Vita Assistant` interface.

---

## Architecture & Directory Structure

```text
vitae-platform/
├── backend/
│   ├── app/
│   │   ├── ai/                 # AI service, Gemini provider, prompts, redaction, consent, streaming
│   │   ├── cache/              # Redis client, cache manager, circuit breaker, rate limiter
│   │   ├── core/               # Config, security, permissions, tenancy, middleware, error handling
│   │   ├── db/                 # SQLAlchemy models, enums, base classes, and session management
│   │   ├── modules/            # Domain modules (appointments, emr, patients, doctors, billing,
│   │   │                       #   identity, tenancy, waitlist, audit, analytics, realtime, ai_insights)
│   │   ├── outbox/             # Transactional outbox publisher, relay, repository, and handlers
│   │   ├── routers/            # Top-level API routers
│   │   ├── scripts/            # Admin creation, demo seeding, RBAC seeding, and dev run scripts
│   │   ├── specialties/        # Medical specialties endpoints
│   │   ├── workers/            # Background task broker, outbox workers, and scheduled jobs
│   │   └── main.py             # FastAPI application entry point
│   ├── docker/                 # Database initialization scripts
│   ├── migrations/             # Alembic migration environment and version scripts
│   ├── tests/                  # Unit, integration, and concurrency test suites
│   ├── .env.example            # Template for backend environment variables
│   ├── docker-compose.yml      # Multi-container orchestration
│   ├── Dockerfile              # Backend container image definition
│   ├── alembic.ini             # Alembic configuration
│   └── pyproject.toml          # Python dependencies and project metadata
├── frontend/
│   ├── public/                 # Static public assets
│   ├── src/
│   │   ├── pages/              # Application pages (AdminPage, LoginPage, etc.)
│   │   ├── services/           # API client (api.ts) and AI assistant service (vitaAssistant.ts)
│   │   ├── App.tsx             # Root React component
│   │   └── main.tsx            # Application bootstrap
│   ├── package.json            # Frontend dependencies and scripts
│   ├── tailwind.config.js      # Tailwind CSS configuration
│   └── vite.config.ts          # Vite build configuration
├── DIRECTORY_TREE.md           # Detailed repository file map
└── README.md                   # Project documentation
```

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend** | Python 3.10+, FastAPI, SQLAlchemy, Alembic, Pydantic |
| **Database & Cache** | PostgreSQL (with RLS guards), Redis |
| **Background Processing** | Transactional Outbox Pattern, Background Workers, Scheduled Tasks |
| **AI Integration** | Google Gemini Provider, Custom Prompt Pipeline, PII Redaction |
| **Frontend** | React, TypeScript, Vite, Tailwind CSS |
| **DevOps & Testing** | Docker, Docker Compose, Pytest (Unit, Integration & Concurrency Tests) |

---

## Prerequisites

Ensure the following tools are installed on your machine:

- **Git**
- **Docker & Docker Compose** (recommended for containerized setup)
- **Python 3.10+** & **Node.js 18+ / npm** (for running backend and frontend directly on the host)

---

## Getting Started (Running Locally or on a Teammate's Machine)

### Option A: Docker Compose (Recommended)

1. **Clone the repository:**
   ```bash
   git clone <YOUR_REPOSITORY_URL>
   cd vitae-platform
   ```

2. **Create the environment file:**
   ```bash
   cp backend/.env.example backend/.env
   ```
   Open `backend/.env` and configure your database credentials, secret keys, Redis URL, and AI provider API keys.

3. **Build and launch the backend stack:**
   ```bash
   cd backend
   docker compose up --build
   ```

4. **Start the frontend (in a separate terminal):**
   ```bash
   cd frontend
   npm install
   npm run dev
   ```

---

### Option B: Manual Local Setup

1. **Set up and run the Backend:**
   ```bash
   cd backend
   python -m venv .venv

   # Activate virtual environment:
   # Windows:
   .venv\Scripts\activate
   # macOS / Linux:
   source .venv/bin/activate

   pip install -e .
   cp .env.example .env
   ```
   Ensure PostgreSQL and Redis are running locally and configured in `backend/.env`, then apply migrations and start the development server:
   ```bash
   alembic upgrade head
   bash app/scripts/run_dev.sh
   ```

2. **Set up and run the Frontend:**
   ```bash
   cd frontend
   npm install
   npm run dev
   ```

---

## Database Migrations & Seeding

Run these commands inside `backend/` (with your virtual environment active or inside the backend container):

- **Apply all database migrations:**
  ```bash
  alembic upgrade head
  ```
- **Seed roles & permissions (RBAC):**
  ```bash
  python -m app.scripts.seed_rbac
  ```
- **Create a superadmin user:**
  ```bash
  python -m app.scripts.create_superadmin
  ```
- **Populate demo data (optional):**
  ```bash
  python -m app.scripts.seed_demo
  ```

---

## Running Tests

The backend includes unit, integration, and booking concurrency race-condition tests under `backend/tests/`.

```bash
cd backend
pytest
```

---

## Environment Configuration

Refer to `backend/.env.example` for all supported environment variables. Key groups include:

- **Application & Security:** App environment, secret keys, JWT/session settings, CORS origins.
- **Database & Redis:** PostgreSQL connection URL and Redis broker/cache URL.
- **AI Provider:** API key and model configuration for `Vita Assistant`.
- **Notifications / Outbox:** Email/SMTP settings for background delivery handlers.

---

## Pre-Deployment Checklist

- [ ] Never commit `backend/.env` or any real API/database credentials to Git.
- [ ] Run `alembic upgrade head` and `pytest` before pushing major changes.
- [ ] Remove unused design reference files or temporary images in `frontend/public/` before production builds.
