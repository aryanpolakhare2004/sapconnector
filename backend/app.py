from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

load_dotenv()

from backend.mcp_client import SapMcpClient  # noqa: E402
from backend.together_chat import run_chat_turn  # noqa: E402

_FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    client = SapMcpClient()
    await client.connect()
    app.state.mcp_client = client
    try:
        yield
    finally:
        await client.close()


app = FastAPI(title="SAP Connector", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(_FRONTEND_DIR)), name="static")


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    message: str
    history: list[ChatMessage] = []


class ChatResponse(BaseModel):
    reply: str
    trace: list[dict]


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(str(_FRONTEND_DIR / "index.html"))


@app.post("/api/chat", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    import os

    if not os.environ.get("TOGETHER_API_KEY"):
        raise HTTPException(500, "TOGETHER_API_KEY is not set. Copy .env.example to .env and fill it in.")

    history = [m.model_dump() for m in request.history]
    reply, trace = await run_chat_turn(app.state.mcp_client, history, request.message)
    return ChatResponse(reply=reply, trace=trace)
