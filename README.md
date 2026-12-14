# LUNAR ECHO — AI-Powered Lunar Landing Intelligence System

**LUNAR ECHO** is a full-stack lunar landing site intelligence prototype that connects computer-vision hazard detection, DEM-based 3D terrain reconstruction, kinematic descent simulation, plume dispersion estimation, deterministic risk fusion, and grounded AI explainability into one end-to-end mission console.

- **Live Deployment (Vercel):** https://lunar-echo-five.vercel.app
- **Mission Console:** https://lunar-echo-five.vercel.app/mission-console
- **Repository:** https://github.com/rakesh03-18/lunar-echo

> **Prototype Disclaimer:** LUNAR ECHO is an engineering and research prototype. Detection confidence scores, 3D reconstructions, descent trajectories, plume estimates, and risk bands are prototype analytics intended for decision support and always require human operator review before acceptance.

---

## Architecture & Connected Agent Pipeline (`A1` → `A7`)

```text
Lunar Surface Image + Optional DEM (.tif / .asc / .csv / .xyz)
        │
        ▼
  Mission Control (/mission-console)
        │
        ▼
  [A1] Terrain Intelligence Agent ──► Multi-scale tiled YOLOv8n + Gemini Vision + Candidate Zone Search
        │
        ▼
  [A2] 3D Reconstruction Agent    ──► Rasterio / NumPy DEM mesh, slope & roughness grids, Image↔DEM registration
        │
        ├──────────────────────────────────────┐
        ▼                                      ▼
  [A3] Descent Simulation Agent          [A4] Plume Intelligence Agent
  Kinematic trajectory, footprint        Simplified exhaust & regolith
  & click-to-inspect slope checks        ejecta exposure estimation
        │                                      │
        └──────────────────┬───────────────────┘
                           ▼
  [A5] Risk Assessment Agent      ──► Weighted multi-factor risk index + uncertainty breakdown
                           │
                           ▼
  [A7] Decision & Recommendation  ──► Deterministic ranking, evidence gate & mandatory human review
                           │
  [A6] Explainability + PARI Guide──► Grounded text explanations across Mission Control & A1–A7
```

---

## Core Modules

| Module | Route | Purpose |
| :--- | :--- | :--- |
| **Mission Control** | `/mission-console` | Primary lunar surface upload (`JPG`, `JPEG`, `PNG`, `TIFF`), side-by-side hazard overlay, candidate summary, and report export |
| **A1 — Terrain Intelligence** | `/mission-console/a1` | Multi-scale tiled YOLO detection (`lunar_hazards_yolo.pt`), Gemini Vision terrain summary, interactive SVG bounding-box inspection, human review & missed-hazard annotation |
| **A2 — 3D Reconstruction** | `/mission-console/a2` | DEM ingestion (`.tif`, `.tiff`, `.asc`, `.csv`, `.xyz`), Three.js 3D terrain viewer, elevation/slope maps, terrain metrics, and manual GCP image-to-DEM registration |
| **A3 — Descent Simulation** | `/mission-console/a3` | Simplified kinematic descent over the A2 DEM, click-to-inspect 3D touchdown targeting, automatic flattest-DEM-zone aiming, dispersion footprint slope checks |
| **A4 — Plume Intelligence** | `/mission-console/a4` | Simplified engine plume interaction zone and nearby surface asset exposure estimates |
| **A5 — Risk Assessment** | `/mission-console/a5` | Traceable weighted risk fusion (`0–30` Low, `31–60` Moderate, `61–100` High) with uncertainty indicators |
| **A6 — Explainability Agent** | `/mission-console/a6` | Text-based grounded explanations over A1–A5 outputs and Evidence Centre data (local Ollama `qwen3:4b` or deterministic synthesis) |
| **A7 — Decision & Recommendation** | `/mission-console/a7` | Deterministic multi-site comparison, insufficient-evidence flags, and human review sign-off |
| **PARI Mission Guide** | Persistent panel | Context-aware guide that explains each opened agent and summarizes live analysis results *(voice assistant temporarily paused)* |
| **Mission Evidence Centre** | `/mission-console/evidence-centre` | SQLite-backed evidence ledger recording mission runs, findings, confidence tags, and assumptions |

---

## Tech Stack

### Frontend
- **React 19** + **TypeScript** + **Vite 8**
- **Tailwind CSS v4** (dark aerospace navy/cyan/purple Mission Console theme)
- **Three.js**, `@react-three/fiber`, and `@react-three/drei` for interactive 3D lunar terrain and descent visualization
- **IndexedDB** (`src/services/offlineDb.ts`) + **Service Worker** (`public/sw.js`) for offline mission snapshot caching

### Backend
- **FastAPI** + **Pydantic v2** + **SQLite** (WAL mode)
- **Ultralytics YOLOv8** + **PyTorch** + **OpenCV** (`opencv-python-headless` on Linux serverless)
- **Rasterio**, **Tifffile**, **NumPy**, **SciPy** for geospatial DEM parsing, elevation grids, slope, and terrain roughness
- **Google GenAI SDK (`google-genai`)** for cloud Gemini Vision (`gemini-2.5-flash`) terrain analysis
- **Ollama** integration (`http://127.0.0.1:11434`, `qwen3:4b` / `qwen2.5vl:3b`) for local offline inference when running locally

---

## Detection Model & Scientific Transparency

- **Included YOLO Weights:** `backend/data/models/lunar_hazards_yolo.pt` (`isro-ohrc-yolov8n-v1`, YOLOv8n `imgsz=928`, 2 classes: `crater`, `boulder` from `Arpan2307/crater_boulder_detection`, upstream `mAP50=0.1942`, `precision=0.2182`, `recall=0.3217`). Details are tracked in [lunar_hazards_yolo.metadata.json](backend/data/models/lunar_hazards_yolo.metadata.json).
- **No Fabricated Elevations or Coordinates:** Plain 2D optical images without georeferencing metadata or a matching DEM are never converted into synthetic heightfields or fake planetary lat/lon coordinates.
- **No Invented Candidates:** If hazard clearance checks find insufficient safe pixels, A1 reports `"NO PRELIMINARY CANDIDATE REGION IDENTIFIED"` instead of generating placeholder landing zones.

---

## Project Structure

```text
.
├── api/
│   └── index.py                     # Vercel Python ASGI entrypoint exporting FastAPI app
├── backend/
│   ├── app/
│   │   ├── agents/                  # A1–A7 agent engines, YOLO detector, Gemini Vision, DEM/pipeline logic
│   │   ├── config.py                # Paths, Vercel /tmp fallback, model resolution, CORS origins
│   │   ├── database.py              # SQLite schema initialization & WAL connection helper
│   │   ├── health.py                # System health checks (FastAPI, SQLite, Ollama, speech runtimes)
│   │   ├── main.py                  # FastAPI routes (/api/*)
│   │   ├── pari_guide.py            # PARI contextual mission guide & result summaries
│   │   ├── schemas.py / schemas_a1.py
│   │   └── store.py / store_a1.py   # SQLite persistence for runs, detections, reviews & artifacts
│   ├── data/
│   │   ├── datasets/lunar_yolo/     # Dataset preparation manifest & annotation templates
│   │   └── models/                  # lunar_hazards_yolo.pt + metadata
│   ├── tests/                       # Backend unit & end-to-end integration tests
│   ├── .env.example
│   └── requirements.txt             # Local Python dependencies
├── public/                          # Static lunar assets, icons, manifest, Service Worker
├── src/
│   ├── components/                  # Console layout, sidebar, PARI panels, Three.js 3D viewers
│   ├── data/                        # Console metadata & fallback showcase data
│   ├── hooks/                       # Offline mission sync, system health, PARI hooks
│   ├── pages/                       # LandingPage, MissionConsole, LunarLandingAnalysisPage, AgentA1..A7
│   └── services/                    # Typed API clients (a1Api, a2Api, agentApi, apiClient, pariGuideApi)
├── package.json
├── pyproject.toml                   # Vercel Python uv dependencies (CPU PyTorch + headless OpenCV)
├── uv.lock
├── vercel.json                      # Vite build + /api/(.*) -> api/index.py rewrites (maxDuration: 300)
└── vite.config.ts                   # Vite build + /api proxy to 127.0.0.1:8000
```

---

## Running Locally

### 1. Prerequisites
- **Node.js** 20+
- **Python** 3.12+
- Optional: **Ollama** (`http://127.0.0.1:11434` with `qwen3:4b`) for local offline text explainability
- Optional: Gemini API key in `backend/.env`

### 2. Configure Backend Environment
Copy `backend/.env.example` to `backend/.env` and add your key:

```env
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-2.5-flash
```

### 3. Install Dependencies

Frontend:
```bash
npm install
```

Backend:
```bash
cd backend
pip install -r requirements.txt
```

### 4. Start Backend & Frontend

Terminal 1 — FastAPI backend (`http://127.0.0.1:8000`):
```bash
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Terminal 2 — Vite frontend (`http://localhost:5173`):
```bash
npm run dev -- --port 5173 --strictPort
```

Open **http://localhost:5173/mission-console** (Vite proxies `/api/*` to `http://127.0.0.1:8000`).

*(On Windows, `start_lunar_echo.ps1` and `stop_lunar_echo.ps1` are also available for local startup/shutdown; see `OFFLINE_SETUP_GUIDE.md` for details.)*

### 5. Run Verification Checks

```bash
npx tsc -b --noEmit
npm run lint
npm run build
python -u backend/tests/test_a2_reconstruction.py
```

---

## Vercel Deployment Notes

The repository is configured to deploy both the Vite frontend and FastAPI backend together on Vercel:
- `vercel.json` routes `/api/(.*)` to `api/index.py` (`maxDuration: 300`) and all other paths to `/index.html`.
- `pyproject.toml` + `uv.lock` install Linux CPU-only `torch`/`torchvision` wheels and `opencv-python-headless` (excluding GUI `opencv-python` which requires `libxcb.so.1`).
- Set environment variables in Vercel Project Settings:
  - `VERCEL_SUPPORT_LARGE_FUNCTIONS=1`
  - `GEMINI_API_KEY=<your-key>`
  - `GEMINI_MODEL=gemini-2.5-flash`
- **Cloud Serverless Limits:** Uploads through Vercel Functions are subject to Vercel's `4.5 MB` request body limit, runtime SQLite/file writes live under ephemeral `/tmp/lunar_echo_data`, and local Ollama (`127.0.0.1:11434`) is unavailable in cloud serverless (use Gemini Vision instead).
