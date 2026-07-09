import logging
import os
import threading
from pathlib import Path

import uvicorn
import webview
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .api import articles, tts, training
from .db import init_db
from .logging_config import setup_logging

FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
HOST = "127.0.0.1"
PORT = 8756

setup_logging()
logger = logging.getLogger(__name__)

app = FastAPI(title="文言文背诵训练")
app.include_router(articles.router)
app.include_router(training.router)
app.include_router(tts.router)


@app.get("/api/health")
def health_check():
    return {"status": "ok"}


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "internal server error"})


if FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend")


def _run_server():
    uvicorn.run(app, host=HOST, port=PORT, log_level="info")


def main():
    init_db()

    server_thread = threading.Thread(target=_run_server, daemon=True)
    server_thread.start()

    # In dev, point at the Vite dev server (npm run dev) for hot reload;
    # in prod the built frontend is served by FastAPI itself at the same origin.
    dev_url = os.environ.get("FRONTEND_DEV_URL")
    target_url = dev_url if dev_url else f"http://{HOST}:{PORT}/"

    webview.create_window("文言文背诵", target_url, width=1100, height=760, min_size=(800, 600))
    webview.start()


if __name__ == "__main__":
    main()
