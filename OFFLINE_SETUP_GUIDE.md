# LUNAR ECHO — Phase 1: Offline Foundation Setup Guide (Windows PowerShell)

This guide covers starting both the **Python FastAPI backend** (with SQLite persistence and system health probes) and the **React + TypeScript + Vite frontend** (with Service Worker PWA caching and IndexedDB offline storage) locally on Windows.

---

## Prerequisites

- **Node.js** (v20+ recommended) with `npm install` completed in `c:\Users\Rakesh maganageri\code`
- **Python 3.10+** with packages from `backend/requirements.txt` (`fastapi`, `uvicorn[standard]`, `pydantic`, `httpx`, `python-multipart`)

Optional (only if setting up a dedicated Python virtual environment):

```powershell
cd "c:\Users\Rakesh maganageri\code\backend"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

---

## 1. Start the Local Python FastAPI Backend

Open **PowerShell Terminal 1** and run:

```powershell
cd "c:\Users\Rakesh maganageri\code\backend"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

- **Local API base URL:** `http://127.0.0.1:8000`
- **Health endpoint:** `http://127.0.0.1:8000/api/health`
- **SQLite database file (created automatically):** `backend\data\lunar_echo.db`

---

## 2. Start the Frontend (Development Mode)

Open **PowerShell Terminal 2** and run:

```powershell
cd "c:\Users\Rakesh maganageri\code"
npm run dev -- --port 5173
```

Open in browser:
- Landing Page: `http://localhost:5173/`
- Mission Console: `http://localhost:5173/mission-console`

Vite automatically proxies `/api/*` requests to `http://127.0.0.1:8000`.

---

## 3. Start the Frontend in Production / Offline PWA Mode (Recommended for Offline Testing)

To test Service Worker precaching (`public/sw.js`) with built static bundles:

```powershell
cd "c:\Users\Rakesh maganageri\code"
npm run build
npm run preview -- --port 4173
```

Open `http://localhost:4173/mission-console` once so the Service Worker installs and caches the shell and lunar assets, and IndexedDB stores the latest SQLite mission snapshot.

---

## 4. Verify Health & Persistence via PowerShell

```powershell
# Check system health (backend, SQLite, data directory, Ollama probe)
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/health" | ConvertTo-Json -Depth 4

# Read persisted mission & candidate sites
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/mission" | ConvertTo-Json -Depth 4

# Add an evidence entry to SQLite
$body = @{
  mission_id = "LE-MISSION-001"
  site_id = "alpha"
  agent_code = "OPERATOR"
  source = "PowerShell Test"
  finding = "Verified Phase 1 SQLite persistence."
  confidence = "PHASE 1 ENTRY"
  assumption = "Local verification test"
} | ConvertTo-Json

Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/evidence" -ContentType "application/json" -Body $body
```

---

## 5. Offline Behavior Summary

- **Internet vs. Local Services:** The header displays **INTERNET** (`navigator.onLine`) separately from **LOCAL API** (`/api/health` on `127.0.0.1:8000`). Disconnecting Wi-Fi keeps local FastAPI + SQLite fully operational.
- **Backend Offline Fallback:** If the FastAPI server is stopped after at least one visit, `sw.js` serves the cached app shell/images and IndexedDB (`lunar-echo-offline-db`) serves the last mission snapshot and queues new evidence notes until FastAPI reconnects.
- **External Dependencies:** `index.html` links Google Fonts (`fonts.googleapis.com` / `fonts.gstatic.com`) for `Inter`, `Space Grotesk`, and `JetBrains Mono`. When offline, the browser automatically falls back to local system sans/monospace fonts without blocking rendering.
