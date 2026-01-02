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

# Load environment variables
load_dotenv()

# Initialize FastAPI app
app = FastAPI(
    title="AI Game Generator",
    description="Generate Phaser 3 games using Claude AI with agentic tool use",
    version="2.0.0"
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
TEMPLATE_DIR = os.getenv("TEMPLATE_DIR", "./app/templates/phaser_template")
GENERATED_GAMES_DIR = os.getenv("GENERATED_GAMES_DIR", "../generated_games")

file_manager = FileManager(
    template_dir=TEMPLATE_DIR,
    generated_games_dir=GENERATED_GAMES_DIR
)

# Store services in app state for access in routes
# Note: GameAgent is created per-request in routes.py with the API key
app.state.file_manager = file_manager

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
        "version": "2.0.0",
        "docs": "/docs",
        "description": "Agentic game generator using Claude Tool Use"
    }


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    api_key_set = bool(os.getenv("ANTHROPIC_API_KEY"))
    return {
        "status": "healthy",
        "template_exists": Path(TEMPLATE_DIR).exists(),
        "generated_games_dir_exists": Path(GENERATED_GAMES_DIR).exists(),
        "api_key_configured": api_key_set
    }


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8000))
    host = os.getenv("HOST", "0.0.0.0")
    uvicorn.run(app, host=host, port=port)
