"""
Starts the FastAPI dashboard in a background daemon thread
so it runs alongside the Discord bot event loop.
"""
import threading
import uvicorn
import logging

from dashboard.config import DASHBOARD_PORT
from dashboard.api import app

_thread: threading.Thread | None = None
logger = logging.getLogger(__name__)


def start_dashboard():
    """
    Launch the uvicorn server in a daemon thread.
    Safe to call from the bot's on_ready event.
    """
    global _thread
    if _thread and _thread.is_alive():
        logger.warning("Dashboard already running, skipping start.")
        return

    config = uvicorn.Config(
        app,
        host="0.0.0.0",
        port=DASHBOARD_PORT,
        log_level="info",
        # Disable uvicorn's signal handlers — bot owns the main loop
        loop="none",
    )
    server = uvicorn.Server(config)

    def _run():
        import asyncio
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(server.serve())

    _thread = threading.Thread(target=_run, name="dashboard", daemon=True)
    _thread.start()
    logger.info(f"Dashboard started on port {DASHBOARD_PORT}")
