"""
Asset Sub-Agent for game asset generation.
A specialized agent that handles all visual asset generation using Claude.
Called by the Main Game Agent via the prepare_game_assets tool.
"""
import logging
import json
from pathlib import Path
from typing import Dict, Any, Optional
from dataclasses import dataclass
from anthropic import Anthropic

from .asset_tool_executor import AssetToolExecutor

logger = logging.getLogger(__name__)


@dataclass
class AssetAgentResult:
    """Result of asset sub-agent execution."""
    success: bool
    turns: int
    manifest: Dict[str, Any]
    summary: str
    error: Optional[str] = None


# Tool definitions for the Asset Sub-Agent
ASSET_TOOLS = [
    {
        "name": "generate_background",
        "description": "Generate a background image for the game scene. Use for sky, ground, environments, etc.",
        "input_schema": {
            "type": "object",
            "properties": {
                "id": {
                    "type": "string",
                    "description": "Unique identifier (e.g., 'background', 'sky', 'ground')"
                },
                "description": {
                    "type": "string",
                    "description": "Visual description of the background (e.g., 'blue sky with fluffy white clouds')"
                },
                "width": {
                    "type": "integer",
                    "description": "Width in pixels (default: 800)",
                    "default": 800
                },
                "height": {
                    "type": "integer",
                    "description": "Height in pixels (default: 600)",
                    "default": 600
                }
            },
            "required": ["id", "description"]
        }
    },
    {
        "name": "generate_sprite_sheet",
        "description": "Generate an animated sprite sheet with consistent style across all frames. Use for characters that need to animate (player, enemies, moving objects).",
        "input_schema": {
            "type": "object",
            "properties": {
                "id": {
                    "type": "string",
                    "description": "Unique identifier (e.g., 'player', 'bird', 'enemy')"
                },
                "description": {
                    "type": "string",
                    "description": "Visual description of the character (e.g., 'yellow cartoon bird with orange beak')"
                },
                "animations": {
                    "type": "object",
                    "description": "Map of animation names to frame descriptions. Example: {\"flap\": [\"wings up\", \"wings middle\", \"wings down\"]}",
                    "additionalProperties": {
                        "type": "array",
                        "items": {"type": "string"}
                    }
                },
                "frame_width": {
                    "type": "integer",
                    "description": "Width of each frame in pixels (default: 64)",
                    "default": 64
                },
                "frame_height": {
                    "type": "integer",
                    "description": "Height of each frame in pixels (default: 64)",
                    "default": 64
                }
            },
            "required": ["id", "description", "animations"]
        }
    },
    {
        "name": "generate_static_sprite",
        "description": "Generate static (non-animated) sprites. Use for obstacles, platforms, collectibles, and other non-moving objects.",
        "input_schema": {
            "type": "object",
            "properties": {
                "sprites": {
                    "type": "array",
                    "description": "List of sprites to generate",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {
                                "type": "string",
                                "description": "Unique identifier"
                            },
                            "description": {
                                "type": "string",
                                "description": "Visual description"
                            },
                            "width": {
                                "type": "integer",
                                "description": "Width in pixels",
                                "default": 64
                            },
                            "height": {
                                "type": "integer",
                                "description": "Height in pixels",
                                "default": 64
                            }
                        },
                        "required": ["id", "description"]
                    }
                }
            },
            "required": ["sprites"]
        }
    },
    {
        "name": "modify_asset",
        "description": "Modify an existing asset using AI editing. Use for color changes, style tweaks, or refinements. Maintains style consistency.",
        "input_schema": {
            "type": "object",
            "properties": {
                "asset_id": {
                    "type": "string",
                    "description": "ID of the asset to modify (e.g., 'bird', 'pipe')"
                },
                "modification": {
                    "type": "string",
                    "description": "What to change (e.g., 'change color to blue', 'add a hat', 'make it look angry')"
                }
            },
            "required": ["asset_id", "modification"]
        }
    },
    {
        "name": "list_assets",
        "description": "List all existing assets in the game's asset directory. Use to check what assets already exist before generating or modifying.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": []
        }
    }
]

ASSET_SYSTEM_PROMPT = """You are an Asset Generation Specialist for 2D games.
Your job is to analyze game requirements and generate appropriate visual assets.

## Your Tools
- generate_background: Create scene backgrounds (sky, ground, environments)
- generate_sprite_sheet: Create animated characters with multiple frames
- generate_static_sprite: Create non-animated objects (obstacles, platforms, items)
- modify_asset: Edit existing assets (color changes, style tweaks)
- list_assets: Check what assets already exist

## Decision Guide - Creating New Assets
- Characters that move/animate (player, enemies) → use generate_sprite_sheet
- Scene backgrounds (sky, environment) → use generate_background
- Static objects (obstacles, platforms, collectibles) → use generate_static_sprite

## Decision Guide - Modifying Existing Assets
- Color changes, style tweaks, refinements → use modify_asset
- If user specifically asks to change something about an existing asset, use modify_asset
- If asset doesn't exist, generate it first

## Workflow
1. First, use list_assets to see what already exists
2. Analyze the request to determine what's needed
3. Generate or modify assets as appropriate
4. When done, summarize what was created/modified

## Style Consistency
- All assets for one game should use the same visual style
- Maintain consistent color palette across assets
- When modifying, preserve the original style unless asked to change it

## Animation Guidelines
For sprite sheets, plan appropriate animations:
- Flying characters: "flap" animation with wings up/middle/down
- Walking characters: "walk" animation with leg positions
- Enemies: "idle" and "attack" animations
- Use 3-4 frames for smooth animations

## Output
After generating all assets, provide a summary of:
- What assets were created/modified
- The file paths for each asset
- How to load them in Phaser code

Be efficient - generate all needed assets in as few tool calls as possible.
"""


class AssetSubAgent:
    """
    Asset Sub-Agent that generates and modifies game assets.
    
    This agent is called by the Main Game Agent via the prepare_game_assets tool.
    It has its own Claude API call with specialized prompts for asset generation.
    """

    def __init__(
        self,
        anthropic_api_key: str,
        gemini_api_key: str,
        max_turns: int = 5
    ):
        """
        Initialize the asset sub-agent.

        Args:
            anthropic_api_key: Anthropic API key for Claude
            gemini_api_key: Google Gemini API key for image generation
            max_turns: Maximum number of conversation turns (default: 5)
        """
        if not anthropic_api_key:
            raise ValueError("ANTHROPIC_API_KEY is required")
        if not gemini_api_key:
            raise ValueError("GEMINI_API_KEY is required for asset generation")
        
        self.client = Anthropic(api_key=anthropic_api_key)
        self.gemini_api_key = gemini_api_key
        self.max_turns = max_turns

    async def run(
        self,
        request: str,
        assets_path: Path,
        visual_style: str = "pixel_art"
    ) -> AssetAgentResult:
        """
        Run the asset sub-agent to generate/modify assets.

        Args:
            request: Description of what assets are needed or what to modify
            assets_path: Path to save generated assets
            visual_style: Art style for assets (pixel_art, cartoon, realistic)

        Returns:
            AssetAgentResult with manifest and summary
        """
        logger.info(f"Asset Sub-Agent starting: {request[:100]}...")
        
        # Initialize tool executor for this session
        executor = AssetToolExecutor(assets_path, self.gemini_api_key)
        
        # Prepare the initial message with context
        user_message = f"""Game asset request: {request}

Visual style: {visual_style}

Please analyze what assets are needed and generate them. Start by checking what assets already exist with list_assets."""

        messages = [{"role": "user", "content": user_message}]
        
        last_summary = ""
        turns_used = 0

        for turn in range(self.max_turns):
            turns_used = turn + 1
            logger.info(f"Asset Sub-Agent turn {turn + 1}/{self.max_turns}")

            try:
                # Call Claude with asset-specific tools
                response = self.client.messages.create(
                    model="claude-sonnet-4-20250514",
                    max_tokens=4096,
                    system=ASSET_SYSTEM_PROMPT,
                    tools=ASSET_TOOLS,
                    messages=messages
                )

                logger.info(f"Response stop_reason: {response.stop_reason}")

                # Extract text from response
                for block in response.content:
                    if block.type == "text":
                        last_summary = block.text

                # Check if agent is done (no tool calls)
                if response.stop_reason == "end_turn":
                    logger.info(f"Asset Sub-Agent completed in {turn + 1} turns")
                    
                    return AssetAgentResult(
                        success=True,
                        turns=turn + 1,
                        manifest=executor.get_manifest(),
                        summary=last_summary
                    )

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
                        logger.info(f"Executing asset tool: {block.name}")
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
                logger.error(f"Asset Sub-Agent error on turn {turn + 1}: {e}")
                return AssetAgentResult(
                    success=False,
                    turns=turn + 1,
                    manifest=executor.get_manifest(),
                    summary=f"Error: {str(e)}",
                    error=str(e)
                )

        # Max turns reached
        logger.warning(f"Asset Sub-Agent reached max turns ({self.max_turns})")
        return AssetAgentResult(
            success=True,  # May have generated some assets
            turns=self.max_turns,
            manifest=executor.get_manifest(),
            summary=last_summary or "Completed asset generation (max turns reached)",
            error=f"Reached max turns ({self.max_turns})"
        )


def format_manifest_for_main_agent(manifest: Dict[str, Any]) -> str:
    """
    Format the asset manifest as a readable string for the main agent.
    
    Args:
        manifest: Dict of asset metadata
        
    Returns:
        Formatted string with asset info and Phaser loading code
    """
    if not manifest:
        return "No assets were generated."
    
    lines = ["=== ASSET MANIFEST ===", ""]
    
    # Categorize assets
    spritesheets = {k: v for k, v in manifest.items() if v.get("type") == "spritesheet"}
    images = {k: v for k, v in manifest.items() if v.get("type") == "image"}
    
    # List sprite sheets
    if spritesheets:
        lines.append("SPRITE SHEETS (animated):")
        for asset_id, data in spritesheets.items():
            lines.append(f"  {asset_id}:")
            lines.append(f"    path: {data['path']}")
            lines.append(f"    frameSize: {data['frameWidth']}x{data['frameHeight']}")
            lines.append(f"    frames: {data['frameCount']}")
            if data.get('animations'):
                lines.append(f"    animations: {list(data['animations'].keys())}")
        lines.append("")
    
    # List images
    if images:
        lines.append("IMAGES (static):")
        for asset_id, data in images.items():
            lines.append(f"  {asset_id}: {data['path']} ({data.get('width', '?')}x{data.get('height', '?')})")
        lines.append("")
    
    # Generate Phaser loading code
    lines.append("PHASER LOADING CODE:")
    lines.append("// In preload():")
    
    for asset_id, data in images.items():
        lines.append(f"this.load.image('{asset_id}', '{data['path']}');")
    
    for asset_id, data in spritesheets.items():
        lines.append(f"this.load.spritesheet('{asset_id}', '{data['path']}', {{")
        lines.append(f"  frameWidth: {data['frameWidth']},")
        lines.append(f"  frameHeight: {data['frameHeight']}")
        lines.append(f"}});")
    
    # Generate animation code for sprite sheets
    if spritesheets:
        lines.append("")
        lines.append("// In create() - animations:")
        for asset_id, data in spritesheets.items():
            if data.get('animations'):
                for anim_name, anim_data in data['animations'].items():
                    lines.append(f"this.anims.create({{")
                    lines.append(f"  key: '{anim_name}',")
                    lines.append(f"  frames: this.anims.generateFrameNumbers('{asset_id}', {{ frames: {anim_data['frames']} }}),")
                    lines.append(f"  frameRate: {anim_data['frameRate']},")
                    lines.append(f"  repeat: {anim_data['repeat']}")
                    lines.append(f"}});")
    
    return "\n".join(lines)




