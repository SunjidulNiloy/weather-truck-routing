# Loom walkthrough outline (about 8 minutes)

Before recording: open the hosted app (or `make backend` + `make frontend`), and have the repo
open in your editor on `backend/routing/domain/risk.py`. Use real mode if the public APIs respond
quickly; otherwise run `make demo` and say so on camera (the yellow banner shows it).

Suggested trip: **Chicago, IL to Denver, CO**, departure tomorrow 08:00, **35,000 lb**,
checkpoints every **25 mi**, rest breaks on. For a second run use **48,000 lb** to show the
load rules.

---

## 1. The problem (0:00 - 0:45)

- "Dispatchers need to pick a route that is safe at the time the truck is actually on each road,
  not at departure. This app plans three routes, checks the forecast at each checkpoint's ETA,
  scores risk for the specific load, and recommends one."
- Stack in one line: Django + DRF backend with pure-Python risk logic, React + Leaflet frontend,
  free keyless data (OSRM, Open-Meteo, Photon).

## 2. Plan a trip (0:45 - 2:30)

- Type the origin and destination (show the suggestions), set departure, load, interval.
- Click **Find the safest route**. Point out:
  - the recommendation box and its plain-language reasons
  - the three route cards: distance, travel time, arrival, risk bar, Severe/High miles, average risk
  - rest stops ("includes 1 overnight rest...") and how they shift the ETAs

## 3. Checkpoints and risk (2:30 - 4:00)

- Open a route's checkpoint table: mile, ETA, wind (gust), rain, snow, level.
- Click a checkpoint row: the map flies there and the popup shows the ETA, each weather factor
  with its level, and the factor that set the overall level (and the miles that checkpoint covers).
- Open the risk guide in the sidebar and walk through the table and load rules.
- Re-run with **48,000 lb**: the same wind now becomes Severe, the popup names the load rule, and
  the recommendation may change. That is the load-weight logic working end to end.

## 4. Heatmap and slider (4:00 - 5:30)

- Drag the 0-48 h slider: the corridor heatmap and the truck markers move together, smoothly.
- Press play. Switch layers: Risk (for this load) / Wind / Rain / Snow; show the legend.
- Mention performance: all 49 hourly frames come in one response; the browser blends between hours,
  so there are no network calls while sliding (about 60 fps measured).

## 5. Code tour (5:30 - 7:30)

- `backend/routing/domain/risk.py` - table, boundary choices, load rules.
- `backend/routing/domain/recommendation.py` - ordering (No Travel first, then Severe, High, average
  risk, time) and the 0.1 mi / 0.01 tie precision.
- `backend/routing/domain/route.py` + `timing.py` - checkpoints every N miles, ETAs with truck speed
  cap and hours of service.
- `backend/routing/planner.py` - the pipeline from request to recommendation.
- `backend/routing/heatmap.py` and `frontend/src/components/HeatmapLayer.tsx` - corridor grid and
  canvas rendering.
- Run `make test` and show the suite passing.

## 6. Trade-offs and next steps (7:30 - 8:30)

- Sustained wind is classified, gusts shown; rain includes showers; shared boundaries go to the
  higher band.
- OSRM's public server is a car profile, so speeds are capped at 65 mph; production would use a
  truck-profile router and a commercial weather key.
- Next: suggest a later departure when every route is Severe, road closures, Redis cache.
