from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .bot import BotEngine
from .config import get_settings
from .db import Database
from .telegram import TelegramNotifier
from .upbit import UpbitClient


settings = get_settings()
db = Database(settings.database_path)
upbit = UpbitClient(settings, db)
telegram = TelegramNotifier(settings)
bot = BotEngine(settings, db, upbit, telegram)

app = FastAPI(title=settings.app_name)
static_dir = Path(__file__).resolve().parent / "static"
app.mount("/static", StaticFiles(directory=static_dir), name="static")


@app.on_event("startup")
async def startup() -> None:
    db.init()
    db.log_event("info", "app_start", "ProjectBTC backend started", {"live_trading": settings.live_trading})
    await bot.start_background_loop()


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(static_dir / "index.html")


@app.get("/manifest.json")
async def manifest() -> FileResponse:
    return FileResponse(static_dir / "manifest.json")


@app.get("/sw.js")
async def service_worker() -> FileResponse:
    return FileResponse(static_dir / "sw.js")


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/status")
async def status() -> dict:
    return bot.status()


@app.post("/api/bot/start")
async def start_bot() -> dict[str, bool]:
    bot.set_enabled(True)
    return {"enabled": True}


@app.post("/api/bot/stop")
async def stop_bot() -> dict[str, bool]:
    bot.set_enabled(False)
    return {"enabled": False}


@app.post("/api/bot/run-once")
async def run_once() -> dict:
    return await bot.run_now()


@app.get("/api/orders")
async def orders(limit: int = 50) -> list[dict]:
    return db.recent_orders(limit)


@app.get("/api/decisions")
async def decisions(limit: int = 100) -> list[dict]:
    return db.recent_decisions(limit)


@app.get("/api/events")
async def events(limit: int = 100) -> list[dict]:
    return db.recent_events(limit)


@app.get("/api/equity")
async def equity(limit: int = 100) -> list[dict]:
    return db.recent_equity(limit)


@app.get("/api/export")
async def export() -> JSONResponse:
    return JSONResponse(db.export_all())


@app.post("/api/telegram/test")
async def telegram_test() -> dict[str, bool]:
    if not telegram.configured:
        raise HTTPException(status_code=400, detail="Telegram is not configured.")
    sent = telegram.send("ProjectBTC Telegram 연결 테스트")
    db.log_event("info", "telegram_test", "Telegram test sent", {"sent": sent})
    return {"sent": sent}

