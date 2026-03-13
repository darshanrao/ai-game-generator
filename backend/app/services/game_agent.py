"""
Game generation agent using Anthropic Tool Use API.
The LLM controls the flow by calling tools and seeing results.
Supports multi-file game generation with scenes, objects, and utilities.
Includes Context7 integration for Phaser 3 documentation lookup.
Supports session-based conversations for human-in-the-loop feedback.
"""
import logging
import os
import shutil
import time
from pathlib import Path
from typing import List, Dict, Any, Optional, AsyncGenerator
from dataclasses import dataclass
import httpx
from anthropic import Anthropic

from .tool_executor import ToolExecutor
from .session_store import Session

logger = logging.getLogger(__name__)


@dataclass
class AgentResult:
    """Result of agent execution."""
    success: bool
    turns: int
    game_url: Optional[str] = None
    error: Optional[str] = None
    assistant_message: Optional[str] = None  # Summary for chat history


# Tool definitions for Anthropic API
TOOLS = [
    {
        "name": "write_files",
        "description": "Write multiple files at once. Files are automatically placed in src/ directory. PREFERRED for creating new games.",
        "input_schema": {
            "type": "object",
            "properties": {
                "files": {
                    "type": "array",
                    "description": "List of files to write",
                    "items": {
                        "type": "object",
                        "properties": {
                            "path": {
                                "type": "string",
                                "description": "File path (auto-placed in src/). Use: 'main.ts', 'scenes/GameScene.ts', 'objects/Player.ts'"
                            },
                            "content": {
                                "type": "string",
                                "description": "Full file content"
                            }
                        },
                        "required": ["path", "content"]
                    }
                }
            },
            "required": ["files"]
        }
    },
    {
        "name": "get_phaser_docs",
        "description": "Search Phaser 3 documentation for code examples and best practices. Use this when stuck on how to implement a specific Phaser feature or when you encounter unexpected errors.",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "What to search for (e.g., 'overlap collision callback disable body', 'scene lifecycle create destroy', 'arcade physics sprite')"
                }
            },
            "required": ["query"]
        }
    },
    {
        "name": "write_file",
        "description": "Write a single TypeScript file. Files are automatically placed in src/ directory. Use for creating new files or complete rewrites.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "File path (auto-placed in src/). Use: 'main.ts', 'scenes/GameScene.ts', 'objects/Player.ts'"
                },
                "content": {
                    "type": "string",
                    "description": "The complete TypeScript code to write to the file"
                }
            },
            "required": ["path", "content"]
        }
    },
    {
        "name": "diff_edit",
        "description": "Apply surgical edits to a file using SEARCH/REPLACE blocks. Can apply multiple changes in ONE call - more efficient than multiple single edits. Each SEARCH block must match exactly. Format:\n\n<<<<<<< SEARCH\nold code to find\n=======\nnew code to replace with\n>>>>>>> REPLACE\n\nYou can include multiple SEARCH/REPLACE blocks in a single diff.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "File path (e.g., 'src/scenes/GameScene.ts')"
                },
                "diff": {
                    "type": "string",
                    "description": "One or more SEARCH/REPLACE blocks. Each block finds exact text and replaces it."
                }
            },
            "required": ["path", "diff"]
        }
    },
    {
        "name": "read_file",
        "description": "Read the contents of a file in the game project. Use this to check existing code or verify what was written.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Relative path to the file (e.g., 'src/main.ts')"
                }
            },
            "required": ["path"]
        }
    },
    {
        "name": "list_files_recursive",
        "description": "List all files in a directory recursively. Shows complete file tree. Use to see what source files exist.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Directory path to list (e.g., 'src')"
                }
            },
            "required": ["path"]
        }
    },
    {
        "name": "view_source_code_definitions_top_level",
        "description": "Parse source files and extract top-level definitions: classes, methods, functions, properties. Shows code structure without full content. Use to understand how files are organized.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Directory path to analyze (e.g., 'src')"
                }
            },
            "required": ["path"]
        }
    },
    {
        "name": "search_files",
        "description": "Search for a regex pattern across all source files. Returns matching lines with file path and line number. Use to find specific code or understand where things happen.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Directory to search in (e.g., 'src')"
                },
                "regex": {
                    "type": "string",
                    "description": "Regex pattern to search for (e.g., 'apple', 'spawnApple', 'this\\.physics')"
                },
                "file_pattern": {
                    "type": "string",
                    "description": "File glob pattern (default: '*.ts')"
                }
            },
            "required": ["path", "regex"]
        }
    },
    {
        "name": "run_build",
        "description": "Run npm build to compile the TypeScript game code. Returns build output including any compilation errors. Always run this after writing all your code to verify everything compiles correctly.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": []
        }
    },
    {
        "name": "run_playtest",
        "description": "Run headless browser test after successful build. Detects runtime errors: JS crashes, canvas not rendering, game freezes, missing assets (404s), and physics/state bugs. Call this AFTER run_build succeeds to verify the game actually works.",
        "input_schema": {
            "type": "object",
            "properties": {
                "duration": {
                    "type": "integer",
                    "description": "Seconds to run the game (default: 5). Longer for complex games.",
                    "default": 5
                }
            },
            "required": []
        }
    },
    {
        "name": "generate_asset",
        "description": "Generate multiple game assets (sprites, backgrounds, tiles) in parallel using AI. Submit ALL needed assets in ONE call - they are generated concurrently. Returns actual dimensions for use in game code. Call this BEFORE writing game code.",
        "input_schema": {
            "type": "object",
            "properties": {
                "assets": {
                    "type": "array",
                    "description": "List of assets to generate in parallel",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {
                                "type": "string",
                                "description": "Unique identifier (e.g., 'player', 'enemy', 'background')"
                            },
                            "prompt": {
                                "type": "string",
                                "description": "Visual description for AI generation (e.g., 'cute yellow cartoon bird side view')"
                            },
                            "filename": {
                                "type": "string",
                                "description": "Filename to save (e.g., 'bird.png', 'background.png')"
                            },
                            "type": {
                                "type": "string",
                                "enum": ["sprite", "background", "tile"],
                                "description": "Asset type: sprite (characters/objects), background (scene bg), tile (repeating)"
                            },
                            "width": {
                                "type": "integer",
                                "description": "Desired width in pixels (e.g., 64 for sprites, 800 for backgrounds)"
                            },
                            "height": {
                                "type": "integer",
                                "description": "Desired height in pixels (e.g., 64 for sprites, 600 for backgrounds)"
                            }
                        },
                        "required": ["id", "prompt", "filename", "width", "height"]
                    }
                }
            },
            "required": ["assets"]
        }
    },
    {
        "name": "prepare_game_assets",
        "description": "Use the Asset Sub-Agent to generate all game assets intelligently. Describe the game and what assets you need. The sub-agent will generate backgrounds, animated sprite sheets for characters, and static sprites for obstacles. Returns asset manifest with Phaser loading code. RECOMMENDED for complex games with animated characters.",
        "input_schema": {
            "type": "object",
            "properties": {
                "game_description": {
                    "type": "string",
                    "description": "Brief description of the game (e.g., 'Flappy Bird clone')"
                },
                "asset_requirements": {
                    "type": "string",
                    "description": "What assets are needed (e.g., 'bird character that flaps wings, green pipes, blue sky background')"
                },
                "visual_style": {
                    "type": "string",
                    "enum": ["pixel_art", "cartoon", "realistic"],
                    "description": "Art style for all assets (default: pixel_art)"
                }
            },
            "required": ["game_description", "asset_requirements"]
        }
    }
]

SYSTEM_PROMPT = """You are a Phaser 3 game developer agent. You create TypeScript games that compile and run without errors.

## Constraints
- Use TypeScript with proper types and exports
- Games run in browser via Vite bundler
- Create files in src/ directory
- ALWAYS add `import Phaser from 'phaser';` in every file that uses Phaser classes

## Tools

### Asset Generation
- prepare_game_assets(game_description, asset_requirements, visual_style): 
  RECOMMENDED for games with animated characters. Uses AI sub-agent to:
  - Generate animated sprite sheets (characters with walk/flap/attack animations)
  - Generate backgrounds
  - Generate static sprites (obstacles, platforms)
  Returns manifest with Phaser loading code.

- generate_asset(assets): Generate simple static assets in parallel. Use for basic games without animation needs.

### Code Understanding Tools
- list_files_recursive(path): List all source files recursively
- view_source_code_definitions_top_level(path): Extract class/method/property definitions from files - shows structure without full code
- search_files(path, regex): Search for pattern across all files - find where things happen
- read_file(path): Read full file contents

### Code Writing Tools  
- write_files(files): Create multiple files at once (PREFERRED for new games)
- write_file(path, content): Create/update a single file (for fixes)

### Build & Test
- run_build(): Compile TypeScript and check for errors
- run_playtest(duration): Test game in headless browser for runtime errors
- get_phaser_docs(query): Search Phaser 3 documentation (only if stuck)

## Workflow for NEW Games

1. ASSETS: Use prepare_game_assets() for games with animated characters
   - Describe the game and what assets you need
   - Sub-agent will create animated sprite sheets, backgrounds, static sprites
   - Use the returned manifest code in your Phaser scenes

2. PLAN: Think through your file structure:
   - What files do I need? (scenes, objects, utilities)
   - What depends on what? (imports between files)

3. IMPLEMENT: Use write_files() to create all files at once
   - Copy the loading code from asset manifest into preload()
   - Copy animation creation code into create()
   - Use sprites with this.add.sprite() or this.physics.add.sprite()
   - Set physics body size to match sprite dimensions

4. BUILD: Run run_build() to check for errors

5. FIX: If errors, read the problematic file, fix it, rebuild

6. TEST: Run run_playtest() after build succeeds

## Workflow for INVESTIGATING Issues (User Feedback)

When user reports a problem, follow this investigation protocol:

1. LIST: list_files_recursive('src') - see all source files
2. UNDERSTAND: view_source_code_definitions_top_level('src') - see class/method structure
3. SEARCH: search_files('src', 'keyword') - find where relevant code is
4. READ: read_file('path') - examine specific code in detail
5. FIX: write_file() to make targeted changes (don't rewrite everything)
6. VERIFY: run_build() + run_playtest()

IMPORTANT: Always investigate before fixing. Don't guess - find the actual code first.

## Asset Generation
Use generate_asset() to create visual assets. Call ONCE with all needed assets:

Example:
generate_asset({
  "assets": [
    {"id": "player", "prompt": "cartoon hero character side view", "filename": "player.png", "type": "sprite", "width": 64, "height": 64},
    {"id": "enemy", "prompt": "red slime monster", "filename": "enemy.png", "type": "sprite", "width": 48, "height": 48},
    {"id": "background", "prompt": "blue sky with clouds", "filename": "bg.png", "type": "background", "width": 800, "height": 600}
  ]
})

Then in code:
- preload(): this.load.image('player', 'assets/player.png');
- create(): this.player = this.physics.add.sprite(100, 300, 'player');
- Set body size: this.player.body.setSize(60, 60);

## Universal Principles

### State Management
- Reset ALL game state in create() - scenes can be restarted
- Initialize properties before using them in update()
- Don't rely on state persisting between scene restarts

### Physics Callbacks
- overlap/collide callbacks fire EVERY FRAME while objects touch
- Disable physics body immediately when an object should stop interacting
- Use flags or body.enable = false to prevent multiple triggers

### Documentation Usage
Use get_phaser_docs() ONLY when:
- You encounter a build error you don't understand
- You're stuck on how to implement a specific Phaser feature
- The playtest shows unexpected behavior

Do NOT call docs proactively - write code first, look up docs only if needed.

When done, provide a brief summary of what you created or changed.
"""


def _describe_tool(name: str, input_data: dict) -> str:
    """Map tool name + input to a human-readable description."""
    if name == "write_files":
        files = input_data.get("files", [])
        count = len(files)
        names = ", ".join(f.get("path", "") for f in files[:3])
        suffix = "..." if count > 3 else ""
        return f"Writing {count} file{'s' if count != 1 else ''}: {names}{suffix}"
    elif name == "write_file":
        return f"Writing file: {input_data.get('path', '')}"
    elif name == "diff_edit":
        return f"Editing file: {input_data.get('path', '')}"
    elif name == "read_file":
        return f"Reading file: {input_data.get('path', '')}"
    elif name == "list_files_recursive":
        return f"Listing files in: {input_data.get('path', '.')}"
    elif name == "search_files":
        return f"Searching for: {input_data.get('regex', '')}"
    elif name == "view_source_code_definitions_top_level":
        return f"Analyzing code structure in: {input_data.get('path', '.')}"
    elif name == "run_build":
        return "Compiling TypeScript"
    elif name == "run_playtest":
        return "Playtesting game"
    elif name == "get_phaser_docs":
        return f"Looking up Phaser docs: {input_data.get('query', '')}"
    elif name in ("generate_asset", "prepare_game_assets"):
        return "Generating game assets"
    return name.replace("_", " ").title()


class GameAgent:
    """
    Agent that generates Phaser 3 games using Anthropic Tool Use.
    
    The agent:
    1. Receives a game description or feedback
    2. Looks up relevant Phaser documentation (if needed)
    3. Creates/modifies files (scenes, objects, main.ts)
    4. Runs build to check for errors
    5. Fixes errors and retries until success
    
    Supports session-based conversations for iterative refinement.
    """

    def __init__(
        self, 
        api_key: str, 
        context7_api_key: Optional[str] = None, 
        nanobanana_api_key: Optional[str] = None,
        max_turns: int = 15
    ):
        """
        Initialize the game agent.

        Args:
            api_key: Anthropic API key
            context7_api_key: Context7 API key for documentation lookup
            nanobanana_api_key: NanoBanana/Gemini API key for asset generation
            max_turns: Maximum number of conversation turns (increased for multi-file)
        """
        if not api_key:
            raise ValueError("ANTHROPIC_API_KEY is required")
        
        self.api_key = api_key  # Store for sub-agent
        self.client = Anthropic(
            api_key=api_key,
            timeout=httpx.Timeout(600.0, connect=10.0),  # 10m total, 10s connect
        )
        self.model = os.getenv("CLAUDE_MODEL", "claude-sonnet-4-20250514")
        self.context7_api_key = context7_api_key
        self.nanobanana_api_key = nanobanana_api_key
        self.max_turns = max_turns

    @staticmethod
    def _cleanup_game_directory(game_path: Path) -> None:
        """Remove build artifacts, keeping only dist/ and session.json to minimize storage."""
        try:
            cleanup_dirs = ['node_modules', 'src', 'public']
            cleanup_files = ['package.json', 'package-lock.json', 'tsconfig.json', 'vite.config.ts']
            
            for dirname in cleanup_dirs:
                dirpath = game_path / dirname
                if dirpath.exists():
                    shutil.rmtree(dirpath)
                    logger.info(f"Cleanup: removed {dirname}/")
            
            for fname in cleanup_files:
                fpath = game_path / fname
                if fpath.exists():
                    fpath.unlink()
                    logger.info(f"Cleanup: removed {fname}")
                    
            logger.info(f"Post-build cleanup complete for {game_path.name}")
        except Exception as e:
            logger.warning(f"Post-build cleanup error (non-fatal): {e}")

    async def run(self, message: str, session: Session) -> AgentResult:
        """
        Run the agent with session context.

        Args:
            message: User's message (initial prompt or feedback)
            session: Session containing conversation history

        Returns:
            AgentResult with success status and game URL
        """
        game_path = session.get_game_path()
        
        # Initialize tool executor for this game
        executor = ToolExecutor(
            game_path, 
            context7_api_key=self.context7_api_key,
            nanobanana_api_key=self.nanobanana_api_key,
            anthropic_api_key=self.api_key  # For Asset Sub-Agent
        )
        
        # Run npm install only if not already done
        if not session.npm_installed:
            install_success = await executor.run_install()
            if not install_success:
                return AgentResult(
                    success=False,
                    turns=0,
                    error="Failed to install npm dependencies",
                    assistant_message="Failed to install npm dependencies."
                )
            session.npm_installed = True
        
        # Determine if this is a new game or refinement
        is_new_game = len(session.messages) == 0
        
        # Prepare user message based on context
        if is_new_game:
            user_content = f"Create this game: {message}\n\nPlan your file structure first, then use write_files() to create all files at once. Then run_build() to verify."
            session.original_prompt = message
        else:
            user_content = f"User feedback: {message}\n\nInvestigate the issue first:\n1. list_files_recursive('src') to see files\n2. view_source_code_definitions_top_level('src') to understand structure\n3. search_files('src', '<relevant keyword>') to find where the issue might be\n4. read_file() the relevant files\n5. Make targeted fixes with write_file()\n6. run_build() and run_playtest() to verify"
        
        # Add user message to session
        session.add_user_message(message)
        
        # Use session messages for conversation (append new user message in Anthropic format)
        messages = session.messages.copy()
        messages.append({"role": "user", "content": user_content})
        
        last_assistant_text = ""
        turns_used = 0

        for turn in range(self.max_turns):
            turns_used = turn + 1
            logger.info(f"Agent turn {turn + 1}/{self.max_turns}")

            try:
                # Call Claude with tools
                response = self.client.messages.create(
                    model=self.model,
                    max_tokens=8192,
                    system=SYSTEM_PROMPT,
                    tools=TOOLS,
                    messages=messages
                )

                logger.info(f"Response stop_reason: {response.stop_reason}")

                # Extract text from response for chat history
                for block in response.content:
                    if block.type == "text":
                        last_assistant_text = block.text

                # Check if LLM is done (no tool calls)
                if response.stop_reason == "end_turn":
                    # LLM finished - check if build was successful
                    if executor.last_build_success:
                        logger.info(f"Agent completed successfully in {turn + 1} turns")
                        
                        # Add assistant summary to session
                        session.add_assistant_message(last_assistant_text or "Game updated successfully.")
                        
                        # Save the Anthropic messages back to session
                        session.messages = messages
                        
                        # Clean up build artifacts to minimize storage
                        self._cleanup_game_directory(game_path)
                        
                        return AgentResult(
                            success=True,
                            turns=turn + 1,
                            game_url=f"/games/{game_path.name}/dist/index.html",
                            assistant_message=last_assistant_text or "Game updated successfully."
                        )
                    else:
                        # LLM thinks it's done but build didn't succeed
                        # Convert response.content to proper format
                        end_content = []
                        for block in response.content:
                            if block.type == "text":
                                end_content.append({"type": "text", "text": block.text})
                        
                        messages.append({
                            "role": "assistant",
                            "content": end_content if end_content else [{"type": "text", "text": "Done."}]
                        })
                        messages.append({
                            "role": "user",
                            "content": "The build has not succeeded yet. Please run run_build() to check for errors and fix any issues."
                        })
                        continue

                # Process tool calls
                tool_results = []
                assistant_content = []

                for block in response.content:
                    if block.type == "text":
                        assistant_content.append({
                            "type": "text",
                            "text": block.text
                        })
                    elif block.type == "tool_use":
                        assistant_content.append({
                            "type": "tool_use",
                            "id": block.id,
                            "name": block.name,
                            "input": block.input
                        })
                        
                        # Execute the tool
                        logger.info(f"Executing tool: {block.name}")
                        logger.debug(f"  [TOOL] {block.name}({list(block.input.keys()) if block.input else ''})")
                        result = await executor.execute(block.name, block.input)
                        logger.debug(f"  [RESULT] {result[:150].replace(chr(10), ' ')}")
                        
                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": result
                        })

                # Add assistant message and tool results to conversation
                messages.append({
                    "role": "assistant",
                    "content": assistant_content
                })
                
                if tool_results:
                    messages.append({
                        "role": "user",
                        "content": tool_results
                    })

            except Exception as e:
                logger.error(f"Agent error on turn {turn + 1}: {e}")
                session.add_assistant_message(f"Error: {str(e)}")
                session.messages = messages
                return AgentResult(
                    success=False,
                    turns=turn + 1,
                    error=str(e),
                    assistant_message=f"An error occurred: {str(e)}"
                )

        # Max turns reached
        logger.warning(f"Agent reached max turns ({self.max_turns}) without success")
        session.add_assistant_message(f"Reached maximum turns ({self.max_turns}) without completing successfully.")
        session.messages = messages
        return AgentResult(
            success=False,
            turns=self.max_turns,
            error=f"Max turns ({self.max_turns}) reached without successful build",
            assistant_message=f"Reached maximum turns ({self.max_turns}). The game may be partially complete."
        )

    async def run_stream(self, message: str, session: Session) -> AsyncGenerator[Dict[str, Any], None]:
        """
        Same as run() but yields SSE event dicts at each step for real-time UI updates.
        """
        game_path = session.get_game_path()

        executor = ToolExecutor(
            game_path,
            context7_api_key=self.context7_api_key,
            nanobanana_api_key=self.nanobanana_api_key,
            anthropic_api_key=self.api_key
        )

        if not session.npm_installed:
            install_success = await executor.run_install()
            if not install_success:
                yield {"type": "error", "message": "Failed to install npm dependencies"}
                return
            session.npm_installed = True

        is_new_game = len(session.messages) == 0

        if is_new_game:
            user_content = f"Create this game: {message}\n\nPlan your file structure first, then use write_files() to create all files at once. Then run_build() to verify."
            session.original_prompt = message
        else:
            user_content = f"User feedback: {message}\n\nInvestigate the issue first:\n1. list_files_recursive('src') to see files\n2. view_source_code_definitions_top_level('src') to understand structure\n3. search_files('src', '<relevant keyword>') to find where the issue might be\n4. read_file() the relevant files\n5. Make targeted fixes with write_file()\n6. run_build() and run_playtest() to verify"

        session.add_user_message(message)

        messages = session.messages.copy()
        messages.append({"role": "user", "content": user_content})

        last_assistant_text = ""
        game_id = game_path.name

        for turn in range(self.max_turns):
            yield {"type": "turn_start", "turn": turn + 1, "max_turns": self.max_turns}
            logger.info(f"[stream] Agent turn {turn + 1}/{self.max_turns}")

            try:
                response = self.client.messages.create(
                    model=self.model,
                    max_tokens=8192,
                    system=SYSTEM_PROMPT,
                    tools=TOOLS,
                    messages=messages
                )

                for block in response.content:
                    if block.type == "text":
                        last_assistant_text = block.text

                if response.stop_reason == "end_turn":
                    if executor.last_build_success:
                        session.add_assistant_message(last_assistant_text or "Game updated successfully.")
                        session.messages = messages
                        game_url = f"/games/{game_id}/dist/index.html"
                        # Build chat_history for done event
                        chat_messages = [
                            {"role": msg.role, "content": msg.content, "timestamp": msg.timestamp}
                            if hasattr(msg, 'role') else msg
                            for msg in session.chat_history
                        ]
                        yield {
                            "type": "agent_message",
                            "content": last_assistant_text or "Game updated successfully."
                        }
                        # Clean up build artifacts to minimize storage
                        self._cleanup_game_directory(game_path)
                        yield {
                            "type": "done",
                            "game_id": game_id,
                            "game_url": game_url,
                            "status": "success",
                            "turns": turn + 1,
                            "messages": chat_messages
                        }
                        return
                    else:
                        end_content = []
                        for block in response.content:
                            if block.type == "text":
                                end_content.append({"type": "text", "text": block.text})
                        messages.append({
                            "role": "assistant",
                            "content": end_content if end_content else [{"type": "text", "text": "Done."}]
                        })
                        messages.append({
                            "role": "user",
                            "content": "The build has not succeeded yet. Please run run_build() to check for errors and fix any issues."
                        })
                        continue

                # Process tool calls
                tool_results = []
                assistant_content = []

                for block in response.content:
                    if block.type == "text":
                        assistant_content.append({"type": "text", "text": block.text})
                    elif block.type == "tool_use":
                        assistant_content.append({
                            "type": "tool_use",
                            "id": block.id,
                            "name": block.name,
                            "input": block.input
                        })

                        yield {
                            "type": "tool_call",
                            "turn": turn + 1,
                            "tool_name": block.name,
                            "tool_use_id": block.id,
                            "description": _describe_tool(block.name, block.input)
                        }

                        start = time.time()
                        result = await executor.execute(block.name, block.input)
                        duration_ms = int((time.time() - start) * 1000)

                        # Stream build log lines individually
                        if block.name == "run_build":
                            for line in result.split('\n'):
                                if line.strip():
                                    yield {"type": "build_log", "line": line}

                        success = "error" not in result.lower()[:50]
                        yield {
                            "type": "tool_result",
                            "turn": turn + 1,
                            "tool_name": block.name,
                            "tool_use_id": block.id,
                            "success": success,
                            "preview": result[:120].replace('\n', ' '),
                            "duration_ms": duration_ms
                        }

                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": result
                        })

                messages.append({"role": "assistant", "content": assistant_content})
                if tool_results:
                    messages.append({"role": "user", "content": tool_results})

            except Exception as e:
                logger.error(f"[stream] Agent error on turn {turn + 1}: {e}")
                session.add_assistant_message(f"Error: {str(e)}")
                session.messages = messages
                yield {"type": "error", "message": str(e)}
                return

        # Max turns reached
        logger.warning(f"[stream] Agent reached max turns ({self.max_turns})")
        session.add_assistant_message(f"Reached maximum turns ({self.max_turns}) without completing successfully.")
        session.messages = messages
        yield {
            "type": "error",
            "message": f"Max turns ({self.max_turns}) reached without successful build"
        }
