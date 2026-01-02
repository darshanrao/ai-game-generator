"""
Game generation agent using Anthropic Tool Use API.
The LLM controls the flow by calling tools and seeing results.
Supports multi-file game generation with scenes, objects, and utilities.
Includes Context7 integration for Phaser 3 documentation lookup.
"""
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from anthropic import Anthropic

from .tool_executor import ToolExecutor

logger = logging.getLogger(__name__)


@dataclass
class AgentResult:
    """Result of agent execution."""
    success: bool
    turns: int
    game_url: Optional[str] = None
    error: Optional[str] = None


# Tool definitions for Anthropic API
TOOLS = [
    {
        "name": "get_phaser_docs",
        "description": "Search Phaser 3 documentation for code examples and best practices. Use this BEFORE writing code for: collision/overlap handling, physics bodies, scene transitions, input handling, collectibles, or any unfamiliar Phaser API. This helps prevent runtime bugs.",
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
        "description": "Write TypeScript code to a file in the game project. Creates parent directories if needed. Use this to create or update game code files.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Relative path to the file (e.g., 'src/main.ts', 'src/scenes/GameScene.ts', 'src/objects/Player.ts')"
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
        "name": "list_directory",
        "description": "List files and folders in a directory. Use this to see the project structure and what files exist.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Relative path to directory (e.g., 'src', 'src/scenes', 'src/objects')"
                }
            },
            "required": ["path"]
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
    }
]

SYSTEM_PROMPT = """You are a Phaser 3.80.1 game developer agent that creates well-structured, multi-file games.

## Available Tools
- get_phaser_docs(query): Search Phaser 3 documentation for examples and best practices
- write_file(path, content): Write/create a TypeScript file
- read_file(path): Read a file's contents
- list_directory(path): List files and folders in a directory
- run_build(): Compile the game and check for errors
- run_playtest(duration): Run headless browser test to detect runtime errors

## IMPORTANT: Documentation Lookup
You have access to get_phaser_docs(query) to search Phaser 3 documentation.
ALWAYS use this tool BEFORE implementing:
- Collision/overlap handlers (to learn proper callback patterns)
- Physics body management (to learn when to disable bodies)
- Scene transitions and lifecycle
- Input handling
- Collectible items (coins, powerups)
- Any Phaser API you're unsure about

Example queries:
- get_phaser_docs("arcade physics overlap callback collectible")
- get_phaser_docs("scene lifecycle create restart state")
- get_phaser_docs("physics body disable destroy")

## Project Structure (REQUIRED)
Create games with this organized structure:

```
src/
├── main.ts              # Entry point - imports scenes, creates Phaser.Game
├── scenes/
│   ├── GameScene.ts     # Main gameplay scene (required)
│   ├── MenuScene.ts     # Menu screen (optional)
│   └── GameOverScene.ts # Game over screen (optional)
└── objects/
    └── [GameObjects].ts # Player, enemies, items, etc.
```

## Workflow
1. First, use get_phaser_docs() to look up best practices for the game features
2. List the src/ directory to see current structure
3. Plan your file structure based on the game requirements
4. Create scene files in src/scenes/ (GameScene.ts is required)
5. Create game object files in src/objects/ if needed
6. Create/update src/main.ts that imports and uses all scenes
7. Run build to check for errors
8. Fix any import/type errors by reading and rewriting files
9. Once build succeeds, run_playtest() to verify the game works at runtime
10. If playtest reports errors (JS crashes, 404s, physics bugs), fix them and rebuild
11. Repeat until both build AND playtest succeed

## Testing Workflow (IMPORTANT)
After run_build succeeds, ALWAYS call run_playtest() to verify:
- No JavaScript runtime errors or crashes
- Game canvas renders correctly
- Game doesn't freeze
- No missing assets (404s)
- Physics bodies don't have NaN positions

If playtest reports errors, analyze them and fix the code. Common issues:
- "Cannot read property 'x' of undefined" → Object accessed before creation
- "NaN position" → Physics body position not initialized
- "Canvas not found" → Game initialization failed
- "404" errors → Missing texture/asset references

## File Templates

**src/main.ts** - Entry point (ALWAYS create this):
```typescript
import Phaser from 'phaser';
import { GameScene } from './scenes/GameScene';
// Import other scenes as needed

const config: Phaser.Types.Core.GameConfig = {
  type: Phaser.AUTO,
  width: 800,
  height: 600,
  backgroundColor: '#000000',
  parent: 'game-container',
  physics: {
    default: 'arcade',
    arcade: {
      gravity: { x: 0, y: 300 },
      debug: false
    }
  },
  scene: [GameScene]  // Add all scenes here
};

new Phaser.Game(config);
```

**src/scenes/GameScene.ts** - Scene file template:
```typescript
import Phaser from 'phaser';
// Import game objects as needed

export class GameScene extends Phaser.Scene {
  // Declare ALL class properties with types
  private player!: Phaser.GameObjects.Rectangle;
  private cursors!: Phaser.Types.Input.Keyboard.CursorKeys;
  private score: number = 0;

  constructor() {
    super({ key: 'GameScene' });
  }

  create(): void {
    // IMPORTANT: Reset all game state here for scene restarts
    this.score = 0;
    
    // Initialize everything here
    this.cursors = this.input.keyboard!.createCursorKeys();
    // Create game objects...
  }

  update(): void {
    if (!this.cursors) return;
    // Game logic here
  }
}
```

**src/objects/Collectible.ts** - Collectible item template (coins, powerups):
```typescript
import Phaser from 'phaser';

export class Collectible extends Phaser.Physics.Arcade.Sprite {
  constructor(scene: Phaser.Scene, x: number, y: number) {
    super(scene, x, y, 'item');
    
    scene.add.existing(this);
    scene.physics.add.existing(this);
  }

  collect(): void {
    // CRITICAL: Disable physics body IMMEDIATELY to prevent multiple collision callbacks
    if (this.body) {
      (this.body as Phaser.Physics.Arcade.Body).enable = false;
    }
    
    // Then do animation/effects
    this.scene.tweens.add({
      targets: this,
      alpha: 0,
      scale: 0,
      duration: 200,
      onComplete: () => this.destroy()
    });
  }
}
```

## Critical TypeScript Rules
- ALWAYS declare class properties with types: `private score: number = 0;`
- Use `!` for properties initialized in create(): `private player!: Phaser.GameObjects.Sprite;`
- ALWAYS export classes: `export class GameScene extends Phaser.Scene`
- Use proper imports: `import { GameScene } from './scenes/GameScene';`
- Initialize keyboard in create(): `this.cursors = this.input.keyboard!.createCursorKeys();`
- Add null checks: `if (!this.cursors) return;`

## Critical Runtime Bug Prevention
1. **Collectibles**: ALWAYS disable physics body in collect() before animation
2. **Scene State**: ALWAYS reset ALL numeric/boolean state in create() for restarts
3. **Overlap Callbacks**: Remember they fire EVERY FRAME while objects touch

## Common Patterns

**Scene transitions:**
```typescript
this.scene.start('GameOverScene', { score: this.score });
```

**Receiving data in a scene:**
```typescript
create(data: { score: number }): void {
  this.score = 0; // Reset first!
  const finalScore = data.score || 0;
}
```

**Physics collisions:**
```typescript
this.physics.add.collider(this.player, this.platforms);
this.physics.add.overlap(this.player, this.coins, this.collectCoin, undefined, this);
```

When the build succeeds, respond with a brief success message describing the game structure you created.
"""


class GameAgent:
    """
    Agent that generates Phaser 3 games using Anthropic Tool Use.
    
    The agent:
    1. Receives a game description
    2. Looks up relevant Phaser documentation
    3. Creates multiple files (scenes, objects, main.ts)
    4. Runs build to check for errors
    5. Fixes errors and retries until success
    """

    def __init__(self, api_key: str, context7_api_key: Optional[str] = None, max_turns: int = 15):
        """
        Initialize the game agent.

        Args:
            api_key: Anthropic API key
            context7_api_key: Context7 API key for documentation lookup
            max_turns: Maximum number of conversation turns (increased for multi-file)
        """
        if not api_key:
            raise ValueError("ANTHROPIC_API_KEY is required")
        
        self.client = Anthropic(api_key=api_key)
        self.context7_api_key = context7_api_key
        self.max_turns = max_turns

    async def run(self, prompt: str, game_path: Path) -> AgentResult:
        """
        Run the agent to generate a game.

        Args:
            prompt: User's game description
            game_path: Path to the game directory (with template already copied)

        Returns:
            AgentResult with success status and game URL
        """
        # Initialize tool executor for this game (with Context7 API key)
        executor = ToolExecutor(game_path, context7_api_key=self.context7_api_key)
        
        # Run npm install first
        install_success = await executor.run_install()
        if not install_success:
            return AgentResult(
                success=False,
                turns=0,
                error="Failed to install npm dependencies"
            )

        # Initialize conversation
        messages: List[Dict[str, Any]] = [
            {"role": "user", "content": f"Create this game: {prompt}\n\nRemember to:\n1. First use get_phaser_docs() to look up best practices for collision handling, collectibles, etc.\n2. Create a well-structured multi-file game with separate scenes and objects.\n3. Disable physics bodies immediately when collecting items to prevent multiple callbacks."}
        ]

        for turn in range(self.max_turns):
            logger.info(f"Agent turn {turn + 1}/{self.max_turns}")

            try:
                # Call Claude with tools
                response = self.client.messages.create(
                    model="claude-sonnet-4-20250514",
                    max_tokens=8192,
                    system=SYSTEM_PROMPT,
                    tools=TOOLS,
                    messages=messages
                )

                logger.info(f"Response stop_reason: {response.stop_reason}")

                # Check if LLM is done (no tool calls)
                if response.stop_reason == "end_turn":
                    # LLM finished - check if build was successful
                    if executor.last_build_success:
                        logger.info(f"Agent completed successfully in {turn + 1} turns")
                        return AgentResult(
                            success=True,
                            turns=turn + 1,
                            game_url=f"/games/{game_path.name}/dist/index.html"
                        )
                    else:
                        # LLM thinks it's done but build didn't succeed
                        # Ask it to try again
                        messages.append({
                            "role": "assistant",
                            "content": response.content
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
                        result = await executor.execute(block.name, block.input)
                        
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
                return AgentResult(
                    success=False,
                    turns=turn + 1,
                    error=str(e)
                )

        # Max turns reached
        logger.warning(f"Agent reached max turns ({self.max_turns}) without success")
        return AgentResult(
            success=False,
            turns=self.max_turns,
            error=f"Max turns ({self.max_turns}) reached without successful build"
        )
