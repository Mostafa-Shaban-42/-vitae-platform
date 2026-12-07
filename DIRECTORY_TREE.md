# VITAE — Directory Tree
`[1]` = delivered in Step 1 · `[2]` = Step 2 (Redis cache, booking engine, outbox worker, AI layer) · `[3+]` = later steps

## /backend  (FastAPI modular monolith, Python 3.12)
```
backend/
├── pyproject.toml                          [1]
├── alembic.ini                             [1]
├── .env.example                            [2]
├── Dockerfile / docker-compose.yml         [2]   (api, worker, relay, postgres:16, redis:7)
├── migrations/
│   ├── env.py                              [1]   async, compare_type, `alembic check` friendly
│   ├── script.py.mako                      [1]
│   └── versions/
│       ├── 0001_initial_schema.py          [1]   41 tables, EXCLUDE no-overlap, partial/expression indexes
│       └── 0002_db_guards.py               [1]   append-only triggers, audit hash chain, tenant RLS
├── app/
│   ├── main.py                             [2]   app factory, lifespan, routers
│   ├── schemas.py                          [1]   Pydantic v2 contracts (shared)
│   ├── core/
│   │   ├── config.py                       [1]
│   │   ├── permissions.py                  [1]   permission catalogue, role matrix, sync_rbac()
│   │   ├── security.py                     [2]   argon2, JWT, refresh-rotation, field encryption
│   │   ├── tenancy.py                      [2]   request org context + `SET LOCAL app.current_org_id`
│   │   ├── deps.py                         [2]   auth / RBAC / idempotency dependencies
│   │   ├── errors.py, logging.py, middleware.py   [2]
│   │   └── telemetry.py                    [3]
│   ├── db/
│   │   ├── base.py                         [1]
│   │   ├── enums.py                        [1]
│   │   ├── models.py                       [1]
│   │   └── session.py                      [2]   async engine/session, unit-of-work
│   ├── cache/                              [2]
│   │   ├── redis_client.py, keys.py
│   │   ├── manager.py                      (multi-layer: L1 in-proc TTL → L2 Redis, singleflight)
│   │   ├── invalidation.py                 (event-driven: booking/schedule mutations)
│   │   ├── rate_limiter.py                 (sliding-window, Lua)
│   │   └── circuit_breaker.py
│   ├── outbox/                             [2]
│   │   ├── repository.py, publisher.py     (enqueue inside business txn)
│   │   ├── relay.py                        (SKIP LOCKED poller → broker)
│   │   └── handlers/ (email.py, timeline.py, waitlist.py, cache.py, ai.py)
│   ├── workers/                            [2]
│   │   ├── broker.py (Dramatiq+Redis), outbox_tasks.py, ai_tasks.py,
│   │   └── scheduled.py                    (hold expiry, offer expiry, metrics rollup, idempotency GC)
│   ├── ai/                                 [2]
│   │   ├── provider.py (protocol), gemini_provider.py
│   │   ├── service.py                      (consent gate → redact → hash-cache → breaker → call → validate → log)
│   │   ├── redaction.py, prompts/, consent.py, streaming.py (SSE)
│   ├── modules/
│   │   ├── identity/      (router, service, repository)        [2]
│   │   ├── tenancy/       (orgs, branches, specialties)         [2]
│   │   ├── doctors/       (profiles, schedules, exceptions)     [2]
│   │   ├── patients/      (registry, consent)                   [2]
│   │   ├── appointments/
│   │   │   ├── state_machine.py            [1]
│   │   │   ├── slots.py, booking_engine.py [2]   (SELECT … FOR UPDATE, idempotency, holds)
│   │   │   ├── router.py, service.py, repository.py [2]
│   │   │   └── ics.py                      [2]   (icalendar invites)
│   │   ├── waitlist/      (engine, offers)                      [2]
│   │   ├── emr/           (visits, allergies, labs, rx, documents, timeline)  [3]
│   │   ├── billing/       (invoices, payments, refunds, reports)              [3]
│   │   ├── audit/         (writer, verifier, router)                          [2]
│   │   ├── ai_insights/   (review queue, ops intelligence)                    [3]
│   │   └── realtime/      (SSE/WebSocket clinic feed)                         [3]
│   └── scripts/ (seed_rbac.py, create_superadmin.py)           [2]
└── tests/
    ├── conftest.py (testcontainers PG16 + Redis)               [2]
    ├── unit/ (state_machine, schemas, redaction, breaker)      [2]
    ├── integration/ (rls, audit_chain, append_only, outbox)    [2]
    └── concurrency/ (100× parallel booking of one slot ⇒ exactly 1 winner, idempotent replay)  [2]
```

## /frontend  (Next.js App Router + TypeScript)
```
frontend/
├── package.json, tsconfig.json, next.config.ts, tailwind.config.ts, postcss.config.mjs
├── components.json                          (shadcn/ui)
├── playwright.config.ts, vitest.config.ts
├── public/ (fonts/, lottie/, images/)
└── src/
    ├── app/
    │   ├── [locale]/                        (en | ar, RTL aware)
    │   │   ├── layout.tsx                   (fonts: Cormorant Garamond/Amiri + Plus Jakarta/IBM Plex Arabic)
    │   │   ├── page.tsx                     (landing: hero helix+lilies, feature cards, editorial split)
    │   │   ├── (auth)/login, register, verify
    │   │   ├── (patient)/book, appointments, records, billing, consent, assistant
    │   │   ├── (clinic)/dashboard, calendar, queue, patients/[id], waitlist, billing, reports
    │   │   ├── (doctor)/today, consultation/[id], ai-review
    │   │   └── (admin)/organization, branches, staff, roles, audit, ai-governance
    │   └── api/ (auth cookie bridge, SSE proxy)
    ├── components/
    │   ├── ui/                              (shadcn primitives, VITAE-themed)
    │   ├── hero/ (HelixCanvas, LilyLayers, ParallaxScene, FeatureCards, EditorialSplit)
    │   ├── booking/ (SlotPicker, DoctorCard, WaitlistDialog, StatusStepper)
    │   ├── emr/ (Timeline, AllergyList, LabTable, VisitNoteEditor, AIDraftReviewPanel)
    │   ├── billing/, charts/ (forecast bands vs historical), layout/
    ├── lib/ (api-client.ts, sse.ts, zod-schemas.ts, rbac.ts, i18n.ts, idempotency.ts)
    ├── hooks/ (use-appointments.ts, use-slots.ts, use-clinic-stream.ts, use-ai-review.ts)
    ├── styles/ (globals.css, tokens.css)
    └── tests/ (unit/, e2e/)
```
