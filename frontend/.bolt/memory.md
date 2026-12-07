# Project memory

## Product intent & audience

- **Vitae Health Platform**: luxury medical brand site + clinical staff portal (Vite + React).
- Two audiences: prospective patients (public site, booking, waitlist) and clinicians/staff (portal: schedule, patients, EMR visits, audit, AI insights).
- Backed by a real clinical API (appointments, doctors, branches, patients, schedules, waitlist, consents, payments, EMR sign visits, AI insights, audit chain) with bearer auth; Demo Mode fallback when API unavailable.

## Brand personality & voice

- Calm European luxury medical aesthetic: warm, humane, "science for a more human tomorrow" — not clinical/cold.
- Voice: reassuring, editorial, personal (e.g., confirmations feel caring, not transactional).
- Bilingual EN/AR with mirrored RTL layouts and accessible language switching (Arabic names exist in API schemas, e.g. specialty `name_ar`).

## Visual design & UX direction

- Palette: forest green, emerald, ivory, cream, champagne, charcoal; warm botanical/architectural imagery — avoid cold hospital stock photos.
- Typography: elegant serif headlines, refined body text, generous whitespace, controlled line breaks; hairline borders, frosted glass surfaces.
- Motion: GSAP, restrained "luxury-paced" — hero text reveals, curtain image reveals, parallax, metric counting, staged cards, sticky nav transparent→frosted. Respect reduced-motion.
- Shared system: nav + language switcher + footer, buttons, cards, image frames, mobile drawer.
- Accessibility: keyboard, focus, contrast, screen reader support, touch-friendly targets.
- Guided multi-step booking wizard (branch → specialty → doctor → date → slot matrix → visit type → details) with friendly validation; calm slot matrix.
- Consistent loading / empty / error / offline-demo / success states across public and portal.
- Portal: split-screen login, Today's schedule with status transitions, waitlist queue, patient detail w/ consent + visit notes + AI generate/review, audit chain view.

## Decisions, constraints & rationale

- Stick to stack in `.bolt/prompt` (JSX, Tailwind, lucide-react, `@/` alias); GSAP for motion; no extra UI/icon packages unless needed.
- Live clinical API is primary data source; Demo Mode only when service unavailable — keep demo data clearly marked.
- Never show invented specialist/clinic data; only live API or approved demo content. Brand metrics use editable placeholders, not invented claims.
- Data access protection is server-enforced (bearer auth), not visual-only.
- API conventions: UUID ids, ISO date-times, enums in UPPER_SNAKE (AppointmentStatus, VisitType: IN_PERSON/TELEMEDICINE/FOLLOW_UP, PaymentMethod, WaitlistStatus, Gender, ScheduleExceptionKind, AIInsightKind/AIReviewStatus, ConsentType); slot defaults 20 min, buffer 0; consent policy_version default "2026.1"; visit signing requires chief_complaint, assessment, plan.
- Prevent duplicate booking submissions; careful retry logic.

## Open questions & assumptions

- Unanswered from plan: is Supabase used for durable demo/fallback data? Are approved Arabic translations and final copy available, or English-first with Arabic labels? Should services/articles/metrics use curated placeholders until a CMS is connected?
- Assumed: demo credentials/one-click Demo Mode entry for portal; placeholder editorial content acceptable for first release.