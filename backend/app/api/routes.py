"""
API routes for the game generator.
"""
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from typing import Optional, List
import logging
import os

from app.services.game_agent import GameAgent

router = APIRouter()
logger = logging.getLogger(__name__)


class GenerateGameRequest(BaseModel):
    """Request model for game generation"""
    prompt: str
    game_id: Optional[str] = None


class GenerateGameResponse(BaseModel):
    """Response model for game generation"""
    game_id: str
    status: str
    message: str
    game_url: Optional[str] = None
    turns: Optional[int] = None


class GameStatusResponse(BaseModel):
    """Response model for game status"""
    game_id: str
    exists: bool
    build_status: Optional[str] = None
    game_url: Optional[str] = None


@router.post("/generate", response_model=GenerateGameResponse)
async def generate_game(request: GenerateGameRequest, req: Request):
    """
    Generate a new game from a text prompt using the AI agent.

    The agent will:
    1. Write game code
    2. Run build
    3. Fix any errors and retry
    4. Return when build succeeds
    """
    file_manager = req.app.state.file_manager
    api_key = os.getenv("ANTHROPIC_API_KEY")

    if not api_key:
        raise HTTPException(
            status_code=500,
            detail="AI generator not initialized. Check ANTHROPIC_API_KEY."
        )

    try:
        # Step 1: Create game directory by copying template
        game_id, game_path = file_manager.create_game_directory(request.game_id)
        logger.info(f"Created game directory for {game_id}")

        # Step 2: Run the agent
        agent = GameAgent(api_key=api_key, max_turns=10)
        result = await agent.run(request.prompt, game_path)

        # Step 3: Return result
        if result.success:
            return GenerateGameResponse(
                game_id=game_id,
                status="success",
                message=f"Game generated successfully in {result.turns} turns",
                game_url=result.game_url,
                turns=result.turns
            )
        else:
            return GenerateGameResponse(
                game_id=game_id,
                status="failed",
                message=f"Game generation failed: {result.error}",
                game_url=None,
                turns=result.turns
            )

    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to generate game: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to generate game: {str(e)}")


@router.get("/game/{game_id}/status", response_model=GameStatusResponse)
async def get_game_status(game_id: str, req: Request):
    """Get the status of a game"""
    file_manager = req.app.state.file_manager

    exists = file_manager.game_exists(game_id)

    if not exists:
        return GameStatusResponse(
            game_id=game_id,
            exists=False,
            build_status=None,
            game_url=None
        )

    # Check if dist folder exists (indicates successful build)
    game_path = file_manager.get_game_path(game_id)
    dist_path = game_path / "dist" if game_path else None
    has_dist = dist_path and dist_path.exists()

    return GameStatusResponse(
        game_id=game_id,
        exists=True,
        build_status="success" if has_dist else "unknown",
        game_url=f"/games/{game_id}/dist/index.html" if has_dist else None
    )


@router.get("/games", response_model=List[str])
async def list_games(req: Request):
    """List all generated games"""
    file_manager = req.app.state.file_manager
    return file_manager.list_games()


@router.delete("/game/{game_id}")
async def delete_game(game_id: str, req: Request):
    """Delete a generated game"""
    file_manager = req.app.state.file_manager

    if not file_manager.game_exists(game_id):
        raise HTTPException(status_code=404, detail="Game not found")

    success = file_manager.delete_game(game_id)

    if not success:
        raise HTTPException(status_code=500, detail="Failed to delete game")

    return {"message": f"Game {game_id} deleted successfully"}


@router.get("/game/{game_id}/code")
async def get_game_code(game_id: str, req: Request):
    """Get the source code of a game"""
    file_manager = req.app.state.file_manager

    if not file_manager.game_exists(game_id):
        raise HTTPException(status_code=404, detail="Game not found")

    game_code = file_manager.read_game_file(game_id, "src/game.ts")

    if not game_code:
        raise HTTPException(status_code=404, detail="Game code not found")

    return {
        "game_id": game_id,
        "code": game_code
    }
