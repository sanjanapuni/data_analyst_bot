from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse

from app.agent import DataAnalysisAgent
from app.config import get_settings
from app.database import Database
from app.telegram_bot import TelegramBotService

settings = get_settings()
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)

database = Database(settings.database_path)
agent = DataAnalysisAgent(settings=settings, database=database)
bot = TelegramBotService(settings=settings, database=database, agent=agent)


@asynccontextmanager
async def lifespan(app: FastAPI):
    del app
    await database.initialize()
    await bot.start()
    try:
        yield
    finally:
        await bot.stop()


app = FastAPI(title="Data Analyst Telegram Bot", version="1.0.0", lifespan=lifespan)


@app.get("/", response_class=PlainTextResponse)
async def root() -> str:
    return "data-analyst-telegram-bot: ok\n"


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/logs/{run_id}.jsonl", response_class=PlainTextResponse)
async def get_run_log(run_id: str) -> PlainTextResponse:
    if not run_id.isalnum() or len(run_id) > 64:
        raise HTTPException(status_code=404, detail="run not found")
    content = await database.jsonl_for_run(run_id=run_id)
    if content is None:
        raise HTTPException(status_code=404, detail="run not found")
    return PlainTextResponse(
        content,
        media_type="application/x-ndjson",
        headers={"Cache-Control": "public, max-age=60"},
    )
