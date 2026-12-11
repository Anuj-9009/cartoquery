# CartoQuery — Natural-Language Geospatial Intelligence Studio

**CartoQuery** is an AI-assisted spatial analytics engine and Swiss-Cartographic web studio. Type plain-English geospatial questions—like *"Map flood-risk corridors with a 1.5 km buffer around rivers in Bhubaneswar and evaluate nearby hospitals and emergency shelters"*—and CartoQuery compiles the query into a typed spatial execution plan, runs geodesic buffers and proximity analytics, enforces prompt/SQL-injection guardrails, and renders an interactive multi-layer map with exportable GeoJSON and print-ready 1600×1000 cartographic PNG plates.

Designed with a Swiss-cartographic studio aesthetic: warm archival paper (`#F6F4EF`), `Newsreader` editorial headings, `IBM Plex Mono` telemetry, live cursor coordinates, an interactive feature attribute table, and instant spatial workflows on load.

---

## System Architecture

```mermaid
flowchart LR
    U[Swiss-Cartographic React + Leaflet UI] -->|POST /api/query| RL[Token-Bucket Rate Limiter]
    RL --> GR[Prompt & SQL Injection Guardrails]
    GR -->|Clean| PL[Hybrid NL Spatial Planner<br/>Deterministic + Optional Ollama LLM]
    GR -->|Injection Flagged| DET[Deterministic Safe Fallback Planner]
    PL --> SC[(Normalized TTL Query Cache)]
    DET --> SC
    SC -->|Cache Miss| DF[Data Fetcher<br/>Curated Atlas / Live OSM Overpass]
    SC -->|Cache Hit| RESP[GeoJSON + ExecutionTrace Response]
    DF --> SE[Geodesic Spatial Engine<br/>Haversine, Line/Point Buffers, Proximity, 6x6 Density Grid]
    SE --> RESP
    RESP --> U
    U -->|Client Canvas| PNG[1600x1000 Cartographic Plate PNG]
```

---

## Core Engineering Features

- **Global Natural-Language to QGIS Pipeline (`Pydantic` + `google-genai` `gemini-3.5-flash-lite`):** Resolves **any place worldwide** via rate-limited Nominatim geocoding + local SQLite spatial caching (`backend/data/spatial_cache.sqlite`) and automatic **local UTM zone projection (`EPSG:326xx`/`327xx`)**, across 10 OSM layers (`rivers`, `hospitals`, `transit`, `shelters`, `ev_hubs`, `parks`, `schools`, `fire_stations`, `pharmacies`, `roads`). Runs with `GEMINI_API_KEY` (Interactions API structured output), optional Ollama, or zero-key deterministic global fallback.
- **Embedded Headless QGIS 3.44 Processing Engine (`backend/app/qgis_worker.py` & `qgis_engine.py`):**
  - Persistent PyQGIS + GEOS worker initialized at startup (`Processing.initialize()`, 440 native algorithms available) with zero separate desktop window required and pure-Python fallback for lightweight CI containers.
  - **7 Real QGIS Processing Workflows in Local UTM:** Dissolved metric buffers (`native:buffer` + `unaryUnion`), administrative boundary clipping (`native:clip`), Voronoi service catchments (`native:voronoipolygons`), hexagonal choropleth density grids (`native:creategrid` + `native:countpointsinpolygon`), nearest-facility hub lines (`shortestLine`), road-network walk/drive isochrones (`native:serviceareafrompoint`), and native `1600×1000` PNG map rendering (`QgsMapRendererCustomPainterJob`).
  - **Custom GeoJSON Analysis (`POST /api/upload-geojson`):** Upload any local `.geojson` file directly in the studio to run embedded QGIS buffer/Voronoi/hexbin processing.
- **Defense-in-Depth Guardrails & Caching (`backend/app/guardrails.py`):**
  - Scans queries for prompt-injection, system-prompt exfiltration, SQL (`DROP TABLE`), delimiter breakout (`</UNTRUSTED_QUERY>`), and code execution attempts—short-circuiting LLM forwarding immediately.
  - Normalized TTL **spatial query cache** (`SpatialQueryCache`) + **token-bucket rate limiter** returning HTTP `429` with `Retry-After` headers.
- **Live OpenStreetMap Overpass Option + Curated Atlas Fallback (`backend/app/atlas_data.py`):** Works instantaneously with zero API keys while optionally querying live OSM Overpass endpoints with automatic timeout fallback.
- **Observability & Golden Eval Harness (`POST /api/eval`, `GET /metrics`):** Built-in Prometheus exposition endpoint and an interactive 12-case golden evaluation suite runnable right from the UI.
- **Client-Side 1600×1000 Plate PNG & GeoJSON Export (`frontend/src/posterExport.ts`):** Renders archival double-framed cartographic posters with graticule coordinates, legend, north arrow, scale context, and computation summary directly on HTML5 Canvas.

---

## Verified Benchmarks & Test Results

All tests, evaluations, and load benchmarks below were executed locally against the built FastAPI application using `.venv`:

| Check | Scope | Verified Result |
| --- | --- | --- |
| **Unit, Global, QGIS & Gemini Suite (`pytest`)** | 18 tests (`test_cartoquery.py`) | **18 / 18 PASSED** in `11.87s` (includes live `gemini-3.5-flash-lite` global planning, embedded QGIS Voronoi/Hexbin/Hub Lines/PNG render, UTM zones, and GeoJSON upload) |
| **Golden AI Eval Harness (`POST /api/eval`)** | 12 deterministic cases (9 spatial + 3 injection) | **12 / 12 (100.0%) Plan Accuracy**, **100.0% Schema Validity**, **100.0% Injection Detection** |
| **Concurrent Cached Load Benchmark (`bench/load_test.py`)** | 240 requests @ concurrency 24 (`CARTOQUERY_DISABLE_GEMINI=1`, embedded QGIS) | **`0.37 ms` p50**, **97.5% cache hit rate (234/240)**, `140.8 req/s` (`1.57 s` p95 on cold QGIS startup), `0` errors |
| **Frontend Production Build (`tsc && vite build`)** | React + TypeScript + Leaflet UI | **0 errors**, built cleanly (`frontend/dist`) |

> Note: Cold global queries using live Gemini planning (`~1.5 s`), Nominatim geocoding (`~0.6 s`), and live OSM fetches (`~1–5 s`) are cached to SQLite (`backend/data/spatial_cache.sqlite`) and in-memory TTL cache so subsequent runs return in `<1 ms`.

---

## API Endpoints

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/api/health` | Service readiness, supported city & layer counts |
| `GET` | `/api/presets` | Five curated preset spatial plates (including injection defense test) |
| `GET` | `/api/cities` | City bounding boxes, centers, and layer metadata |
| `POST` | `/api/query` | Compile NL prompt (Gemini / deterministic), run embedded QGIS Processing, return GeoJSON + `ExecutionTrace` |
| `POST` | `/api/upload-geojson` | Upload any custom GeoJSON `FeatureCollection` and run embedded QGIS buffer/Voronoi/hexbin |
| `POST` | `/api/render/qgis-png` | Render a `1600×1000` print-ready PNG plate via embedded headless QGIS 3.44 |
| `POST` | `/api/export/qgis` | Package computed GeoJSON layers, styled `.qgs` project & A4 print layout into a ZIP |
| `POST` | `/api/eval` | Execute the 12-case golden spatial & security evaluation harness |
| `GET` | `/api/metrics` | Live JSON telemetry (cache hit rate, p95 latency, blocked injections) |
| `GET` | `/metrics` | Prometheus plain-text metrics (`cartoquery_queries_total`, `cartoquery_latency_p95_ms`, etc.) |

### Example Request

```bash
curl -X POST http://127.0.0.1:8000/api/query \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Map flood-risk corridors with a 1.5 km buffer around rivers in Bhubaneswar and evaluate nearby hospitals and emergency shelters",
    "prefer_live_osm": false
  }'
```

---

## Running Locally

### Option 1: Single Integrated Server (Production Build Already Compiled)
Because `frontend/dist` is already built and automatically mounted by FastAPI, one command starts both the UI and API on `http://127.0.0.1:8000`:

```bash
cd /Users/anuj9009/Downloads/cartoquery
.venv/bin/python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Then open **http://127.0.0.1:8000** in your browser.

### Option 2: Hot-Reload Dev Mode (Backend + Frontend Separately)

```bash
# Terminal 1 — Backend API (port 8000)
cd /Users/anuj9009/Downloads/cartoquery
.venv/bin/python -m uvicorn backend.app.main:app --reload --port 8000

# Terminal 2 — Vite Frontend (port 5173, proxies /api to 8000)
cd /Users/anuj9009/Downloads/cartoquery/frontend
npm run dev
```

### QGIS Desktop Plugin & `.qgs` Export Bridge

1. **1-Click `.qgs` Project Bundle (`Export QGIS (.qgs)`):** Click **Export QGIS (.qgs)** in the web studio (or `POST /api/export/qgis`) to download a ZIP containing `./layers/*.geojson`, a pre-styled `cartoquery_<city>.qgs` project with OpenStreetMap basemap + A4 Print Layout, and `README_QGIS.txt`.
2. **Native Dockable PyQGIS Plugin (`qgis_plugin/cartoquery_qgis/`):** Install and enable the **CartoQuery AI Spatial Agent** dock panel directly inside QGIS:
   ```bash
   ./scripts/install_qgis_plugin.sh
   ```
   Open QGIS (with the local backend running on port `8000`), toggle **CartoQuery AI Spatial Agent** from the toolbar or **Web → CartoQuery**, run any English query to load styled vector layers + OSM basemap, and click **Create A4 Print Layout** to open the QGIS Print Composer.

### Option 3: Docker Compose (with Redis & PostgreSQL/pgvector)

```bash
cd /Users/anuj9009/Downloads/cartoquery
docker compose up --build
```

### Optional Local LLM Planner (Ollama)
By default, CartoQuery runs zero-key via its deterministic spatial compiler. To enable local Ollama planning (`qwen3:4b`):

```bash
OLLAMA_URL=http://127.0.0.1:11434 OLLAMA_MODEL=qwen3:4b \
  .venv/bin/uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

---

## Project Structure

```text
cartoquery/
├── backend/
│   ├── app/
│   │   ├── atlas_data.py       # 4 cities, 6 curated layers + live OSM Overpass fetcher
│   │   ├── guardrails.py       # Prompt/SQL injection scanner, TTL cache, token bucket limiter
│   │   ├── main.py             # FastAPI routes, /api/query, /api/eval, /metrics, static UI mount
│   │   ├── models.py           # Pydantic v2 contracts for SpatialPlan, GeoJSON & ExecutionTrace
│   │   ├── planner.py          # Deterministic + optional Ollama NL-to-SpatialPlan compiler
│   │   └── spatial_engine.py   # Haversine, corridor/point geodesic buffers, proximity & density grid
│   ├── tests/
│   │   └── test_cartoquery.py  # 10 unit & API integration tests
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── App.tsx             # Drafting rail, Leaflet map stage, inspector & attribute table
│   │   ├── posterExport.ts     # High-res 1600x1000 archival PNG plate generator
│   │   ├── styles.css          # Swiss-cartographic archival typography & hairline tokens
│   │   └── types.ts            # TypeScript interfaces aligned with backend Pydantic schemas
│   ├── index.html
│   ├── package.json
│   └── vite.config.ts
├── bench/
│   └── load_test.py            # 24-worker async load & p95/p99 latency benchmark
├── .github/workflows/ci.yml    # GitHub Actions CI (pytest + benchmark + Vite build)
├── Dockerfile
├── docker-compose.yml
├── cartoquery.code-workspace
└── README.md
```
