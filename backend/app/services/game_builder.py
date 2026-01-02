"""
Game builder utility for status tracking.
Note: Actual building is now handled by tool_executor.py in the agent.
"""
from pathlib import Path
from typing import Optional
from enum import Enum


class BuildStatus(str, Enum):
    """Build status enum"""
    PENDING = "pending"
    SUCCESS = "success"
    FAILED = "failed"


def get_dist_path(game_path: Path) -> Optional[Path]:
    """
    Get the path to the built game (dist directory).
    
    Args:
        game_path: Path to the game directory
        
    Returns:
        Path to dist directory if it exists, None otherwise
    """
    dist_path = game_path / "dist"
    return dist_path if dist_path.exists() else None


def check_build_status(game_path: Path) -> BuildStatus:
    """
    Check if a game has been built successfully.
    
    Args:
        game_path: Path to the game directory
        
    Returns:
        BuildStatus indicating current state
    """
    if not game_path.exists():
        return BuildStatus.PENDING
    
    dist_path = game_path / "dist"
    if dist_path.exists() and (dist_path / "index.html").exists():
        return BuildStatus.SUCCESS
    
    return BuildStatus.PENDING
