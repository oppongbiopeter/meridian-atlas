# Meridian

Choropleth world atlas with a flat Equal Earth map, a 3D globe, OWID metrics, country facts, and a kids learn-and-play studio.

## Get the code

- This folder is the source.
- GitHub archive: https://github.com/oppongbiopeter/meridian-atlas/archive/refs/heads/main.zip
- Repo: https://github.com/oppongbiopeter/meridian-atlas

## Run

```bash
npm install
npm run dev
```

Open the app, then use Kids and Play. Kids mode never shows crime, conflict, or other mature series. Plus is a demo unlock stored on the device (`meridian.plus`), not a real payment.

## Where things live

| Area | Path |
|---|---|
| App shell | `src/components/atlas/atlas-app.tsx` |
| Kids learn and play | `src/components/atlas/kids-studio.tsx` |
| Flat map | `src/components/atlas/world-map.tsx` |
| 3D globe | `src/components/atlas/globe-3d.tsx` |
| Country facts | `src/lib/atlas/country-facts.json` |
| Metrics | `src/lib/atlas/metrics.ts` |
| Speech | `src/lib/atlas/speak.ts` |
| Map data | `src/data/world-110m.json` |
| OWID snapshot | `src/data/owid-snapshot.json` |
| Kids pictures | `public/kids/pictures/` |

Standalone browser preview, if present: `meridian-preview.html`.
