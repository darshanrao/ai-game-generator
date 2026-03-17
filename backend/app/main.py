"""
FastAPI application for the AI Game Generator.
"""
import asyncio
import logging
import os
import shutil
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.api import routes
from app.services.file_manager import FileManager
from app.services.session_store import SessionStore

load_dotenv()

logger = logging.getLogger(__name__)

# ── Paths ────────────────────────────────────────────────────────────────────
TEMPLATE_DIR = str(Path(os.getenv("TEMPLATE_DIR", "./app/templates/phaser_template")).resolve())
GENERATED_GAMES_DIR = str(Path(os.getenv("GENERATED_GAMES_DIR", "./generated_games")).resolve())
GAME_MAX_AGE_HOURS = int(os.getenv("GAME_MAX_AGE_HOURS", "24"))
MAX_CONCURRENT_GENERATIONS = int(os.getenv("MAX_CONCURRENT_GENERATIONS", "5"))


# ── Background cleanup task ───────────────────────────────────────────────────
async def _cleanup_old_games() -> None:
    """Delete game directories not modified in GAME_MAX_AGE_HOURS hours."""
    while True:
        await asyncio.sleep(3600)  # run once per hour
        cutoff = datetime.now() - timedelta(hours=GAME_MAX_AGE_HOURS)
        games_dir = Path(GENERATED_GAMES_DIR)
        if not games_dir.exists():
            continue
        for game_dir in games_dir.iterdir():
            if not game_dir.is_dir() or game_dir.name.startswith('.'):
                continue
            # Use session.json mtime as "last activity" indicator
            session_file = game_dir / "session.json"
            ref = session_file if session_file.exists() else game_dir
            try:
                mtime = datetime.fromtimestamp(ref.stat().st_mtime)
                if mtime < cutoff:
                    shutil.rmtree(game_dir)
                    logger.info(f"Cleanup: removed old game {game_dir.name} (last active: {mtime})")
            except Exception as e:
                logger.warning(f"Cleanup: could not remove {game_dir.name}: {e}")


# ── Lifespan ──────────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    # One-time npm install into template dir if missing (local dev without Docker pre-install)
    template_dir = Path(TEMPLATE_DIR)
    if not (template_dir / "node_modules").exists():
        logger.info("Template node_modules missing — running one-time npm install...")
        proc = await asyncio.create_subprocess_exec(
            'npm', 'install', cwd=str(template_dir),
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        try:
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=300)
            if proc.returncode == 0:
                logger.info("Template npm install complete — all games will use shared node_modules")
            else:
                logger.warning(f"Template npm install failed — games will install per-game as fallback: {stderr.decode()}")
        except asyncio.TimeoutError:
            proc.kill()
            await proc.communicate()
            logger.warning("Template npm install timed out — games will install per-game as fallback")

    cleanup_task = asyncio.create_task(_cleanup_old_games())
    logger.info(f"Game cleanup task started (max age: {GAME_MAX_AGE_HOURS}h)")
    yield
    cleanup_task.cancel()
    try:
        await cleanup_task
    except asyncio.CancelledError:
        pass


# ── App ───────────────────────────────────────────────────────────────────────
limiter = Limiter(key_func=get_remote_address)

app = FastAPI(
    title="AI Game Generator",
    description="Generate Phaser 3 games using Claude AI with agentic tool use and human-in-the-loop feedback",
    version="3.0.0",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# ── CORS ──────────────────────────────────────────────────────────────────────
cors_origins = [
    o.strip()
    for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:3000").split(",")
    if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Services ──────────────────────────────────────────────────────────────────
file_manager = FileManager(
    template_dir=TEMPLATE_DIR,
    generated_games_dir=GENERATED_GAMES_DIR
)
session_store = SessionStore(generated_games_dir=GENERATED_GAMES_DIR)

app.state.file_manager = file_manager
app.state.session_store = session_store
app.state.generation_semaphore = asyncio.Semaphore(MAX_CONCURRENT_GENERATIONS)

# ── Static files ──────────────────────────────────────────────────────────────
generated_games_path = Path(GENERATED_GAMES_DIR).resolve()
if generated_games_path.exists():
    app.mount(
        "/games",
        StaticFiles(directory=str(generated_games_path)),
        name="games"
    )

app.include_router(routes.router, prefix="/api")


# ── Root ──────────────────────────────────────────────────────────────────────
@app.get("/")
async def root():
    return {
        "message": "AI Game Generator API",
        "version": "3.0.0",
        "docs": "/docs",
    }


# ── Health check ──────────────────────────────────────────────────────────────
@app.get("/health")
async def health_check():
    api_key_set = bool(os.getenv("ANTHROPIC_API_KEY"))
    template_ok = Path(TEMPLATE_DIR).exists()
    games_dir_ok = Path(GENERATED_GAMES_DIR).exists()

    healthy = api_key_set and template_ok and games_dir_ok

    return JSONResponse(
        status_code=200 if healthy else 503,
        content={
            "status": "healthy" if healthy else "unhealthy",
            "api_key_configured": api_key_set,
            "template_exists": template_ok,
            "generated_games_dir_exists": games_dir_ok,
        }
    )


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8000))
    host = os.getenv("HOST", "0.0.0.0")
    uvicorn.run(app, host=host, port=port)
