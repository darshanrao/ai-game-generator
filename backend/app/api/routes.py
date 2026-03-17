"""
API routes for the game generator.
"""
import re
from fastapi import APIRouter, HTTPException, Request, Depends, Header
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime
import logging
import os
import json

from slowapi import Limiter
from slowapi.util import get_remote_address

_GAME_ID_RE = re.compile(r'^[a-f0-9\-]{36}$')  # UUID v4 format


async def verify_token(x_api_key: Optional[str] = Header(None)):
    """Validate shared access key. Skipped if API_SECRET is not configured."""
    secret = os.getenv("API_SECRET", "")
    if secret and x_api_key != secret:
        raise HTTPException(status_code=401, detail="Invalid or missing access key")

from app.services.game_agent import GameAgent
from app.services.session_store import ChatMessage

router = APIRouter()
logger = logging.getLogger(__name__)
limiter = Limiter(key_func=get_remote_address)


# ============== Request/Response Models ==============

class ChatRequest(BaseModel):
    """Request model for chat endpoint (unified for create and refine)"""
    message: str = Field(min_length=1, max_length=5000)
    game_id: Optional[str] = None  # None = new game, provided = continue conversation


class ChatMessageResponse(BaseModel):
    """Message format for frontend display"""
    role: str  # "user" | "assistant"
    content: str
    timestamp: str


class ChatResponse(BaseModel):
    """Response model for chat endpoint"""
    game_id: str
    game_url: Optional[str]
    status: str  # "success" | "failed" | "generating"
    messages: List[ChatMessageResponse]
    turns: Optional[int] = None


# Legacy models for backwards compatibility
class GenerateGameRequest(BaseModel):
    """Request model for game generation (deprecated - use /chat)"""
    prompt: str
    game_id: Optional[str] = None


class GenerateGameResponse(BaseModel):
    """Response model for game generation (deprecated - use /chat)"""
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


# ============== Auth Verify ==============

@router.get("/verify", dependencies=[Depends(verify_token)])
async def verify():
    """Lightweight endpoint to validate an access key before showing the UI."""
    return {"ok": True}


# ============== Chat Endpoint (Primary) ==============

@router.post("/chat", response_model=ChatResponse, dependencies=[Depends(verify_token)])
@limiter.limit("20/minute")
async def chat(body: ChatRequest, request: Request):
    """
    Unified chat endpoint for game generation and refinement.

    - If game_id is None: Creates a new game
    - If game_id is provided: Continues conversation for existing game

    This enables human-in-the-loop feedback where users can iteratively
    refine their games through natural conversation.
    """
    file_manager = request.app.state.file_manager
    session_store = request.app.state.session_store
    api_key = os.getenv("ANTHROPIC_API_KEY")
    context7_api_key = os.getenv("CONTEXT7_API_KEY")
    nanobanana_api_key = os.getenv("NANOBANANA_API_KEY")

    if not api_key:
        raise HTTPException(
            status_code=500,
            detail="AI generator not initialized. Check ANTHROPIC_API_KEY."
        )

    try:
        if body.game_id:
            if not _GAME_ID_RE.match(body.game_id):
                raise HTTPException(status_code=400, detail="Invalid game_id format")
            # Continue existing conversation
            session = session_store.load(body.game_id)
            if not session:
                raise HTTPException(
                    status_code=404,
                    detail=f"Game session not found: {body.game_id}"
                )
            game_id = body.game_id
            logger.info(f"Continuing session for game {game_id}")
        else:
            # Create new game + session
            game_id, game_path = file_manager.create_game_directory()
            session = session_store.create(game_id, game_path)
            logger.info(f"Created new game session: {game_id}")

        # Run the agent with session (semaphore limits concurrent generations)
        agent = GameAgent(
            api_key=api_key,
            context7_api_key=context7_api_key,
            nanobanana_api_key=nanobanana_api_key,
            max_turns=30
        )
        async with request.app.state.generation_semaphore:
            result = await agent.run(body.message, session)

        # Save updated session
        session_store.save(session)

        # Convert chat history to response format
        messages = [
            ChatMessageResponse(
                role=msg.role,
                content=msg.content,
                timestamp=msg.timestamp
            ) if isinstance(msg, ChatMessage) else ChatMessageResponse(
                role=msg["role"],
                content=msg["content"],
                timestamp=msg["timestamp"]
            )
            for msg in session.chat_history
        ]

        return ChatResponse(
            game_id=game_id,
            game_url=result.game_url,
            status="success" if result.success else "failed",
            messages=messages,
            turns=result.turns
        )

    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Chat error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Chat error: {str(e)}")


# ============== Streaming Chat Endpoint ==============

@router.post("/chat/stream", dependencies=[Depends(verify_token)])
@limiter.limit("20/minute")
async def chat_stream(body: ChatRequest, request: Request):
    """
    Streaming SSE version of /chat.
    Yields server-sent events for each tool call, build step, and agent action.
    """
    file_manager = request.app.state.file_manager
    session_store = request.app.state.session_store
    api_key = os.getenv("ANTHROPIC_API_KEY")
    context7_api_key = os.getenv("CONTEXT7_API_KEY")
    nanobanana_api_key = os.getenv("NANOBANANA_API_KEY")

    if not api_key:
        async def error_gen():
            yield f"data: {json.dumps({'type': 'error', 'message': 'AI generator not initialized. Check ANTHROPIC_API_KEY.'})}\n\n"
        return StreamingResponse(
            error_gen(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
        )

    semaphore = request.app.state.generation_semaphore

    async def event_generator():
        try:
            if body.game_id:
                if not _GAME_ID_RE.match(body.game_id):
                    yield f"data: {json.dumps({'type': 'error', 'message': 'Invalid game_id format'})}\n\n"
                    return
                session = session_store.load(body.game_id)
                if not session:
                    yield f"data: {json.dumps({'type': 'error', 'message': f'Game session not found: {body.game_id}'})}\n\n"
                    return
                game_id = body.game_id
                logger.info(f"Streaming: continuing session for game {game_id}")
            else:
                game_id, game_path = file_manager.create_game_directory()
                session = session_store.create(game_id, game_path)
                logger.info(f"Streaming: created new game session {game_id}")
                yield f"data: {json.dumps({'type': 'game_created', 'game_id': game_id})}\n\n"

            agent = GameAgent(
                api_key=api_key,
                context7_api_key=context7_api_key,
                nanobanana_api_key=nanobanana_api_key,
                max_turns=30
            )

            async with semaphore:
                async for event in agent.run_stream(body.message, session):
                    yield f"data: {json.dumps(event)}\n\n"

                    if event["type"] in ("done", "error"):
                        session_store.save(session)

        except Exception as e:
            logger.error(f"Streaming chat error: {e}", exc_info=True)
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        }
    )


# ============== Legacy Generate Endpoint (Deprecated) ==============

@router.post("/generate", response_model=GenerateGameResponse)
async def generate_game(request: GenerateGameRequest, req: Request):
    """
    Generate a new game from a text prompt using the AI agent.
    
    DEPRECATED: Use POST /chat instead for new games and refinements.
    This endpoint is maintained for backwards compatibility.
    """
    file_manager = req.app.state.file_manager
    session_store = req.app.state.session_store
    api_key = os.getenv("ANTHROPIC_API_KEY")
    context7_api_key = os.getenv("CONTEXT7_API_KEY")
    nanobanana_api_key = os.getenv("NANOBANANA_API_KEY")

    if not api_key:
        raise HTTPException(
            status_code=500,
            detail="AI generator not initialized. Check ANTHROPIC_API_KEY."
        )

    try:
        # Create game directory and session
        game_id, game_path = file_manager.create_game_directory(request.game_id)
        session = session_store.create(game_id, game_path)
        logger.info(f"Created game directory for {game_id}")

        # Run the agent with session
        agent = GameAgent(
            api_key=api_key,
            context7_api_key=context7_api_key,
            nanobanana_api_key=nanobanana_api_key,
            max_turns=30
        )
        result = await agent.run(request.prompt, session)
        
        # Save session
        session_store.save(session)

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


# ============== Game Management Endpoints ==============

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


@router.get("/game/{game_id}/messages", response_model=List[ChatMessageResponse])
async def get_game_messages(game_id: str, req: Request):
    """Get chat history for a game"""
    session_store = req.app.state.session_store
    
    session = session_store.load(game_id)
    if not session:
        raise HTTPException(status_code=404, detail="Game session not found")
    
    return [
        ChatMessageResponse(
            role=msg.role,
            content=msg.content,
            timestamp=msg.timestamp
        ) if isinstance(msg, ChatMessage) else ChatMessageResponse(
            role=msg["role"],
            content=msg["content"],
            timestamp=msg["timestamp"]
        )
        for msg in session.chat_history
    ]


@router.get("/games", response_model=List[str])
async def list_games(req: Request):
    """List all generated games"""
    file_manager = req.app.state.file_manager
    return file_manager.list_games()


@router.delete("/game/{game_id}")
async def delete_game(game_id: str, req: Request):
    """Delete a generated game"""
    file_manager = req.app.state.file_manager
    session_store = req.app.state.session_store

    if not file_manager.game_exists(game_id):
        raise HTTPException(status_code=404, detail="Game not found")

    # Delete session
    session_store.delete(game_id)
    
    # Delete game files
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
