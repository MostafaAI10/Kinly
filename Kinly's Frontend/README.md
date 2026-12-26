# Kinly

Kinly is a bilingual (English/Arabic) home-care web application for families, caregivers, and administrators.

## Requirements

- Node.js 20 or newer
- npm

## Run locally

```bash
npm install
cp .env.example .env.local
npm run dev
```

The frontend runs at http://localhost:8080.

## Backend connection

The frontend connects to the Kinly FastAPI backend through `VITE_API_BASE_URL`.
Set it in `.env.local`:

```env
VITE_API_BASE_URL=http://localhost:8000
```

The frontend calls the backend under `/api/v1`. Configure the backend CORS allowlist
to include `http://localhost:8080`.

## Useful scripts

- `npm run dev` — start the development server
- `npm run build` — create a production build
- `npm run preview` — preview the production build
- `npm test` — run tests
- `npm run lint` — run Oxlint

## Project structure

- `src/routes/` — public pages, authentication pages, and application routes
- `src/components/` — shared application and UI components
- `src/lib/` — API client, authentication, localization, types, and utilities
- `src/styles.css` — global design system and page styling
- `public/images/` — homepage and verification artwork
- `src/assets/` — brand assets
