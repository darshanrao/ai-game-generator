#!/usr/bin/env python3
"""
Test script for the Asset Sub-Agent.
Tests sprite sheet generation, background generation, and asset modification.
"""
import asyncio
import os
import sys
from pathlib import Path

# Add the app directory to the path
sys.path.insert(0, str(Path(__file__).parent))

from dotenv import load_dotenv
load_dotenv()

from app.services.asset_sub_agent import AssetSubAgent, format_manifest_for_main_agent


async def test_flappy_bird_assets():
    """Test generating Flappy Bird assets."""
    print("\n" + "="*60)
    print("TEST: Flappy Bird Asset Generation")
    print("="*60)
    
    # Get API keys from environment
    anthropic_key = os.getenv("ANTHROPIC_API_KEY")
    gemini_key = os.getenv("NANOBANANA_API_KEY")
    
    if not anthropic_key:
        print("ERROR: ANTHROPIC_API_KEY not set")
        return False
    if not gemini_key:
        print("ERROR: NANOBANANA_API_KEY not set")
        return False
    
    # Create test output directory
    test_assets_path = Path(__file__).parent / "test_assets"
    test_assets_path.mkdir(parents=True, exist_ok=True)
    
    print(f"\nAssets will be saved to: {test_assets_path}")
    
    # Initialize sub-agent
    sub_agent = AssetSubAgent(
        anthropic_api_key=anthropic_key,
        gemini_api_key=gemini_key,
        max_turns=5
    )
    
    # Test request
    request = """
    Create assets for a Flappy Bird game:
    - A yellow cartoon bird that can flap its wings (animated sprite sheet)
    - Green pipes (static obstacles)
    - A blue sky background with clouds
    """
    
    print(f"\nRequest: {request}")
    print("\nRunning Asset Sub-Agent...")
    
    result = await sub_agent.run(
        request=request,
        assets_path=test_assets_path,
        visual_style="pixel_art"
    )
    
    print(f"\n--- RESULT ---")
    print(f"Success: {result.success}")
    print(f"Turns used: {result.turns}")
    
    if result.error:
        print(f"Error: {result.error}")
    
    print(f"\nSummary:\n{result.summary}")
    
    print(f"\nManifest:")
    manifest_str = format_manifest_for_main_agent(result.manifest)
    print(manifest_str)
    
    # Check what files were created
    print(f"\n--- FILES CREATED ---")
    for f in test_assets_path.glob("*.png"):
        size = f.stat().st_size
        print(f"  {f.name} ({size} bytes)")
    
    return result.success


async def test_asset_modification():
    """Test modifying an existing asset."""
    print("\n" + "="*60)
    print("TEST: Asset Modification (Change bird color)")
    print("="*60)
    
    # Check if we have assets from previous test
    test_assets_path = Path(__file__).parent / "test_assets"
    if not test_assets_path.exists() or not list(test_assets_path.glob("*bird*.png")):
        print("No bird asset found. Run the generation test first.")
        return False
    
    anthropic_key = os.getenv("ANTHROPIC_API_KEY")
    gemini_key = os.getenv("NANOBANANA_API_KEY")
    
    # Initialize sub-agent
    sub_agent = AssetSubAgent(
        anthropic_api_key=anthropic_key,
        gemini_api_key=gemini_key,
        max_turns=3
    )
    
    # Test modification request
    request = "Change the bird's color from yellow to blue"
    
    print(f"\nRequest: {request}")
    print("\nRunning Asset Sub-Agent for modification...")
    
    result = await sub_agent.run(
        request=request,
        assets_path=test_assets_path,
        visual_style="pixel_art"
    )
    
    print(f"\n--- RESULT ---")
    print(f"Success: {result.success}")
    print(f"Turns used: {result.turns}")
    
    if result.error:
        print(f"Error: {result.error}")
    
    print(f"\nSummary:\n{result.summary}")
    
    return result.success


async def main():
    """Run all tests."""
    print("Asset Sub-Agent Tests")
    print("=" * 60)
    
    # Test 1: Generate Flappy Bird assets
    gen_success = await test_flappy_bird_assets()
    
    # Test 2: Modify asset (only if generation succeeded)
    if gen_success:
        mod_success = await test_asset_modification()
    else:
        mod_success = False
        print("\nSkipping modification test (generation failed)")
    
    # Summary
    print("\n" + "="*60)
    print("TEST SUMMARY")
    print("="*60)
    print(f"  Asset Generation: {'PASS' if gen_success else 'FAIL'}")
    print(f"  Asset Modification: {'PASS' if mod_success else 'FAIL'}")
    
    return gen_success


if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)




