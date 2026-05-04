# LEHC Inspection Priorities dashboard

Public-facing Next.js 14 dashboard for the FHRS Inspection Prioritisation Platform. Reads from the Supabase Postgres populated by the nightly ingest job in `../ingest/`.

## Local development

```
cp .env.example .env.local
# edit .env.local with your Supabase URL and anon key
npm install
npm run dev
```

Open `http://localhost:3000`.

## Production build

```
npm run build
npm start
```

## Environment variables

- `NEXT_PUBLIC_SUPABASE_URL`: the Supabase project URL (e.g. `https://xxxx.supabase.co`).
- `NEXT_PUBLIC_SUPABASE_ANON_KEY`: the publishable anon key from Supabase project settings.

The dashboard is read-only against the auto-generated PostgREST endpoints for the views in `../db/views.sql`. No service role key is used or required.

## Deploying to Vercel

1. Connect the repository in the Vercel dashboard.
2. **Root Directory**: set to `web`.
3. Framework preset auto-detects as Next.js. Build command `next build`, output directory `.next`.
4. Add the two environment variables above to the Vercel project (Production, Preview, Development).
5. Deploy.

The included `vercel.json` declares the framework and adds a long-lived cache header on `/boroughs.geojson`.

## Dashboard structure

| Route | Research question | Components |
|---|---|---|
| `/` | RQ1 | KPI strip, borough choropleth with metric selector and point overlay, top-15 priority sidebar, top-50 worklist table |
| `/boroughs` | RQ2 | Eight small-multiples of rating distribution, horizontal bar ranking by % critical overdue |
| `/business-types` | RQ3 | Horizontal bar of the worst-performing business types coloured by `risk_class`, plus the `risk_class` to `type_risk_weight` reference table |
