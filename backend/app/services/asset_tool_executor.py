"""
Tool executor for the Asset Sub-Agent.
Handles execution of generate_background, generate_sprite_sheet, 
generate_static_sprite, and modify_asset tools.
"""
import logging
from pathlib import Path
from typing import Dict, Any, List

from .asset_generator import AssetGenerator

logger = logging.getLogger(__name__)


class AssetToolExecutor:
    """Executes tools called by the Asset Sub-Agent."""

    def __init__(self, assets_path: Path, api_key: str):
        """
        Initialize the asset tool executor.

        Args:
            assets_path: Path to save generated assets (e.g., game_path/public/assets)
            api_key: Google Gemini API key for asset generation
        """
        self.assets_path = assets_path
        self.api_key = api_key
        self.generator = AssetGenerator(api_key)
        
        # Ensure assets directory exists
        self.assets_path.mkdir(parents=True, exist_ok=True)
        
        # Track generated assets for manifest
        self.generated_assets: Dict[str, Dict] = {}

    async def execute(self, tool_name: str, tool_input: Dict[str, Any]) -> str:
        """
        Execute a tool and return the result.

        Args:
            tool_name: Name of the tool to execute
            tool_input: Input parameters for the tool

        Returns:
            String result of the tool execution
        """
        if tool_name == "generate_background":
            return await self._generate_background(tool_input)
        elif tool_name == "generate_sprite_sheet":
            return await self._generate_sprite_sheet(tool_input)
        elif tool_name == "generate_static_sprite":
            return await self._generate_static_sprite(tool_input)
        elif tool_name == "modify_asset":
            return await self._modify_asset(tool_input)
        elif tool_name == "list_assets":
            return self._list_assets()
        else:
            return f"Unknown tool: {tool_name}"

    async def _generate_background(self, params: Dict[str, Any]) -> str:
        """
        Generate a background image.
        
        Args:
            params: {
                "id": "background",
                "description": "blue sky with fluffy white clouds",
                "width": 800,
                "height": 600
            }
        """
        asset_id = params.get("id", "background")
        description = params["description"]
        width = params.get("width", 800)
        height = params.get("height", 600)
        
        logger.info(f"Generating background '{asset_id}': {description[:50]}...")
        
        # Use generate_batch for single background
        assets = [{
            "id": asset_id,
            "prompt": description,
            "filename": f"{asset_id}.png",
            "type": "background",
            "width": width,
            "height": height
        }]
        
        results = await self.generator.generate_batch(assets, self.assets_path)
        result = results[0]
        
        if result.get("status") == "success":
            # Track the generated asset
            self.generated_assets[asset_id] = {
                "type": "image",
                "path": f"assets/{result['filename']}",
                "width": width,
                "height": height
            }
            
            return (
                f"✓ Generated background '{asset_id}'\n"
                f"  Path: assets/{result['filename']}\n"
                f"  Size: {width}x{height}\n\n"
                f"Load in Phaser:\n"
                f"  this.load.image('{asset_id}', 'assets/{result['filename']}');"
            )
        else:
            return f"✗ Failed to generate background '{asset_id}': {result.get('error', 'Unknown error')}"

    async def _generate_sprite_sheet(self, params: Dict[str, Any]) -> str:
        """
        Generate an animated sprite sheet with consistent style.
        
        Args:
            params: {
                "id": "bird",
                "description": "yellow cartoon bird with orange beak",
                "animations": {
                    "flap": ["wings raised up", "wings at middle", "wings down"]
                },
                "frame_width": 34,
                "frame_height": 24
            }
        """
        asset_id = params["id"]
        description = params["description"]
        animations = params["animations"]
        frame_width = params.get("frame_width", 64)
        frame_height = params.get("frame_height", 64)
        
        logger.info(f"Generating sprite sheet '{asset_id}' with {len(animations)} animation(s)")
        
        result = await self.generator.generate_sprite_sheet(
            asset_id=asset_id,
            description=description,
            animations=animations,
            frame_width=frame_width,
            frame_height=frame_height,
            save_path=self.assets_path
        )
        
        if result.get("status") == "success":
            # Track the generated asset
            self.generated_assets[asset_id] = {
                "type": "spritesheet",
                "path": f"assets/{result['filename']}",
                "frameWidth": result['frameWidth'],
                "frameHeight": result['frameHeight'],
                "frameCount": result['frameCount'],
                "animations": result['animations']
            }
            
            # Build response with Phaser code
            lines = [
                f"✓ Generated sprite sheet '{asset_id}'",
                f"  Path: assets/{result['filename']}",
                f"  Frame size: {result['frameWidth']}x{result['frameHeight']}",
                f"  Total frames: {result['frameCount']}",
                "",
                "Load in Phaser preload():",
                f"  this.load.spritesheet('{asset_id}', 'assets/{result['filename']}', {{",
                f"    frameWidth: {result['frameWidth']},",
                f"    frameHeight: {result['frameHeight']}",
                f"  }});",
                "",
                "Create animations in create():"
            ]
            
            for anim_name, anim_data in result['animations'].items():
                frames_str = str(anim_data['frames'])
                lines.append(f"  this.anims.create({{")
                lines.append(f"    key: '{anim_name}',")
                lines.append(f"    frames: this.anims.generateFrameNumbers('{asset_id}', {{ frames: {frames_str} }}),")
                lines.append(f"    frameRate: {anim_data['frameRate']},")
                lines.append(f"    repeat: {anim_data['repeat']}")
                lines.append(f"  }});")
            
            if result.get('errors'):
                lines.append("")
                lines.append(f"⚠ Some frames had issues: {result['errors']}")
            
            return "\n".join(lines)
        else:
            return f"✗ Failed to generate sprite sheet '{asset_id}': {result.get('error', 'Unknown error')}"

    async def _generate_static_sprite(self, params: Dict[str, Any]) -> str:
        """
        Generate one or more static (non-animated) sprites.
        
        Args:
            params: {
                "sprites": [
                    {"id": "pipe_top", "description": "green pipe top section", "width": 52, "height": 320},
                    {"id": "pipe_bottom", "description": "green pipe bottom section", "width": 52, "height": 320}
                ]
            }
            
            OR single sprite:
            params: {
                "id": "obstacle",
                "description": "green pipe",
                "width": 52,
                "height": 320
            }
        """
        # Handle both single and batch sprite generation
        if "sprites" in params:
            sprites = params["sprites"]
        else:
            sprites = [{
                "id": params["id"],
                "description": params["description"],
                "width": params.get("width", 64),
                "height": params.get("height", 64)
            }]
        
        # Build asset list for batch generation
        assets = []
        for sprite in sprites:
            assets.append({
                "id": sprite["id"],
                "prompt": sprite["description"],
                "filename": f"{sprite['id']}.png",
                "type": "sprite",
                "width": sprite.get("width", 64),
                "height": sprite.get("height", 64)
            })
        
        logger.info(f"Generating {len(assets)} static sprite(s)")
        
        results = await self.generator.generate_batch(assets, self.assets_path)
        
        # Build response
        lines = []
        success_count = 0
        
        for result in results:
            if result.get("status") == "success":
                success_count += 1
                asset_id = result['id']
                
                # Track the generated asset
                self.generated_assets[asset_id] = {
                    "type": "image",
                    "path": f"assets/{result['filename']}",
                    "width": result['width'],
                    "height": result['height']
                }
                
                lines.append(f"✓ Generated static sprite '{asset_id}'")
                lines.append(f"  Path: assets/{result['filename']}")
                lines.append(f"  Size: {result['width']}x{result['height']}")
            else:
                lines.append(f"✗ Failed '{result['id']}': {result.get('error', 'Unknown error')}")
        
        lines.append("")
        lines.append(f"Generated {success_count}/{len(assets)} sprites")
        
        if success_count > 0:
            lines.append("")
            lines.append("Load in Phaser preload():")
            for result in results:
                if result.get("status") == "success":
                    lines.append(f"  this.load.image('{result['id']}', 'assets/{result['filename']}');")
        
        return "\n".join(lines)

    async def _modify_asset(self, params: Dict[str, Any]) -> str:
        """
        Modify an existing asset using Gemini Edit API.
        
        Args:
            params: {
                "asset_id": "bird",
                "modification": "change the color from yellow to blue"
            }
        """
        asset_id = params["asset_id"]
        modification = params["modification"]
        
        logger.info(f"Modifying asset '{asset_id}': {modification}")
        
        result = await self.generator.modify_asset(
            asset_id=asset_id,
            modification=modification,
            assets_path=self.assets_path
        )
        
        if result.get("status") == "modified":
            # Update tracked asset if it exists
            if asset_id in self.generated_assets:
                self.generated_assets[asset_id]["modified"] = True
                self.generated_assets[asset_id]["last_modification"] = modification
            
            lines = [
                f"✓ Modified asset '{asset_id}'",
                f"  Modification: {modification}",
                f"  Path: {result['path']}"
            ]
            
            if result.get('frameCount'):
                lines.append(f"  Frames modified: {result['frameCount']}")
            
            if result.get('errors'):
                lines.append(f"  ⚠ Some frames had issues: {result['errors']}")
            
            lines.append("")
            lines.append("No code changes needed - the asset path remains the same.")
            
            return "\n".join(lines)
        else:
            return f"✗ Failed to modify '{asset_id}': {result.get('error', 'Unknown error')}"

    def _list_assets(self) -> str:
        """
        List all existing assets in the assets directory.
        """
        if not self.assets_path.exists():
            return "Assets directory does not exist yet."
        
        files = list(self.assets_path.glob("*.png"))
        
        if not files:
            return "No assets generated yet."
        
        lines = ["Existing assets:"]
        for f in sorted(files):
            # Check if it's a sprite sheet
            if "spritesheet" in f.name:
                lines.append(f"  [SPRITESHEET] {f.name}")
            else:
                lines.append(f"  [IMAGE] {f.name}")
        
        return "\n".join(lines)

    def get_manifest(self) -> Dict[str, Any]:
        """
        Get the complete asset manifest for use by the main agent.
        
        Returns:
            Dict mapping asset IDs to their metadata
        """
        return self.generated_assets.copy()




