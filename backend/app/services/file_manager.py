import logging
import os
import shutil
import uuid
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


class FileManager:
    """Manages file operations for game generation"""

    def __init__(self, template_dir: str, generated_games_dir: str):
        self.template_dir = Path(template_dir)
        self.generated_games_dir = Path(generated_games_dir)

        # Ensure generated games directory exists
        self.generated_games_dir.mkdir(parents=True, exist_ok=True)

    def create_game_directory(self, game_id: Optional[str] = None) -> tuple[str, Path]:
        """
        Create a new game directory by copying the template.

        Args:
            game_id: Optional game ID. If not provided, generates a UUID.

        Returns:
            Tuple of (game_id, game_path)
        """
        if game_id is None:
            game_id = str(uuid.uuid4())

        game_path = self.generated_games_dir / game_id

        # Check if game already exists
        if game_path.exists():
            raise ValueError(f"Game with ID {game_id} already exists")

        # Copy template to new game directory, excluding node_modules
        shutil.copytree(
            self.template_dir,
            game_path,
            ignore=shutil.ignore_patterns('node_modules')
        )

        # Symlink to shared node_modules in template dir (fast path)
        template_node_modules = self.template_dir.resolve() / 'node_modules'
        if template_node_modules.exists():
            (game_path / 'node_modules').symlink_to(template_node_modules)
        else:
            logger.warning("Shared node_modules not found — npm install will run per-game as fallback")

        return game_id, game_path

    def get_game_path(self, game_id: str) -> Optional[Path]:
        """Get the path to a game directory"""
        game_path = self.generated_games_dir / game_id
        return game_path if game_path.exists() else None

    def game_exists(self, game_id: str) -> bool:
        """Check if a game exists"""
        return (self.generated_games_dir / game_id).exists()

    def get_game_src_path(self, game_id: str) -> Optional[Path]:
        """Get the path to a game's src directory"""
        game_path = self.get_game_path(game_id)
        if game_path:
            src_path = game_path / "src"
            return src_path if src_path.exists() else None
        return None

    def get_game_file_path(self, game_id: str, filename: str) -> Optional[Path]:
        """Get the path to a specific file in a game directory"""
        game_path = self.get_game_path(game_id)
        if game_path:
            file_path = game_path / filename
            return file_path if file_path.exists() else file_path
        return None

    def write_game_file(self, game_id: str, filepath: str, content: str) -> bool:
        """
        Write content to a file in a game directory.

        Args:
            game_id: The game ID
            filepath: Relative path to the file (e.g., 'src/game.ts')
            content: Content to write

        Returns:
            True if successful, False otherwise
        """
        game_path = self.get_game_path(game_id)
        if not game_path:
            return False

        file_path = game_path / filepath

        # Ensure parent directory exists
        file_path.parent.mkdir(parents=True, exist_ok=True)

        # Write content
        file_path.write_text(content, encoding='utf-8')

        return True

    def read_game_file(self, game_id: str, filepath: str) -> Optional[str]:
        """Read content from a file in a game directory"""
        game_path = self.get_game_path(game_id)
        if not game_path:
            return None

        file_path = game_path / filepath
        if not file_path.exists():
            return None

        return file_path.read_text(encoding='utf-8')

    def delete_game(self, game_id: str) -> bool:
        """Delete a game directory"""
        game_path = self.get_game_path(game_id)
        if game_path and game_path.exists():
            shutil.rmtree(game_path)
            return True
        return False

    def list_games(self) -> list[str]:
        """List all generated game IDs"""
        if not self.generated_games_dir.exists():
            return []

        return [
            d.name for d in self.generated_games_dir.iterdir()
            if d.is_dir() and not d.name.startswith('.')
        ]
