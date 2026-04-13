# Seal Chat Frontend

This is a dedicated Next.js frontend for the `AgenticRAG` workspace.

## Why Next.js instead of plain React

The current Python repo started as a scaffold, and now includes a small FastAPI backend:

- `main.py` can start the backend service
- `src/` contains the chat API, typed models, and starter response logic
- `tests/` are still empty
- `.mcp.json` suggests a future local RAG/document workflow
- the service can answer `POST /chat` and `GET /health`

Because of that, Next.js is the safer choice:

- it gives you a proper app shell and routing immediately
- it can host temporary mock APIs while the backend is still forming
- it leaves room for streaming responses, auth, server actions, and monitoring pages later

## What is included

- `/` basic chatbot UI
- `/monitor` lightweight operational dashboard
- `/api/chat` internal API route
- `/api/health` internal monitor route
- a mock RAG-style response layer that can be replaced later

## Backend contract

If you set `CHAT_BACKEND_URL`, `POST /api/chat` will try to proxy there first.

Expected request shape:

```json
{
  "messages": [
    {
      "id": "string",
      "role": "user",
      "content": "Hello",
      "createdAt": "2026-04-11T00:00:00.000Z"
    }
  ]
}
```

Expected response shape:

```json
{
  "conversationId": "string",
  "message": {
    "id": "string",
    "role": "assistant",
    "content": "string",
    "createdAt": "2026-04-11T00:00:00.000Z"
  },
  "retrievals": [
    {
      "id": "string",
      "title": "string",
      "snippet": "string",
      "source": "string",
      "score": 0.98
    }
  ],
  "telemetry": {
    "mode": "proxy",
    "model": "string",
    "latencyMs": 220,
    "retrievalCount": 3
  },
  "usage": {
    "promptTokens": 120,
    "completionTokens": 80,
    "totalTokens": 200
  }
}
```

If you set `CHAT_HEALTH_URL`, `GET /api/health` will try that endpoint first.

## Run locally

```bash
cd frontend
npm install
npm run dev
```

## Use with the FastAPI backend

Create `frontend/.env.local`:

```env
CHAT_BACKEND_URL=http://127.0.0.1:8000/chat
CHAT_HEALTH_URL=http://127.0.0.1:8000/health
```

Then run the Python API from the repo root:

```bash
uv sync
uv run uvicorn src.api:app --reload --host 127.0.0.1 --port 8000
```
