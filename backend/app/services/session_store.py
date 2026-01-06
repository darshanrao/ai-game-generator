"""
Session store for persisting conversation context per game.
Enables human-in-the-loop feedback by maintaining conversation history.
"""
import json
import logging
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field, asdict

logger = logging.getLogger(__name__)


@dataclass
class ChatMessage:
    """Simplified message format for frontend display."""
    role: str  # "user" | "assistant"
    content: str
    timestamp: str
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class Session:
    """Session containing conversation state for a game."""
    game_id: str
    game_path: str  # Stored as string for JSON serialization
    messages: List[Dict[str, Any]] = field(default_factory=list)  # Anthropic message format
    chat_history: List[ChatMessage] = field(default_factory=list)  # Simplified for frontend
    original_prompt: str = ""
    created_at: str = ""
    updated_at: str = ""
    npm_installed: bool = False  # Track if npm install has been run
    
    def __post_init__(self):
        if not self.created_at:
            self.created_at = datetime.utcnow().isoformat()
        if not self.updated_at:
            self.updated_at = self.created_at
    
    def add_user_message(self, content: str) -> None:
        """Add a user message to both message formats."""
        self.messages.append({
            "role": "user",
            "content": content
        })
        self.chat_history.append(ChatMessage(
            role="user",
            content=content,
            timestamp=datetime.utcnow().isoformat()
        ))
        self.updated_at = datetime.utcnow().isoformat()
    
    def add_assistant_message(self, content: str) -> None:
        """Add an assistant summary message to chat history."""
        self.chat_history.append(ChatMessage(
            role="assistant",
            content=content,
            timestamp=datetime.utcnow().isoformat()
        ))
        self.updated_at = datetime.utcnow().isoformat()
    
    def get_game_path(self) -> Path:
        """Get game path as Path object."""
        return Path(self.game_path)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert session to dictionary for JSON serialization."""
        return {
            "game_id": self.game_id,
            "game_path": self.game_path,
            "messages": self.messages,
            "chat_history": [msg.to_dict() if isinstance(msg, ChatMessage) else msg for msg in self.chat_history],
            "original_prompt": self.original_prompt,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "npm_installed": self.npm_installed
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Session":
        """Create session from dictionary."""
        chat_history = [
            ChatMessage(**msg) if isinstance(msg, dict) else msg 
            for msg in data.get("chat_history", [])
        ]
        return cls(
            game_id=data["game_id"],
            game_path=data["game_path"],
            messages=data.get("messages", []),
            chat_history=chat_history,
            original_prompt=data.get("original_prompt", ""),
            created_at=data.get("created_at", ""),
            updated_at=data.get("updated_at", ""),
            npm_installed=data.get("npm_installed", False)
        )


class SessionStore:
    """
    File-based session storage co-located with game files.
    Each game has a session.json file in its directory.
    """
    
    def __init__(self, generated_games_dir: str):
        """
        Initialize session store.
        
        Args:
            generated_games_dir: Path to generated games directory
        """
        self.generated_games_dir = Path(generated_games_dir).resolve()
    
    def _get_session_path(self, game_id: str) -> Path:
        """Get path to session.json for a game."""
        return self.generated_games_dir / game_id / "session.json"
    
    def create(self, game_id: str, game_path: Path) -> Session:
        """
        Create a new session for a game.
        
        Args:
            game_id: Unique game identifier
            game_path: Path to game directory
            
        Returns:
            New Session instance
        """
        session = Session(
            game_id=game_id,
            game_path=str(game_path)
        )
        self.save(session)
        logger.info(f"Created new session for game {game_id}")
        return session
    
    def load(self, game_id: str) -> Optional[Session]:
        """
        Load an existing session.
        
        Args:
            game_id: Game identifier
            
        Returns:
            Session if found, None otherwise
        """
        session_path = self._get_session_path(game_id)
        
        if not session_path.exists():
            logger.warning(f"Session file not found for game {game_id}")
            return None
        
        try:
            with open(session_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            session = Session.from_dict(data)
            logger.info(f"Loaded session for game {game_id} with {len(session.messages)} messages")
            return session
        except Exception as e:
            logger.error(f"Failed to load session for game {game_id}: {e}")
            return None
    
    def save(self, session: Session) -> bool:
        """
        Save session to disk.
        
        Args:
            session: Session to save
            
        Returns:
            True if successful
        """
        session_path = self._get_session_path(session.game_id)
        
        try:
            session_path.parent.mkdir(parents=True, exist_ok=True)
            with open(session_path, 'w', encoding='utf-8') as f:
                json.dump(session.to_dict(), f, indent=2, ensure_ascii=False)
            logger.debug(f"Saved session for game {session.game_id}")
            return True
        except Exception as e:
            logger.error(f"Failed to save session for game {session.game_id}: {e}")
            return False
    
    def exists(self, game_id: str) -> bool:
        """Check if a session exists for a game."""
        return self._get_session_path(game_id).exists()
    
    def delete(self, game_id: str) -> bool:
        """Delete a session (usually called when game is deleted)."""
        session_path = self._get_session_path(game_id)
        
        if session_path.exists():
            try:
                session_path.unlink()
                logger.info(f"Deleted session for game {game_id}")
                return True
            except Exception as e:
                logger.error(f"Failed to delete session for game {game_id}: {e}")
                return False
        return True





