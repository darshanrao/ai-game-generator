"""
Asset generator service using NanoBanana API.
Supports batch parallel generation of game assets (sprites, backgrounds, tiles).
Includes automatic background removal for sprites using rembg.
"""
import asyncio
import httpx
from PIL import Image
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from io import BytesIO
import logging
import base64

# Import rembg for background removal
try:
    from rembg import remove as rembg_remove
    REMBG_AVAILABLE = True
except ImportError:
    REMBG_AVAILABLE = False

logger = logging.getLogger(__name__)


class AssetGenerator:
    """Generates game assets using Google's Nano Banana (Gemini Image Generation) API."""
    
    def __init__(self, api_key: str):
        """
        Initialize the asset generator.
        
        Args:
            api_key: Google Gemini API key
        """
        self.api_key = api_key
        # Use Nano Banana (gemini-2.5-flash-image) - fast model for game assets
        self.base_url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-image:generateContent"
    
    async def generate_batch(self, assets: List[Dict], save_path: Path) -> List[Dict]:
        """
        Generate multiple assets in parallel.
        
        Args:
            assets: List of asset definitions with id, prompt, filename, width, height, type
            save_path: Directory to save generated images
            
        Returns:
            List of results with status for each asset
        """
        # Create save directory if it doesn't exist
        save_path.mkdir(parents=True, exist_ok=True)
        
        # Create tasks for parallel execution
        tasks = [self._generate_single(asset, save_path) for asset in assets]
        
        # Run all tasks in parallel
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Process results, converting exceptions to error dicts
        processed_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                processed_results.append({
                    "id": assets[i]["id"],
                    "status": "error",
                    "error": str(result)
                })
            else:
                processed_results.append(result)
        
        return processed_results
    
    async def _generate_single(self, asset: Dict, save_path: Path) -> Dict:
        """
        Generate a single asset using magenta canvas + color-key removal.
        
        For sprites: Creates magenta canvas, uses Edit API to draw, then color-key removes bg.
        For backgrounds/tiles: Uses direct text-to-image (no transparency needed).
        
        Args:
            asset: Asset definition
            save_path: Directory to save the image
            
        Returns:
            Result dict with id, filename, dimensions, and status
        """
        asset_id = asset["id"]
        prompt = asset["prompt"]
        filename = asset["filename"]
        width = asset["width"]
        height = asset["height"]
        asset_type = asset.get("type", "sprite")
        
        logger.info(f"Generating asset '{asset_id}': {prompt[:50]}...")
        
        try:
            if asset_type == "sprite":
                # Use magenta canvas + edit API + color-key removal for sprites
                return await self._generate_sprite_with_colorkey(
                    asset_id, prompt, filename, width, height, save_path
                )
            else:
                # Use direct text-to-image for backgrounds and tiles
                return await self._generate_direct(
                    asset_id, prompt, filename, width, height, asset_type, save_path
                )
            
        except httpx.TimeoutException:
            logger.error(f"Timeout generating asset '{asset_id}'")
            return {
                "id": asset_id,
                "status": "error",
                "error": "API timeout - try again"
            }
        except Exception as e:
            logger.error(f"Error generating asset '{asset_id}': {e}")
            return {
                "id": asset_id,
                "status": "error",
                "error": str(e)
            }
    
    async def _generate_sprite_with_colorkey(
        self, 
        asset_id: str, 
        prompt: str, 
        filename: str, 
        width: int, 
        height: int, 
        save_path: Path
    ) -> Dict:
        """
        Generate a sprite using magenta canvas + Gemini Edit + color-key removal.
        
        This ensures reliable transparent backgrounds without heavy rembg dependency.
        
        Args:
            asset_id: Unique identifier
            prompt: Visual description
            filename: Output filename
            width: Target width
            height: Target height
            save_path: Directory to save
            
        Returns:
            Result dict
        """
        # Step 1: Create magenta canvas
        logger.info(f"Creating magenta canvas for sprite '{asset_id}'")
        canvas = self._create_magenta_canvas(width, height)
        
        # Step 2: Use Gemini Edit to draw sprite on magenta canvas
        edit_prompt = (
            f"Draw {prompt} on this magenta background. "
            f"The subject should be centered and fill most of the frame. "
            f"Keep the magenta background visible around the subject. "
            f"Game sprite style, clean edges, 2D game asset."
        )
        
        edited_bytes = await self._edit_image(canvas, edit_prompt)
        
        if edited_bytes is None:
            # Fallback to direct generation if edit fails
            logger.warning(f"Edit failed for '{asset_id}', falling back to direct generation")
            return await self._generate_direct(
                asset_id, prompt, filename, width, height, "sprite", save_path
            )
        
        # Step 3: Load image and apply color-key removal
        logger.info(f"Applying color-key background removal for '{asset_id}'")
        image = Image.open(BytesIO(edited_bytes))
        
        # Apply color-key removal (removes magenta #FF00FF)
        transparent_image = self._remove_background_colorkey(image)
        
        # Resize to exact dimensions if needed
        if transparent_image.size != (width, height):
            transparent_image = transparent_image.resize(
                (width, height), 
                Image.Resampling.LANCZOS
            )
        
        # Save to file
        filepath = save_path / filename
        transparent_image.save(filepath, "PNG")
        
        logger.info(f"Successfully generated sprite '{asset_id}' at {filepath} ({width}x{height})")
        
        return {
            "id": asset_id,
            "filename": filename,
            "width": width,
            "height": height,
            "status": "success"
        }
    
    async def _generate_direct(
        self, 
        asset_id: str, 
        prompt: str, 
        filename: str, 
        width: int, 
        height: int, 
        asset_type: str,
        save_path: Path
    ) -> Dict:
        """
        Generate an asset using direct text-to-image (for backgrounds/tiles).
        
        Args:
            asset_id: Unique identifier
            prompt: Visual description
            filename: Output filename
            width: Target width
            height: Target height
            asset_type: Type (background, tile)
            save_path: Directory to save
            
        Returns:
            Result dict
        """
        # Enhance prompt based on asset type
        enhanced_prompt = self._enhance_prompt(prompt, asset_type)
        
        # Call Google Gemini Nano Banana API
        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(
                self.base_url,
                headers={
                    "x-goog-api-key": self.api_key,
                    "Content-Type": "application/json"
                },
                json={
                    "contents": [{
                        "parts": [
                            {"text": enhanced_prompt}
                        ]
                    }]
                }
            )
            
            if response.status_code != 200:
                error_text = response.text[:300]
                logger.error(f"Nano Banana API error for '{asset_id}': {response.status_code} - {error_text}")
                return {
                    "id": asset_id,
                    "status": "error",
                    "error": f"API error {response.status_code}: {error_text}"
                }
            
            data = response.json()
        
        # Check for API-level errors
        if data.get("error"):
            error_msg = data.get("error", {})
            if isinstance(error_msg, dict):
                error_msg = error_msg.get("message", str(error_msg))
            return {
                "id": asset_id,
                "status": "error",
                "error": str(error_msg)
            }
        
        # Get image data from Gemini response format
        image_data = self._extract_gemini_image(data)
        if image_data is None:
            return {
                "id": asset_id,
                "status": "error",
                "error": "No image data in response"
            }
        
        # Resize to requested dimensions
        resized_image = self._resize_image(image_data, width, height)
        
        # Save to file
        filepath = save_path / filename
        resized_image.save(filepath, "PNG")
        
        logger.info(f"Successfully generated '{asset_id}' at {filepath} ({width}x{height})")
        
        return {
            "id": asset_id,
            "filename": filename,
            "width": width,
            "height": height,
            "status": "success"
        }
    
    def _enhance_prompt(self, prompt: str, asset_type: str) -> str:
        """
        Enhance prompt based on asset type for better results.
        
        Args:
            prompt: User's prompt
            asset_type: Type of asset (sprite, background, tile)
            
        Returns:
            Enhanced prompt
        """
        if asset_type == "sprite":
            # Don't ask for transparent bg - we'll remove it in post-processing with rembg
            return f"{prompt}, game sprite, pixel art style, clean edges, centered subject, isolated, 2D game asset"
        elif asset_type == "background":
            return f"{prompt}, game background, seamless, 2D game scene, high quality, full coverage"
        elif asset_type == "tile":
            return f"{prompt}, seamless tileable texture, game tile, repeating pattern, 2D"
        else:
            return f"{prompt}, game asset, 2D"
    
    def _remove_background(self, image_data: bytes) -> bytes:
        """
        Remove background from sprite image using AI (rembg).
        
        This makes sprites have transparent backgrounds so they can be
        properly layered on top of game scenes.
        
        Args:
            image_data: Raw image bytes
            
        Returns:
            Image bytes with transparent background (PNG)
        """
        if not REMBG_AVAILABLE:
            logger.warning("rembg not available, skipping background removal")
            return image_data
        
        try:
            # rembg automatically returns PNG with alpha channel
            result = rembg_remove(image_data)
            logger.info("Background removed successfully")
            return result
        except Exception as e:
            logger.warning(f"Background removal failed: {e}, using original image")
            return image_data
    
    def _get_aspect_ratio(self, width: int, height: int) -> str:
        """
        Map dimensions to supported aspect ratio.
        
        Args:
            width: Target width
            height: Target height
            
        Returns:
            Aspect ratio string (e.g., "1:1", "16:9")
        """
        ratio = width / height
        
        if ratio > 1.7:
            return "16:9"
        elif ratio > 1.2:
            return "4:3"
        elif ratio < 0.6:
            return "9:16"
        elif ratio < 0.8:
            return "3:4"
        else:
            return "1:1"
    
    def _extract_gemini_image(self, api_response: Dict) -> Optional[bytes]:
        """
        Extract image data from Gemini API response.
        
        The Gemini response format is:
        {
            "candidates": [{
                "content": {
                    "parts": [{
                        "inlineData": {
                            "mimeType": "image/png",
                            "data": "<base64 encoded image>"
                        }
                    }]
                }
            }]
        }
        
        Args:
            api_response: Response from Gemini Nano Banana API
            
        Returns:
            Image bytes or None if not found
        """
        try:
            candidates = api_response.get("candidates", [])
            if not candidates:
                logger.warning("No candidates in Gemini response")
                return None
            
            content = candidates[0].get("content", {})
            parts = content.get("parts", [])
            
            for part in parts:
                inline_data = part.get("inlineData")
                if inline_data and "data" in inline_data:
                    # Base64 decode the image data
                    return base64.b64decode(inline_data["data"])
            
            logger.warning("No inlineData found in Gemini response parts")
            return None
            
        except Exception as e:
            logger.error(f"Error extracting image from Gemini response: {e}")
            return None
    
    def _resize_image(self, image_data: bytes, width: int, height: int) -> Image.Image:
        """
        Resize image to requested dimensions.
        
        Args:
            image_data: Raw image bytes
            width: Target width
            height: Target height
            
        Returns:
            Resized PIL Image
        """
        img = Image.open(BytesIO(image_data))
        
        # Convert to RGBA if needed (for transparency support)
        if img.mode != 'RGBA':
            img = img.convert('RGBA')
        
        # Resize using high-quality resampling
        resized = img.resize((width, height), Image.Resampling.LANCZOS)
        
        return resized

    # ========== SPRITE SHEET GENERATION METHODS ==========
    
    def _remove_background_colorkey(
        self, 
        image: Image.Image, 
        key_color: Tuple[int, int, int] = (255, 0, 255),
        tolerance: int = 30
    ) -> Image.Image:
        """
        Remove solid color background and make it transparent using color-key technique.
        
        This is a lightweight alternative to AI-based background removal.
        Works best when the background is a known solid color (like magenta #FF00FF).
        
        Args:
            image: PIL Image to process
            key_color: RGB tuple of the background color to remove (default: magenta)
            tolerance: How close a pixel must be to key_color to be removed (0-255)
            
        Returns:
            PIL Image with transparent background
        """
        # Ensure RGBA mode for transparency
        image = image.convert("RGBA")
        pixels = image.load()
        width, height = image.size
        
        for y in range(height):
            for x in range(width):
                r, g, b, a = pixels[x, y]
                
                # Check if pixel is close to key color
                if (abs(r - key_color[0]) <= tolerance and 
                    abs(g - key_color[1]) <= tolerance and 
                    abs(b - key_color[2]) <= tolerance):
                    # Make transparent
                    pixels[x, y] = (0, 0, 0, 0)
        
        logger.debug(f"Color-key background removal complete for {width}x{height} image")
        return image
    
    def _create_magenta_canvas(self, width: int, height: int) -> bytes:
        """
        Create a pure magenta (#FF00FF) canvas as PNG bytes.
        
        This canvas is used as the base for the Gemini Edit API.
        We control the exact color, so color-key removal will be reliable.
        
        Args:
            width: Canvas width in pixels
            height: Canvas height in pixels
            
        Returns:
            PNG image bytes of the magenta canvas
        """
        # Create pure magenta image
        canvas = Image.new('RGB', (width, height), color=(255, 0, 255))
        
        # Convert to PNG bytes
        buffer = BytesIO()
        canvas.save(buffer, format='PNG')
        buffer.seek(0)
        
        logger.debug(f"Created magenta canvas: {width}x{height}")
        return buffer.getvalue()
    
    async def _edit_image(self, base_image: bytes, prompt: str) -> Optional[bytes]:
        """
        Use Gemini Edit API to modify a base image.
        
        Sends the base image along with a text prompt to Gemini,
        which returns a modified version of the image.
        
        Args:
            base_image: PNG bytes of the base image to edit
            prompt: Instructions for how to modify the image
            
        Returns:
            PNG bytes of the edited image, or None if failed
        """
        # Encode base image to base64
        base64_image = base64.b64encode(base_image).decode('utf-8')
        
        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                response = await client.post(
                    self.base_url,
                    headers={
                        "x-goog-api-key": self.api_key,
                        "Content-Type": "application/json"
                    },
                    json={
                        "contents": [{
                            "parts": [
                                {
                                    "inlineData": {
                                        "mimeType": "image/png",
                                        "data": base64_image
                                    }
                                },
                                {
                                    "text": prompt
                                }
                            ]
                        }]
                    }
                )
                
                if response.status_code != 200:
                    error_text = response.text[:300]
                    logger.error(f"Gemini Edit API error: {response.status_code} - {error_text}")
                    return None
                
                data = response.json()
            
            # Check for API-level errors
            if data.get("error"):
                error_msg = data.get("error", {})
                if isinstance(error_msg, dict):
                    error_msg = error_msg.get("message", str(error_msg))
                logger.error(f"Gemini Edit API returned error: {error_msg}")
                return None
            
            # Extract image from response
            image_data = self._extract_gemini_image(data)
            if image_data is None:
                logger.error("No image data in Gemini Edit response")
                return None
            
            logger.info("Successfully edited image via Gemini API")
            return image_data
            
        except httpx.TimeoutException:
            logger.error("Gemini Edit API timeout")
            return None
        except Exception as e:
            logger.error(f"Error calling Gemini Edit API: {e}")
            return None
    
    def _combine_frames_to_sheet(
        self, 
        frames: List[Image.Image], 
        frame_width: int, 
        frame_height: int
    ) -> Image.Image:
        """
        Combine individual frames into a horizontal sprite sheet.
        
        Args:
            frames: List of PIL Images (individual animation frames)
            frame_width: Width of each frame
            frame_height: Height of each frame
            
        Returns:
            PIL Image containing all frames side by side
        """
        if not frames:
            raise ValueError("No frames provided to combine")
        
        # Calculate sheet dimensions
        sheet_width = frame_width * len(frames)
        sheet_height = frame_height
        
        # Create transparent sheet
        sheet = Image.new('RGBA', (sheet_width, sheet_height), (0, 0, 0, 0))
        
        # Paste each frame
        for i, frame in enumerate(frames):
            # Ensure frame is correct size
            if frame.size != (frame_width, frame_height):
                frame = frame.resize((frame_width, frame_height), Image.Resampling.LANCZOS)
            
            # Ensure RGBA mode
            if frame.mode != 'RGBA':
                frame = frame.convert('RGBA')
            
            # Paste at correct position
            x_offset = i * frame_width
            sheet.paste(frame, (x_offset, 0), frame)  # Use frame as mask for transparency
        
        logger.info(f"Combined {len(frames)} frames into sprite sheet: {sheet_width}x{sheet_height}")
        return sheet
    
    async def generate_sprite_sheet(
        self,
        asset_id: str,
        description: str,
        animations: Dict[str, List[str]],
        frame_width: int,
        frame_height: int,
        save_path: Path
    ) -> Dict[str, Any]:
        """
        Generate an animated sprite sheet using parent-child hierarchy.
        
        This method:
        1. Creates a magenta canvas (we control the exact color)
        2. Uses Gemini Edit to draw the base character (PARENT)
        3. Uses Gemini Edit on parent to create variations (CHILDREN) - in parallel
        4. Removes magenta background using color-key (reliable since we control the color)
        5. Combines all frames into a horizontal sprite sheet
        6. Returns manifest data for Phaser
        
        Args:
            asset_id: Unique identifier for the sprite (e.g., 'player', 'bird')
            description: Visual description of the character
            animations: Dict mapping animation names to lists of frame descriptions
                       Example: {"flap": ["wings up", "wings middle", "wings down"]}
            frame_width: Width of each frame in pixels
            frame_height: Height of each frame in pixels
            save_path: Directory to save the sprite sheet
            
        Returns:
            Dict with sprite sheet info and animation manifest:
            {
                "id": "player",
                "filename": "player_spritesheet.png",
                "status": "success",
                "frameWidth": 64,
                "frameHeight": 64,
                "frameCount": 4,
                "animations": {
                    "flap": {"frames": [0, 1, 2, 1], "frameRate": 10}
                }
            }
        """
        logger.info(f"Generating sprite sheet '{asset_id}': {description}")
        
        # Ensure save directory exists
        save_path.mkdir(parents=True, exist_ok=True)
        
        try:
            # Step 1: Create magenta canvas
            logger.info(f"Step 1: Creating {frame_width}x{frame_height} magenta canvas")
            canvas = self._create_magenta_canvas(frame_width, frame_height)
            
            # Step 2: Generate PARENT image (base character on magenta)
            logger.info("Step 2: Generating parent image (base character)")
            parent_prompt = (
                f"Draw {description} on this magenta background. "
                f"The character should be centered, facing right, in a neutral pose. "
                f"Keep the magenta background visible around the character. "
                f"Game sprite style, clean edges, 2D."
            )
            
            parent_image_bytes = await self._edit_image(canvas, parent_prompt)
            if parent_image_bytes is None:
                return {
                    "id": asset_id,
                    "status": "error",
                    "error": "Failed to generate parent image"
                }
            
            # Step 3: Generate CHILD frames (variations) - collect all frame descriptions
            all_frame_descriptions = []
            animation_frame_indices = {}
            frame_index = 0
            
            for anim_name, frame_descs in animations.items():
                indices = []
                for desc in frame_descs:
                    all_frame_descriptions.append(desc)
                    indices.append(frame_index)
                    frame_index += 1
                animation_frame_indices[anim_name] = indices
            
            logger.info(f"Step 3: Generating {len(all_frame_descriptions)} child frames in parallel")
            
            # Create tasks for parallel generation
            async def generate_child_frame(variation_desc: str) -> Optional[bytes]:
                child_prompt = (
                    f"Modify this character to show: {variation_desc}. "
                    f"Keep the exact same character design, colors, and style. "
                    f"Keep the magenta background visible around the character."
                )
                return await self._edit_image(parent_image_bytes, child_prompt)
            
            # Run all child generations in parallel
            child_tasks = [generate_child_frame(desc) for desc in all_frame_descriptions]
            child_results = await asyncio.gather(*child_tasks, return_exceptions=True)
            
            # Process results
            frames: List[Image.Image] = []
            errors = []
            
            for i, result in enumerate(child_results):
                if isinstance(result, Exception):
                    errors.append(f"Frame {i} ({all_frame_descriptions[i]}): {str(result)}")
                    # Use parent as fallback
                    frame_img = Image.open(BytesIO(parent_image_bytes))
                    frames.append(frame_img)
                elif result is None:
                    errors.append(f"Frame {i} ({all_frame_descriptions[i]}): Generation returned None")
                    # Use parent as fallback
                    frame_img = Image.open(BytesIO(parent_image_bytes))
                    frames.append(frame_img)
                else:
                    frame_img = Image.open(BytesIO(result))
                    frames.append(frame_img)
            
            if errors:
                logger.warning(f"Some frames had errors (using parent as fallback): {errors}")
            
            # Step 4: Remove backgrounds using color-key
            logger.info("Step 4: Removing magenta backgrounds from all frames")
            transparent_frames = []
            for frame in frames:
                transparent = self._remove_background_colorkey(frame)
                # Resize to exact dimensions
                if transparent.size != (frame_width, frame_height):
                    transparent = transparent.resize(
                        (frame_width, frame_height), 
                        Image.Resampling.LANCZOS
                    )
                transparent_frames.append(transparent)
            
            # Step 5: Combine into sprite sheet
            logger.info("Step 5: Combining frames into sprite sheet")
            sprite_sheet = self._combine_frames_to_sheet(
                transparent_frames, 
                frame_width, 
                frame_height
            )
            
            # Save sprite sheet
            filename = f"{asset_id}_spritesheet.png"
            filepath = save_path / filename
            sprite_sheet.save(filepath, "PNG")
            
            logger.info(f"Saved sprite sheet to {filepath}")
            
            # Build animation manifest
            animations_manifest = {}
            for anim_name, indices in animation_frame_indices.items():
                # Default frame rate based on animation type
                frame_rate = 10 if len(indices) > 2 else 5
                animations_manifest[anim_name] = {
                    "frames": indices,
                    "frameRate": frame_rate,
                    "repeat": -1  # Loop by default
                }
            
            return {
                "id": asset_id,
                "filename": filename,
                "status": "success",
                "frameWidth": frame_width,
                "frameHeight": frame_height,
                "frameCount": len(transparent_frames),
                "animations": animations_manifest,
                "errors": errors if errors else None
            }
            
        except Exception as e:
            logger.error(f"Error generating sprite sheet '{asset_id}': {e}")
            return {
                "id": asset_id,
                "status": "error",
                "error": str(e)
            }
    
    async def modify_asset(
        self,
        asset_id: str,
        modification: str,
        assets_path: Path
    ) -> Dict[str, Any]:
        """
        Modify an existing asset using Gemini Edit API.
        
        This maintains style consistency by editing the existing asset rather
        than regenerating from scratch. Works with both single images and sprite sheets.
        
        Args:
            asset_id: ID of the asset to modify (e.g., 'bird', 'pipe')
            modification: What to change (e.g., 'change color to blue', 'add a hat')
            assets_path: Path to the assets directory
            
        Returns:
            Dict with modification status and updated manifest info
        """
        logger.info(f"Modifying asset '{asset_id}': {modification}")
        
        # Find the asset file
        # Check for sprite sheet first, then single image
        spritesheet_path = assets_path / f"{asset_id}_spritesheet.png"
        single_image_path = assets_path / f"{asset_id}.png"
        
        if spritesheet_path.exists():
            return await self._modify_spritesheet(asset_id, modification, spritesheet_path)
        elif single_image_path.exists():
            return await self._modify_single_image(asset_id, modification, single_image_path)
        else:
            # Try to find any file starting with asset_id
            matching_files = list(assets_path.glob(f"{asset_id}*"))
            if matching_files:
                asset_file = matching_files[0]
                if "spritesheet" in asset_file.name:
                    return await self._modify_spritesheet(asset_id, modification, asset_file)
                else:
                    return await self._modify_single_image(asset_id, modification, asset_file)
            
            return {
                "id": asset_id,
                "status": "error",
                "error": f"Asset '{asset_id}' not found in {assets_path}"
            }
    
    async def _modify_single_image(
        self,
        asset_id: str,
        modification: str,
        image_path: Path
    ) -> Dict[str, Any]:
        """
        Modify a single image asset.
        
        Args:
            asset_id: Asset identifier
            modification: What to change
            image_path: Path to the image file
            
        Returns:
            Modification result dict
        """
        try:
            # Load existing image
            with open(image_path, 'rb') as f:
                image_bytes = f.read()
            
            # Create modification prompt
            prompt = (
                f"Modify this image: {modification}. "
                f"Keep the same overall style, composition, and size. "
                f"Only change what was specifically requested."
            )
            
            # Use Gemini Edit API
            modified_bytes = await self._edit_image(image_bytes, prompt)
            
            if modified_bytes is None:
                return {
                    "id": asset_id,
                    "status": "error",
                    "error": "Gemini Edit API failed to modify the image"
                }
            
            # Load and save the modified image (preserves original dimensions)
            original = Image.open(BytesIO(image_bytes))
            modified = Image.open(BytesIO(modified_bytes))
            
            # Resize to match original if different
            if modified.size != original.size:
                modified = modified.resize(original.size, Image.Resampling.LANCZOS)
            
            # Ensure RGBA
            if modified.mode != 'RGBA':
                modified = modified.convert('RGBA')
            
            # Save (overwrite original)
            modified.save(image_path, "PNG")
            
            logger.info(f"Successfully modified '{asset_id}' at {image_path}")
            
            return {
                "id": asset_id,
                "status": "modified",
                "modification": modification,
                "filename": image_path.name,
                "path": f"assets/{image_path.name}"
            }
            
        except Exception as e:
            logger.error(f"Error modifying single image '{asset_id}': {e}")
            return {
                "id": asset_id,
                "status": "error",
                "error": str(e)
            }
    
    async def _modify_spritesheet(
        self,
        asset_id: str,
        modification: str,
        spritesheet_path: Path
    ) -> Dict[str, Any]:
        """
        Modify a sprite sheet by editing each frame.
        
        This maintains animation consistency by applying the same modification
        to each frame of the sprite sheet.
        
        Args:
            asset_id: Asset identifier
            modification: What to change
            spritesheet_path: Path to the sprite sheet file
            
        Returns:
            Modification result dict
        """
        try:
            # Load sprite sheet
            spritesheet = Image.open(spritesheet_path)
            sheet_width, sheet_height = spritesheet.size
            
            # Try to determine frame dimensions from filename or assume square frames
            # Convention: sprite sheets are horizontal, frame_height = sheet_height
            frame_height = sheet_height
            
            # Estimate frame width - assume square frames or check if width is divisible
            if sheet_width == sheet_height:
                # Single frame
                frame_width = sheet_width
                frame_count = 1
            elif sheet_width % sheet_height == 0:
                # Likely square frames arranged horizontally
                frame_width = sheet_height
                frame_count = sheet_width // frame_height
            else:
                # Try common frame counts
                for count in [4, 3, 2, 6, 8]:
                    if sheet_width % count == 0:
                        frame_width = sheet_width // count
                        frame_count = count
                        break
                else:
                    # Default to treating as single image
                    frame_width = sheet_width
                    frame_count = 1
            
            logger.info(f"Detected {frame_count} frames of {frame_width}x{frame_height} in sprite sheet")
            
            # Extract individual frames
            frames = []
            for i in range(frame_count):
                left = i * frame_width
                frame = spritesheet.crop((left, 0, left + frame_width, frame_height))
                frames.append(frame)
            
            # Modify each frame
            modified_frames = []
            errors = []
            
            for i, frame in enumerate(frames):
                # Convert frame to bytes
                buffer = BytesIO()
                frame.save(buffer, format='PNG')
                frame_bytes = buffer.getvalue()
                
                # Create modification prompt
                prompt = (
                    f"Modify this game sprite: {modification}. "
                    f"Keep the same pose, position, and overall style. "
                    f"Only change what was specifically requested."
                )
                
                # Edit frame
                modified_bytes = await self._edit_image(frame_bytes, prompt)
                
                if modified_bytes is None:
                    errors.append(f"Frame {i}: Edit failed, using original")
                    modified_frames.append(frame)
                else:
                    modified_frame = Image.open(BytesIO(modified_bytes))
                    # Resize to match original frame size
                    if modified_frame.size != (frame_width, frame_height):
                        modified_frame = modified_frame.resize(
                            (frame_width, frame_height), 
                            Image.Resampling.LANCZOS
                        )
                    if modified_frame.mode != 'RGBA':
                        modified_frame = modified_frame.convert('RGBA')
                    modified_frames.append(modified_frame)
            
            # Recombine into sprite sheet
            new_spritesheet = self._combine_frames_to_sheet(
                modified_frames, 
                frame_width, 
                frame_height
            )
            
            # Save (overwrite original)
            new_spritesheet.save(spritesheet_path, "PNG")
            
            if errors:
                logger.warning(f"Some frames had modification errors: {errors}")
            
            logger.info(f"Successfully modified sprite sheet '{asset_id}' ({frame_count} frames)")
            
            return {
                "id": asset_id,
                "status": "modified",
                "modification": modification,
                "filename": spritesheet_path.name,
                "path": f"assets/{spritesheet_path.name}",
                "frameWidth": frame_width,
                "frameHeight": frame_height,
                "frameCount": frame_count,
                "errors": errors if errors else None
            }
            
        except Exception as e:
            logger.error(f"Error modifying sprite sheet '{asset_id}': {e}")
            return {
                "id": asset_id,
                "status": "error",
                "error": str(e)
            }

