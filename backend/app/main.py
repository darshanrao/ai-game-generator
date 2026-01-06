"""
FastAPI application for the AI Game Generator.
"""
import os
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv

from app.api import routes
from app.services.file_manager import FileManager
from app.services.session_store import SessionStore

# Load environment variables
load_dotenv()

# Initialize FastAPI app
app = FastAPI(
    title="AI Game Generator",
    description="Generate Phaser 3 games using Claude AI with agentic tool use and human-in-the-loop feedback",
    version="3.0.0"
)

# CORS configuration
cors_origins = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:3000").split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize services
# Resolve to absolute paths at startup for consistent path handling across all services
TEMPLATE_DIR = str(Path(os.getenv("TEMPLATE_DIR", "./app/templates/phaser_template")).resolve())
GENERATED_GAMES_DIR = str(Path(os.getenv("GENERATED_GAMES_DIR", "./generated_games")).resolve())

file_manager = FileManager(
    template_dir=TEMPLATE_DIR,
    generated_games_dir=GENERATED_GAMES_DIR
)

session_store = SessionStore(
    generated_games_dir=GENERATED_GAMES_DIR
)

# Store services in app state for access in routes
# Note: GameAgent is created per-request in routes.py with the API key
app.state.file_manager = file_manager
app.state.session_store = session_store

# Mount static files for serving generated games
generated_games_path = Path(GENERATED_GAMES_DIR).resolve()
if generated_games_path.exists():
    app.mount(
        "/games",
        StaticFiles(directory=str(generated_games_path)),
        name="games"
    )

# Include API routes
app.include_router(routes.router, prefix="/api")


@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "message": "AI Game Generator API",
        "version": "3.0.0",
        "docs": "/docs",
        "description": "Agentic game generator with human-in-the-loop feedback",
        "endpoints": {
            "chat": "POST /api/chat - Create or refine games via conversation",
            "generate": "POST /api/generate - Legacy endpoint (deprecated)",
            "games": "GET /api/games - List all games"
        }
    }


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    api_key_set = bool(os.getenv("ANTHROPIC_API_KEY"))
    context7_key_set = bool(os.getenv("CONTEXT7_API_KEY"))
    return {
        "status": "healthy",
        "template_exists": Path(TEMPLATE_DIR).exists(),
        "generated_games_dir_exists": Path(GENERATED_GAMES_DIR).exists(),
        "api_key_configured": api_key_set,
        "context7_configured": context7_key_set
    }


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8000))
    host = os.getenv("HOST", "0.0.0.0")
    uvicorn.run(app, host=host, port=port)
