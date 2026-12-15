# Weather-Aware Truck Routing

Plan a truck trip, see three route options with forecast weather at the time the
truck will actually be at each checkpoint, and get a clear recommendation for the
safest route given the load weight.

- **Backend:** Django 5 + Django REST Framework (pure-Python domain logic, no database needed)
- **Frontend:** React 19 + TypeScript + Vite, Leaflet (react-leaflet) map, canvas heatmap
- **Data:** OSRM (routes), Open-Meteo (hourly forecasts), Photon (place search) - all free, no API keys

![Three routes with risk-coloured checkpoints and the corridor risk heatmap](docs/screenshots/routes-risk.png)

> Screenshots were taken in demo mode (synthetic roads and weather, see
> [Demo mode](#demo-mode)) because the build environment had no access to the live APIs.

---

## What it does

1. **Trip input** - origin and destination (type-ahead place search or `lat, lon`), departure
   date/time, load weight (lb), checkpoint spacing (10, 25 or 50 miles) and an optional
   hours-of-service toggle.
2. **Three routes** - from OSRM's alternatives. If OSRM returns fewer than three, extra
   candidates are made by routing through a via point offset to either side of the direct line
   (rejected if more than 1.6x slower or more than 80 % overlapping an existing route).
3. **Checkpoints with ETAs** - every N miles along each route (plus origin and destination).
   Each checkpoint's ETA comes from the route's own per-segment drive times, capped at a truck
   speed of 65 mph, plus any rest breaks reached before it.
4. **Forecast at the ETA** - Open-Meteo hourly forecast for each checkpoint, read at that
   checkpoint's arrival time, not at departure time.
5. **Risk per checkpoint** - wind, rain and snow are each classified with the risk table, the
   load rules raise the wind level for heavy trucks, and the worst factor sets the checkpoint level.
6. **Recommendation** - routes are ranked with the brief's ordering and the reasons are shown
   in plain words ("Fewer High miles than Route B (10 vs 40 mi)").
7. **Map** - all three routes, risk-coloured checkpoints, route labels, rest stops, a popup
   per checkpoint with the full weather and the factor that drove its level.
8. **Forecast heatmap** - a 0-48 h slider (and play button) over a weather heatmap of the
   corridor around the routes. Layers: overall risk (for this load), wind, rain, snow. Truck
   markers move along each route to where the truck would be at the slider time.

![Wind layer at +18 h, trucks shown at their positions](docs/screenshots/wind-slider.png)

---

## Risk logic

All of this lives in `backend/routing/domain/` and is pure, I/O-free and unit-tested.

### Risk table (`risk.py`)

| Level     | Wind (mph) | Rain (in/hr) | Snow (in/hr) |
|-----------|-----------:|-------------:|-------------:|
| Low       | < 25       | < 0.10       | < 0.5        |
| Moderate  | 25 - 34    | 0.10 - 0.25  | 0.5 - 1.0    |
| High      | 35 - 44    | 0.25 - 0.50  | 1.0 - 2.0    |
| Severe    | 45 - 54    | 0.50 - 1.00  | 2.0 - 3.0    |
| No Travel | >= 55      | > 1.00       | > 3.0        |

Boundaries: values are continuous, so bands are half-open and a shared end point goes to the
**higher** (safer) band - 0.25 in/hr of rain is High, 35.0 mph is High, 34.6 mph is Moderate.
The table says No Travel starts strictly above 1.00 in/hr rain and 3.0 in/hr snow, so exactly
1.00 / 3.0 is Severe.

### Load rules

| Condition                          | Result                 |
|------------------------------------|------------------------|
| Wind >= 55 mph                     | No Travel, any load    |
| Wind 45-54 mph and load > 30,000 lb | No Travel             |
| Wind 35-44 mph and load > 40,000 lb | Severe                |

Rules only ever raise a level. When a rule changes the level, the UI says which rule applied.

### Checkpoint level

`level = max(wind level after load rules, rain level, snow level)`. The factors that set the
level are shown as the "drivers" in the checkpoint popup.

### Route summary and recommendation (`recommendation.py`)

Each checkpoint covers the road from halfway to the previous checkpoint to halfway to the next,
so the checkpoint miles add up exactly to the route length. Per route:

- miles at each level, average risk (mile-weighted, Low = 0 ... No Travel = 4), worst level

Routes are ranked by:

0. **fewest No Travel miles** (not in the brief's list, but a route through No Travel conditions
   must never beat one that avoids them)
1. fewest Severe miles
2. fewest High miles
3. lowest average risk
4. shortest travel time

Mileages are compared at 0.1 mile and average risk at 0.01, so floating-point noise never
decides a tie. Warnings are added when the recommended route still has Severe or No Travel miles
("Delaying the trip is safer"), or when some miles have no forecast.

### Assumptions worth knowing

| Topic | Choice | Why |
|-------|--------|-----|
| Wind  | Sustained 10 m wind speed is classified; gusts are shown but not classified | The table gives one wind number; sustained wind is the standard input for high-wind truck restrictions. Changing it is one line in `services/weather.py`. |
| Rain  | `rain + showers` (in/hr) | Open-Meteo splits convective showers out of `rain`. |
| Snow  | `snowfall` converted to in/hr | Snowfall depth rate, as in the table. |
| Time interpolation | Precipitation uses the hourly total for the hour the truck is in; wind is linearly interpolated between hours | Precipitation is an hourly sum, wind is an instantaneous value. |
| Truck speed | Each road segment takes `max(OSRM car time, distance / 65 mph)` | OSRM's public server only has a car profile. |
| Hours of service (toggle, on by default) | 30-min break after 8 h of driving, 10-h rest after 11 h | FMCSA property-carrier limits, simplified. Rests are drawn on the map and shift every later ETA. |
| Departure | From 6 hours ago up to 10 days ahead | Open-Meteo serves about 16 days; a long trip needs forecast beyond arrival. |
| Grid cells | Forecast points snapped to 0.05 deg and cached 30 min | Neighbouring checkpoints and the heatmap share requests. |

---

## Heatmap and performance

- The backend builds a grid that is regular in Web Mercator over a 40-mile corridor around all
  routes (max 450 cells, cell size picked to fit), fetches forecasts for every cell in batched
  requests, and returns **all 49 hourly frames (0-48 h) in one response**.
- The frontend paints one pixel per cell into a small canvas and lets the browser upscale it
  with smoothing, inside a Leaflet overlay. Moving the slider interpolates between the two
  surrounding hours, so the slider (step 15 min) animates smoothly with no network calls.
- Measured in headless Chromium: about **16.5 ms per slider frame** (60 fps), including the
  truck markers and the timeline.
- The heatmap loads after the routes, so the routes and the recommendation show as soon as
  they are ready.

---

## Project structure

```
backend/
  config/                 Django settings (env-driven), urls, wsgi
  routing/
    domain/               Pure logic: risk.py, recommendation.py, route.py (checkpoints, ETAs),
                          timing.py (truck speed, hours of service), geo.py, weather.py
    services/             OSRM, Open-Meteo, Photon clients; shared HTTP session with retries;
                          fake.py = synthetic providers for demo mode
    planner.py            Request -> 3 routes -> checkpoints -> weather -> risk -> recommendation
    heatmap.py            Corridor grid + 49 hourly frames
    serializers.py        Input validation
    views.py, urls.py     REST API
    tests/                pytest suite
frontend/
  src/
    App.tsx               State and data flow
    components/           TripForm, RouteList/RouteCard, CheckpointTable, MapView,
                          RouteLayers, HeatmapLayer, TruckMarkers, ForecastPanel, RiskGuide
    lib/                  risk colours, formatting, heatmap rendering, truck position (+ tests)
Dockerfile, render.yaml   One container serves the API and the built React app
```

### API

| Method | Path | Purpose |
|--------|------|---------|
| GET  | `/api/health` | Liveness |
| GET  | `/api/config` | Demo mode flag, allowed intervals, limits |
| GET  | `/api/geocode?q=Denver` | Place suggestions |
| POST | `/api/plan` | `{origin, destination, departure_time, load_weight_lb, checkpoint_interval_miles, hos_breaks}` -> routes, checkpoints, risk, recommendation |
| POST | `/api/heatmap` | `{routes: [[[lat, lon], ...]], departure_time, load_weight_lb}` -> grid and 49 hourly frames per layer |

`departure_time` is ISO 8601 (UTC if no offset). `origin`/`destination` are `{"label": "Chicago, IL"}` or `{"label": "...", "lat": 41.88, "lon": -87.63}`.

---

## Running locally

Requirements: Python 3.11+, Node 20+.

```bash
make install        # venv + pip install, npm ci
make backend        # Django on http://127.0.0.1:8000 (real APIs)
make frontend       # Vite on http://localhost:5173, proxies /api to :8000
```

Without `make`:

```bash
python3 -m venv .venv && .venv/bin/pip install -r backend/requirements-dev.txt
cd backend && ../.venv/bin/python manage.py runserver 8000
# second terminal
cd frontend && npm ci && npm run dev
```

Production-style (Django serves the built app):

```bash
cd frontend && npm run build
cd ../backend && DJANGO_DEBUG=0 ../.venv/bin/gunicorn config.wsgi -b 0.0.0.0:8000
```

### Demo mode

`DEMO_MODE=1` swaps the three external services for deterministic synthetic ones: a small
gazetteer of US cities, three curved "routes" between any two points, and a moving storm field.
Use it for offline development, UI work and recordings when the public APIs are slow. The UI shows
a yellow banner whenever demo mode is on.

```bash
make demo           # backend in demo mode
```

### Tests

```bash
make test           # backend pytest + frontend vitest
make lint           # ruff + tsc
```

- Backend (pytest, 119 tests): risk table boundaries and every load rule, recommendation
  ordering and tie-breaks, checkpoint spacing and mileage tiling, truck-speed and hours-of-service
  ETAs, Open-Meteo parsing and unit conversion, OSRM parsing and alternative selection, API
  validation and errors, and an end-to-end plan through the real OSRM/Open-Meteo client code with
  recorded-shape responses.
- Frontend (vitest): heatmap colour ramps and frame interpolation, truck position along a track,
  formatting.

### Environment variables

| Variable | Default | Notes |
|----------|---------|-------|
| `DJANGO_SECRET_KEY` | dev key | Set in production |
| `DJANGO_DEBUG` | `1` | `0` in production |
| `DJANGO_ALLOWED_HOSTS` | `*` | Comma-separated |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | empty | Comma-separated, only if served on another origin |
| `DEMO_MODE` | `0` | `1` = synthetic data |
| `OSRM_BASE_URL` | `https://router.project-osrm.org` | Point at your own OSRM for production use |
| `OPEN_METEO_URL` | `https://api.open-meteo.com/v1/forecast` | |
| `OPEN_METEO_API_KEY` | empty | Only for Open-Meteo's paid plans (switch the URL to `customer-api.open-meteo.com`) |
| `PHOTON_URL` | `https://photon.komoot.io/api/` | |

No key is needed for any service.

---

## Deploying

The repository has a `Dockerfile` (builds the React app, then serves it and the API from one
gunicorn container) and a `render.yaml` blueprint.

**Render (free plan):**

1. Push this folder to a GitHub repository.
2. On render.com: **New > Blueprint**, pick the repository, **Apply**.
3. When it's live, open `https://<service-name>.onrender.com`.

Any Docker host works the same way (`docker build -t wtr . && docker run -p 8000:8000 wtr`).
Fly.io, Railway and Google Cloud Run read the `PORT` variable, which the container honours.

---

## Limits and what I'd do next

- **Public services.** The OSRM demo server and Photon are shared community servers with fair-use
  limits and no SLA; Open-Meteo's free tier is for non-commercial use (about 10,000 calls a day).
  A production version would run its own OSRM with a truck profile (height, weight, hazmat
  restrictions) and use a commercial weather key.
- **Forecast horizon.** Hourly forecasts reach about 16 days out; trips that end beyond that show
  "no forecast" miles and a warning.
- **Sustained vs gust wind.** Classified on sustained wind; a gust-based or blended rule would be a
  small change if the business prefers it.
- **Next steps:** suggest a later departure when every route has Severe miles; road-condition and
  closure feeds; caching in Redis for multiple workers; saved trips.

## Data attribution

Routes © OpenStreetMap contributors via OSRM. Weather by [Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0).
Place search by Photon (komoot). Basemap © OpenStreetMap contributors © CARTO.
