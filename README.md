# AudioLab
HLS audio stream transcriber with a live **Vue.js + Ariadne GraphQL** frontend.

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

2. Start the Vue.js dev server (port `5173`, proxying `/graphql` HTTP + WebSocket to port `8000`):
```bash
cd frontend
npm run dev
```
Open `http://localhost:5173`, paste an HLS `.m3u8` URL (or local audio file path supported by `ffmpeg`), and click **Start stream**.

## Run as a single server (production build)

```bash
cd frontend
npm run build
cd ..
.env/bin/uvicorn server:app --host 127.0.0.1 --port 8000
```
When `frontend/dist` exists, `server.py` serves the built Vue.js app at `http://127.0.0.1:8000`.

## CLI usage (`main.py`)

`main.py` continues to work standalone as a CLI script:
```bash
.env/bin/python main.py
```
