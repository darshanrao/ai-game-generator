"""
Game generation agent using Anthropic Tool Use API.
The LLM controls the flow by calling tools and seeing results.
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
        "name": "write_file",
        "description": "Write TypeScript code to a file in the game project. Use this to create or update game code.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Relative path to the file (e.g., 'src/game.ts')"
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
        "name": "run_build",
        "description": "Run npm build to compile the TypeScript game code. Returns build output including any compilation errors. Always run this after writing code to verify it compiles correctly.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": []
        }
    }
]

SYSTEM_PROMPT = """You are a Phaser 3.80.1 game developer agent.

Your task: Generate a working game based on the user's description.

You have these tools:
- write_file(path, content): Write code to a file
- run_build(): Compile the game and check for errors

## Workflow
1. Write the complete game code to src/game.ts
2. Run the build to check for errors
3. If there are errors, analyze them carefully and write corrected code
4. Repeat until the build succeeds

## Game Requirements
The game MUST:
- Use Phaser 3.80.1 with TypeScript
- Be a complete, self-contained single file at src/game.ts
- Include proper TypeScript types for ALL class properties
- Initialize keyboard input in create() method, never in constructor
- Use 800x600 canvas size
- Include the Phaser.Game instantiation at the end

## Critical TypeScript Rules
- Declare all class properties with types: `private score: number = 0;`
- Use non-null assertion `!` only when certain the value exists
- Use `this.input.keyboard!.createCursorKeys()` for keyboard setup
- Add null checks before using input: `if (!this.cursors) return;`

## Code Structure
```typescript
import Phaser from 'phaser';

class GameScene extends Phaser.Scene {
  // Declare ALL properties with types
  private player!: Phaser.GameObjects.Sprite;
  private cursors!: Phaser.Types.Input.Keyboard.CursorKeys;
  
  constructor() {
    super({ key: 'GameScene' });
  }
  
  create(): void {
    // Initialize everything here
    this.cursors = this.input.keyboard!.createCursorKeys();
  }
  
  update(): void {
    // Game logic here
    if (!this.cursors) return;
  }
}

const config: Phaser.Types.Core.GameConfig = {
  type: Phaser.AUTO,
  width: 800,
  height: 600,
  backgroundColor: '#000000',
  parent: 'game-container',
  scene: [GameScene]
};

new Phaser.Game(config);
```

When the build succeeds, respond with a brief success message (no more tool calls needed).
"""


class GameAgent:
    """
    Agent that generates Phaser 3 games using Anthropic Tool Use.
    
    The agent:
    1. Receives a game description
    2. Writes code using write_file tool
    3. Runs build using run_build tool
    4. Fixes errors and retries until success
    """

    def __init__(self, api_key: str, max_turns: int = 10):
        """
        Initialize the game agent.

        Args:
            api_key: Anthropic API key
            max_turns: Maximum number of conversation turns
        """
        if not api_key:
            raise ValueError("ANTHROPIC_API_KEY is required")
        
        self.client = Anthropic(api_key=api_key)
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
        # Initialize tool executor for this game
        executor = ToolExecutor(game_path)
        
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
            {"role": "user", "content": f"Create this game: {prompt}"}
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

