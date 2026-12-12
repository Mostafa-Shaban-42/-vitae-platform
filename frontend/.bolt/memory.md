# Project memory

## Product intent & audience

- VITA: premium HealthTech web platform (Vite + React + TS + Tailwind + Recharts + Lucide) telling "the story of medicine without words" — calm, trust, life, care.
- Core features: landing journey, doctor browsing, appointment booking, login/register, EN/AR (RTL) toggle, floating VITA AI companion (chat with `/api/ai/chat`, localStorage history `vita-assistant-history`, graceful local fallback), planned `/admin` dashboard (KPI cards, charts, tables).
- Audience: patients seeking reassurance and fast verified doctor access; secondary: doctors/admin. Tone targets anxious patients who must feel safe in seconds.

## Brand personality & voice

- Warm, empathetic, luxurious, human — "a companion, not a chatbot." AI persona: warm Egyptian companion, empathetic, asks follow-ups, disclaims medical advice ("This is just help, if it gets worse go to doctor").
- Storytelling arc per page: CALM → TRUST → LIFE → CARE. No emojis in UI; Lucide icons only. Serif taglines like "Medicine, With A Human Heart."

## Visual design & UX direction

- Palette (strictly only these): `#1E3A2F` forest green (authority/sections), `#F7F4EE` beige (page background, never pure white), `#FFFFFF` white (floating cards only), `#C9A86A` champagne gold (thin 1px lines, V logo, verified badges, small accents — sparingly), `#5B7A6B` sage (secondary), `#1A1A1A` text. No blue/purple gradients, no neon.
- Typography: elegant serif headings/logo with generous letter-spacing; Inter light body, large line-height, airy. No cheap bold, no all-caps everywhere.
- Space: ~120px section padding, 32px card padding, max 3 elements per row, one hero element per section.
- Motion: slow/elegant only — sunrise hero fade, 0.8s ease scroll-float cards, button hover lift 2px + soft gold shadow, click scale 0.97, V logo heartbeat pulse every 3s, count-up numbers, image hover zoom 1.05 @1.2s. No bounce/popups/spinners.
- Signature motifs: arch-shaped (church-window) doctor photos, floating white glass cards, thin gold dividers, serif watermark step numbers (01/02/03), gold progress in booking steps, split-screen auth (image + green overlay left, form right; eye toggle on password, 14px input radius, beige focus ring), glass floating navbar (V in green circle w/ gold border + VITA serif; EN|AR; outline Login; solid Book).
- Components: `src/components/VitaAssistant.tsx` — 60×60 fixed bottom-right button (green bg, 1.5px gold border, serif gold "V"), 380×560 chat window (green header, beige body, character-by-character typing, three breathing gold dots, quick-reply buttons: Book / I have headache / View doctors / Fees).
- Landing flow: Hero (arch doctor image + floating verified/availability cards + 3 count-up trust stats) → Promise (3 large minimal cards, gold top border) → Doctors (3 large cards, hover "Book") → Journey timeline (gold line, 3 steps) → VITA AI (dark green section) → single testimonial (one large serif quote) → dark green footer.

## Decisions, constraints & rationale

- Backend: use only endpoints from the provided openapi.json (base `/api`), Bearer token in localStorage `token`; missing endpoints → elegant mock data with small gold "Demo" badge.
- i18n: default English, EN|AR toggle with RTL for Arabic, persisted in localStorage `lang`.
- Current state: doctors use curated demo data; booking/login are interactive UI flows awaiting backend wiring. Build passes clean.
- 3 trust stats used: 12k+ patients, 48 doctors, 4.9 rating.
- Rationale: extreme restraint (fewer sections, fewer cards) is deliberate — luxury = whitespace + slow motion + one hero per section.

## Open questions & assumptions

- Real doctor data/auth/booking API wiring still pending; mock/demo fallbacks currently in place.
- AI chat endpoint availability unverified; fallback local replies implemented.
- Arabic translations content not yet authored beyond toggle/RTL support.
- `vite-react` stack noted as project framework while the user brief mentions React+Vite+TS — confirm TypeScript setup if issues arise.