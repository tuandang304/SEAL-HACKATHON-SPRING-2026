from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .agent.api import router as agent_router

app = FastAPI(
    title="MuaHo Logistics AI Agent",
    description="Multi-agent chatbot: SQL + Policy + Complaint tools.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(agent_router)


@app.get("/health")
async def health():
    from .agent.api import health as agent_health
    return await agent_health()
