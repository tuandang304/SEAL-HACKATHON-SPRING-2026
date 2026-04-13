# SlotHub

This repository contains the SlotHub backend workspace plus a dedicated Next.js UI in `frontend/`.

## Active apps

- `frontend/`: the main NotebookLM-style UI for uploads, source review, chat, and monitoring
- `src/`: the backend service code
- `main.py`: backend entry point

The old root-level prototype UI has been removed so `frontend/` is now the only web app in this repo.

## Run the frontend

```bash
cd frontend
npm install
npm run dev
```

The frontend routes include:

- `/`
- `/monitor`
- `/api/chat`
- `/api/health`

## Connect the backend

Create `frontend/.env.local` with:

```env
CHAT_BACKEND_URL=http://127.0.0.1:8000/chat
CHAT_HEALTH_URL=http://127.0.0.1:8000/health
```

## Run the backend

```bash
uv sync
uv run uvicorn src.api:app --reload --host 127.0.0.1 --port 8000
```

Backend endpoints:

- `POST http://127.0.0.1:8000/chat`
- `GET http://127.0.0.1:8000/health`

## Notes

- The frontend still includes a local fallback mode while the RAG backend is being completed.
- The team signature in the UI is `SlotHub`.
