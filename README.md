# AudioLab
Multi-team HLS audio stream transcriber with a live **Vue.js + Ariadne GraphQL** dashboard and **SQLite** persistence.

Streams are organized under **Teams**, with **two driver streams** under each team. Multiple driver streams can decode and transcribe simultaneously while sharing a single dedicated MLX inference thread (`SharedASRExecutor`) so Apple Silicon Metal execution stays thread-safe.

## Setup

### Backend (Python + Ariadne GraphQL)
```bash
.env/bin/pip install -r requirements.txt
```

### Frontend (Vue 3 + Vite + TypeScript)
```bash
cd frontend
npm install
```

## Run in development

1. Start the Ariadne GraphQL API + WebSocket server (port `8000`):
```bash
.env/bin/uvicorn server:app --host 127.0.0.1 --port 8000
```
GraphiQL explorer is available at `http://127.0.0.1:8000/graphql`.

By default, teams, driver configurations, global settings, and transcript chunks are persisted to `./audiolab.db`. Override the database location with `AUDIOLAB_DB_PATH`:
```bash
AUDIOLAB_DB_PATH=/path/to/audiolab.db .env/bin/uvicorn server:app --host 127.0.0.1 --port 8000
```

2. Start the Vue.js dev server (port `5173`, proxying `/graphql` HTTP + WebSocket to port `8000`):
```bash
cd frontend
npm run dev
```
Open `http://localhost:5173`, click **+ Add team**, enter two driver names and their HLS `.m3u8` URLs (or local audio file paths supported by `ffmpeg`), and start streams individually, per team (**Start both**), or globally (**Start all**).

## Run as a single server (production build)

```bash
cd frontend
npm run build
cd ..
.env/bin/uvicorn server:app --host 127.0.0.1 --port 8000
```
When `frontend/dist` exists, `server.py` serves the built Vue.js app at `http://127.0.0.1:8000`.

## Tests

```bash
.env/bin/python -m unittest discover -s tests -v
cd frontend && npm run build
```

## CLI usage (`main.py`)

`main.py` continues to work standalone as a CLI script:
```bash
.env/bin/python main.py
```
