"""
Tool executor for the game generation agent.
Handles execution of write_file, read_file, list_files_recursive, view_source_code_definitions_top_level,
search_files, run_build, run_playtest, get_phaser_docs, generate_asset, and prepare_game_assets tools.
"""
import asyncio
import re
import shutil
from pathlib import Path
from typing import Dict, Any, Optional, List
import logging
import httpx

from .asset_generator import AssetGenerator
from .asset_sub_agent import AssetSubAgent, format_manifest_for_main_agent

logger = logging.getLogger(__name__)

# Path to invariant checker script
INVARIANT_CHECKER_PATH = Path(__file__).parent.parent / "templates" / "invariant_checker.js"


class ToolExecutor:
    """Executes tools called by the game generation agent."""

    def __init__(
        self, 
        game_path: Path, 
        context7_api_key: Optional[str] = None,
        nanobanana_api_key: Optional[str] = None,
        anthropic_api_key: Optional[str] = None
    ):
        """
        Initialize the tool executor.

        Args:
            game_path: Path to the game directory (should be absolute)
            context7_api_key: API key for Context7 documentation service
            nanobanana_api_key: API key for NanoBanana/Gemini asset generation
            anthropic_api_key: Anthropic API key for Asset Sub-Agent
        """
        self.game_path = game_path
        self.context7_api_key = context7_api_key
        self.nanobanana_api_key = nanobanana_api_key
        self.anthropic_api_key = anthropic_api_key
        self.last_build_success = False
        self.build_output = ""

    async def execute(self, tool_name: str, tool_input: Dict[str, Any]) -> str:
        """
        Execute a tool and return the result.

        Args:
            tool_name: Name of the tool to execute
            tool_input: Input parameters for the tool

        Returns:
            String result of the tool execution
        """
        if tool_name == "write_files":
            return await self._write_files(tool_input["files"])
        elif tool_name == "write_file":
            return await self._write_file(tool_input["path"], tool_input["content"])
        elif tool_name == "diff_edit":
            return await self._diff_edit(
                tool_input["path"],
                tool_input["diff"]
            )
        elif tool_name == "read_file":
            return self._read_file(tool_input["path"])
        elif tool_name == "list_files_recursive":
            return self._list_files_recursive(tool_input["path"])
        elif tool_name == "view_source_code_definitions_top_level":
            return self._view_source_code_definitions(tool_input["path"])
        elif tool_name == "search_files":
            return self._search_files(
                tool_input["path"],
                tool_input["regex"],
                tool_input.get("file_pattern", "*.ts")
            )
        elif tool_name == "run_build":
            return await self._run_build()
        elif tool_name == "run_playtest":
            duration = tool_input.get("duration", 5)
            return await self._run_playtest(duration)
        elif tool_name == "get_phaser_docs":
            return await self._get_phaser_docs(tool_input["query"])
        elif tool_name == "generate_asset":
            return await self._generate_asset(tool_input["assets"])
        elif tool_name == "prepare_game_assets":
            return await self._prepare_game_assets(tool_input)
        else:
            return f"Unknown tool: {tool_name}"

    def _normalize_path(self, path: str) -> str:
        """
        Normalize path to ensure it's inside src/ directory.
        Auto-prepends 'src/' if not already present.
        """
        # Remove leading slashes
        path = path.lstrip('/')
        
        # If path doesn't start with src/, prepend it
        if not path.startswith('src/'):
            path = f"src/{path}"
        
        return path

    async def _write_file(self, path: str, content: str, run_typecheck: bool = True) -> str:
        """
        Write content to a file in the game directory.
        Paths are automatically placed inside src/ directory.
        Automatically runs type checking after write.

        Args:
            path: Relative path to the file (e.g., 'main.ts', 'scenes/GameScene.ts')
            content: Content to write
            run_typecheck: Whether to run type checking (default True)

        Returns:
            Success message with any type errors detected
        """
        try:
            # Normalize path to ensure it's in src/
            normalized_path = self._normalize_path(path)
            file_path = self.game_path / normalized_path
            file_path.parent.mkdir(parents=True, exist_ok=True)
            file_path.write_text(content, encoding='utf-8')
            
            logger.info(f"Wrote {len(content)} characters to {normalized_path}")
            result = f"Successfully wrote {len(content)} characters to {normalized_path}"
            
            # Auto-run type check if this is a TypeScript file
            if run_typecheck and normalized_path.endswith('.ts'):
                type_errors = await self._run_type_check(normalized_path)
                if type_errors:
                    result += type_errors
            
            return result
        except Exception as e:
            logger.error(f"Failed to write file {path}: {e}")
            return f"Error writing file: {str(e)}"

    async def _write_files(self, files: List[Dict[str, str]]) -> str:
        """
        Write multiple files at once.
        Runs type checking once after all files are written.

        Args:
            files: List of dicts with 'path' and 'content' keys

        Returns:
            Summary of files written with any type errors
        """
        results = []
        success_count = 0
        error_count = 0
        written_ts_files = []
        
        for file_info in files:
            path = file_info["path"]
            content = file_info["content"]
            # Write without type check - we'll do one check at the end
            result = await self._write_file(path, content, run_typecheck=False)
            
            if result.startswith("Successfully"):
                success_count += 1
                results.append(f"  ✓ {path} ({len(content)} chars)")
                if path.endswith('.ts'):
                    written_ts_files.append(self._normalize_path(path))
            else:
                error_count += 1
                results.append(f"  ✗ {path}: {result}")
        
        summary = f"Wrote {success_count} files"
        if error_count > 0:
            summary += f" ({error_count} errors)"
        summary += ":\n" + "\n".join(results)
        
        # Run type check once for all written TypeScript files (filtered to only those files)
        if written_ts_files:
            type_errors = await self._run_type_check(written_ts_files)
            if type_errors:
                summary += type_errors
        
        logger.info(f"Batch write: {success_count} success, {error_count} errors")
        return summary

    async def _diff_edit(self, path: str, diff: str) -> str:
        """
        Apply surgical edits to a file using SEARCH/REPLACE blocks.
        Can apply multiple changes in one call - more efficient than multiple single edits.
        Automatically runs type checking after successful edits.
        
        Args:
            path: Relative path to the file (e.g., 'src/scenes/GameScene.ts')
            diff: One or more SEARCH/REPLACE blocks in the format:
                  <<<<<<< SEARCH
                  old code
                  =======
                  new code
                  >>>>>>> REPLACE
            
        Returns:
            Summary of changes applied with any type errors detected
        """
        try:
            # Normalize path to ensure it's in src/
            normalized_path = self._normalize_path(path)
            file_path = self.game_path / normalized_path
            
            if not file_path.exists():
                return f"Error: File '{normalized_path}' not found"
            
            content = file_path.read_text(encoding='utf-8')
            
            # Parse SEARCH/REPLACE blocks
            # Pattern matches: <<<<<<< SEARCH\n...\n=======\n...\n>>>>>>> REPLACE
            pattern = r'<<<<<<< SEARCH\n(.*?)\n=======\n(.*?)\n>>>>>>> REPLACE'
            blocks = re.findall(pattern, diff, re.DOTALL)
            
            if not blocks:
                return f"Error: No valid SEARCH/REPLACE blocks found. Use format:\n<<<<<<< SEARCH\nold code\n=======\nnew code\n>>>>>>> REPLACE"
            
            # Apply each replacement
            results = []
            success_count = 0
            failed_count = 0
            
            for i, (old_str, new_str) in enumerate(blocks, 1):
                if old_str in content:
                    # Check for multiple occurrences
                    count = content.count(old_str)
                    if count > 1:
                        results.append(f"Block {i}: SKIPPED - Found {count} matches, need unique match")
                        failed_count += 1
                    else:
                        content = content.replace(old_str, new_str, 1)
                        old_lines = len(old_str.split('\n'))
                        new_lines = len(new_str.split('\n'))
                        results.append(f"Block {i}: OK ({old_lines} → {new_lines} lines)")
                        success_count += 1
                else:
                    # Try to help debug - find similar content
                    first_line = old_str.strip().split('\n')[0].strip()[:50]
                    results.append(f"Block {i}: FAILED - No match for '{first_line}...'")
                    failed_count += 1
            
            # Write updated content if any changes were made
            if success_count > 0:
                file_path.write_text(content, encoding='utf-8')
            
            # Build summary
            summary = f"Applied {success_count}/{len(blocks)} changes to {normalized_path}"
            if results:
                summary += ":\n" + "\n".join(results)
            
            # Auto-run type check if this is a TypeScript file and changes were made
            if success_count > 0 and normalized_path.endswith('.ts'):
                type_errors = await self._run_type_check(normalized_path)
                if type_errors:
                    summary += type_errors
            
            logger.info(f"diff_edit: {success_count} success, {failed_count} failed in {normalized_path}")
            return summary
            
        except Exception as e:
            logger.error(f"Failed to apply diff edit to {path}: {e}")
            return f"Error applying diff edit: {str(e)}"

    def _read_file(self, path: str) -> str:
        """
        Read contents of a file in the game directory.

        Args:
            path: Relative path to the file (e.g., 'src/main.ts')

        Returns:
            File contents or error message
        """
        try:
            file_path = self.game_path / path
            if not file_path.exists():
                return f"Error: File '{path}' not found"
            if not file_path.is_file():
                return f"Error: '{path}' is not a file"
            
            content = file_path.read_text(encoding='utf-8')
            logger.info(f"Read {len(content)} characters from {path}")
            return content
        except Exception as e:
            logger.error(f"Failed to read file {path}: {e}")
            return f"Error reading file: {str(e)}"

    def _list_files_recursive(self, path: str) -> str:
        """
        List all files recursively in a directory.
        
        Args:
            path: Relative path to directory (e.g., 'src')
            
        Returns:
            List of all files or error message
        """
        try:
            dir_path = self.game_path / path
            if not dir_path.exists():
                return f"Error: Directory '{path}' not found"
            if not dir_path.is_dir():
                return f"Error: '{path}' is not a directory"
            
            result = []
            for file_path in sorted(dir_path.rglob("*")):
                if file_path.is_file() and not any(p.startswith('.') for p in file_path.parts):
                    rel_path = file_path.relative_to(self.game_path)
                    result.append(str(rel_path))
            
            if not result:
                return "No files found"
            
            logger.info(f"Listed {len(result)} files recursively in {path}")
            return "\n".join(result)
        except Exception as e:
            logger.error(f"Failed to list files in {path}: {e}")
            return f"Error listing files: {str(e)}"

    def _view_source_code_definitions(self, path: str) -> str:
        """
        Extract class/method/function definitions from all TypeScript files in path.
        
        Args:
            path: Relative path to directory (e.g., 'src')
            
        Returns:
            Formatted definitions for all files
        """
        try:
            dir_path = self.game_path / path
            if not dir_path.exists():
                return f"Error: Directory '{path}' not found"
            
            results = []
            
            for file_path in sorted(dir_path.rglob("*.ts")):
                if any(p.startswith('.') for p in file_path.parts):
                    continue
                    
                rel_path = file_path.relative_to(self.game_path)
                content = file_path.read_text(encoding='utf-8')
                definitions = self._extract_definitions(content)
                
                if definitions:
                    results.append(f"{rel_path}")
                    results.append("│----")
                    for defn in definitions:
                        results.append(f"│{defn}")
                    results.append("│----")
                    results.append("")
            
            if not results:
                return "No TypeScript files found or no definitions extracted"
            
            logger.info(f"Extracted definitions from {path}")
            return "\n".join(results)
        except Exception as e:
            logger.error(f"Failed to extract definitions from {path}: {e}")
            return f"Error extracting definitions: {str(e)}"

    def _extract_definitions(self, content: str) -> List[str]:
        """
        Extract class, method, and property definitions from TypeScript content.
        
        Args:
            content: TypeScript file content
            
        Returns:
            List of definition signatures
        """
        definitions = []
        lines = content.split('\n')
        in_class = False
        
        for line in lines:
            stripped = line.strip()
            
            # Skip empty lines and comments
            if not stripped or stripped.startswith('//') or stripped.startswith('/*'):
                continue
            
            # Class definition
            class_match = re.match(r'(?:export\s+)?class\s+(\w+)(?:\s+extends\s+[^{]+)?', stripped)
            if class_match:
                definitions.append(stripped.split('{')[0].strip())
                in_class = True
                continue
            
            # Property with type annotation (inside class)
            if in_class:
                prop_match = re.match(r'(?:private|public|protected)?\s*(\w+)[!?]?\s*:\s*([^;=]+)', stripped)
                if prop_match and not stripped.startswith('//'):
                    prop_sig = stripped.split('=')[0].strip().rstrip(';')
                    definitions.append(f"  {prop_sig}")
                    continue
            
            # Method/function definition
            method_match = re.match(r'(?:private|public|protected|async|static)?\s*(\w+)\s*\([^)]*\)\s*(?::\s*[^{]+)?', stripped)
            if method_match:
                method_name = method_match.group(1)
                # Skip control flow keywords
                if method_name not in ['if', 'for', 'while', 'switch', 'catch', 'constructor']:
                    sig = stripped.split('{')[0].strip()
                    if in_class:
                        definitions.append(f"  {sig}")
                    else:
                        definitions.append(sig)
                continue
            
            # Constructor
            if 'constructor(' in stripped and in_class:
                sig = stripped.split('{')[0].strip()
                definitions.append(f"  {sig}")
        
        return definitions

    def _search_files(self, path: str, regex: str, file_pattern: str = "*.ts") -> str:
        """
        Search for a regex pattern across all files matching the pattern.
        
        Args:
            path: Directory to search in (e.g., 'src')
            regex: Regex pattern to search for
            file_pattern: File glob pattern (e.g., '*.ts')
            
        Returns:
            Matching lines with file and line numbers
        """
        try:
            dir_path = self.game_path / path
            if not dir_path.exists():
                return f"Error: Directory '{path}' not found"
            
            results = []
            match_count = 0
            max_results = 50  # Limit results to prevent context overflow
            
            try:
                pattern = re.compile(regex, re.IGNORECASE)
            except re.error as e:
                return f"Invalid regex pattern: {e}"
            
            for file_path in sorted(dir_path.rglob(file_pattern)):
                if match_count >= max_results:
                    break
                if any(p.startswith('.') for p in file_path.parts):
                    continue
                    
                try:
                    content = file_path.read_text(encoding='utf-8')
                except Exception:
                    continue
                    
                rel_path = file_path.relative_to(self.game_path)
                
                for i, line in enumerate(content.split('\n'), 1):
                    if pattern.search(line):
                        results.append(f"{rel_path}:{i}: {line.strip()[:100]}")
                        match_count += 1
                        if match_count >= max_results:
                            break
            
            if not results:
                return f"No matches found for '{regex}'"
            
            output = f"Found {len(results)} matches:\n\n" + "\n".join(results)
            if match_count >= max_results:
                output += f"\n\n(Results limited to {max_results})"
            
            logger.info(f"Search for '{regex}' found {len(results)} matches")
            return output
        except Exception as e:
            logger.error(f"Failed to search files: {e}")
            return f"Error searching files: {str(e)}"

    async def _get_phaser_docs(self, query: str) -> str:
        """
        Query Context7 MCP server for Phaser 3 documentation and code examples.

        Args:
            query: Search query for documentation (e.g., 'overlap collision callback')

        Returns:
            Relevant documentation and code examples, or error message
        """
        if not self.context7_api_key:
            logger.warning("Context7 API key not configured, returning fallback")
            return "Documentation service not configured. Please implement based on Phaser 3 best practices."

        try:
            logger.info(f"Querying Context7 MCP for: {query}")
            
            async with httpx.AsyncClient(timeout=30.0) as client:
                headers = {
                    "CONTEXT7_API_KEY": self.context7_api_key,
                    "Content-Type": "application/json",
                    "Accept": "application/json, text/event-stream"
                }
                
                # Use query-docs tool directly with known Phaser library ID
                response = await client.post(
                    "https://mcp.context7.com/mcp",
                    headers=headers,
                    json={
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "tools/call",
                        "params": {
                            "name": "query-docs",
                            "arguments": {
                                "libraryId": "/phaserjs/phaser",
                                "query": f"Phaser 3 {query}"
                            }
                        }
                    }
                )
                
                if response.status_code == 200:
                    data = response.json()
                    result = data.get("result", {})
                    
                    # Check for MCP errors
                    if isinstance(result, dict) and result.get("isError"):
                        error_content = result.get("content", [{}])[0].get("text", "Unknown error")
                        logger.warning(f"Context7 returned error: {error_content}")
                        return f"Documentation lookup failed: {error_content}"
                    
                    # Extract documentation content
                    if isinstance(result, dict):
                        content = result.get("content", [])
                        if content and len(content) > 0:
                            text = content[0].get("text", "")
                            if text:
                                logger.info(f"Retrieved {len(text)} characters of documentation")
                                return f"## Phaser 3 Documentation for: {query}\n\n{text}"
                    
                    return f"No documentation found for: {query}"
                elif response.status_code == 401:
                    logger.error("Context7 API key invalid")
                    return "Documentation service authentication failed. Please check API key."
                elif response.status_code == 429:
                    logger.warning("Context7 rate limit reached")
                    return "Documentation service rate limit reached. Please try again later."
                else:
                    logger.error(f"Context7 MCP error: {response.status_code} - {response.text}")
                    return f"Documentation service error: {response.status_code}"

        except httpx.TimeoutException:
            logger.error("Context7 API timeout")
            return "Documentation service timeout. Proceeding without docs."
        except Exception as e:
            logger.error(f"Failed to query Context7: {e}")
            return f"Documentation service error: {str(e)}"

    async def _generate_asset(self, assets: List[Dict[str, Any]]) -> str:
        """
        Generate multiple game assets in parallel using NanoBanana API.
        
        Args:
            assets: List of asset definitions with id, prompt, filename, width, height, type
            
        Returns:
            Summary of generated assets with loading instructions
        """
        if not self.nanobanana_api_key:
            logger.warning("NanoBanana API key not configured")
            return "ERROR: NANOBANANA_API_KEY not configured. Assets cannot be generated."
        
        if not assets:
            return "ERROR: No assets specified"
        
        logger.info(f"Generating {len(assets)} assets in parallel...")
        
        # Create asset generator
        generator = AssetGenerator(self.nanobanana_api_key)
        
        # Assets are saved to public/assets folder
        assets_path = self.game_path / "public" / "assets"
        
        # Generate all assets in parallel
        results = await generator.generate_batch(assets, assets_path)
        
        # Build response
        success = [r for r in results if r.get("status") == "success"]
        failed = [r for r in results if r.get("status") == "error"]
        
        lines = [f"Generated {len(success)}/{len(results)} assets:"]
        
        for r in success:
            lines.append(f"  ✓ {r['id']}: assets/{r['filename']} ({r['width']}x{r['height']}px)")
        
        for r in failed:
            lines.append(f"  ✗ {r['id']}: FAILED - {r.get('error', 'Unknown error')}")
        
        if success:
            lines.append("")
            lines.append("Load in preload():")
            for r in success:
                lines.append(f"  this.load.image('{r['id']}', 'assets/{r['filename']}');")
            lines.append("")
            lines.append("Use in create():")
            lines.append("  this.add.sprite(x, y, 'id');  // or this.physics.add.sprite()")
        
        if failed:
            lines.append("")
            lines.append("Retry failed assets with another generate_asset call if needed.")
        
        logger.info(f"Asset generation complete: {len(success)} success, {len(failed)} failed")
        return "\n".join(lines)

    async def _prepare_game_assets(self, params: Dict[str, Any]) -> str:
        """
        Prepare all game assets using the Asset Sub-Agent.
        
        This delegates to a specialized sub-agent that handles:
        - Background generation
        - Animated sprite sheet generation
        - Static sprite generation
        - Asset modification
        
        Args:
            params: {
                "game_description": "Flappy Bird clone",
                "asset_requirements": "bird character that flaps, green pipes, sky background",
                "visual_style": "pixel_art" | "cartoon" | "realistic"
            }
            
        Returns:
            Asset manifest with paths and loading instructions
        """
        if not self.anthropic_api_key:
            logger.error("Anthropic API key not configured for Asset Sub-Agent")
            return "ERROR: ANTHROPIC_API_KEY not configured. Cannot use Asset Sub-Agent."
        
        if not self.nanobanana_api_key:
            logger.error("Gemini API key not configured for asset generation")
            return "ERROR: NANOBANANA_API_KEY (Gemini) not configured. Cannot generate assets."
        
        game_description = params.get("game_description", "")
        asset_requirements = params.get("asset_requirements", "")
        visual_style = params.get("visual_style", "pixel_art")
        
        # Build the request for the sub-agent
        request = f"{game_description}\n\nNeeded assets: {asset_requirements}"
        
        logger.info(f"Starting Asset Sub-Agent for: {game_description[:50]}...")
        
        # Create and run the sub-agent
        sub_agent = AssetSubAgent(
            anthropic_api_key=self.anthropic_api_key,
            gemini_api_key=self.nanobanana_api_key,
            max_turns=5
        )
        
        assets_path = self.game_path / "public" / "assets"
        
        try:
            result = await sub_agent.run(
                request=request,
                assets_path=assets_path,
                visual_style=visual_style
            )
            
            if result.success:
                # Format the manifest for the main agent
                manifest_str = format_manifest_for_main_agent(result.manifest)
                
                return (
                    f"Asset Sub-Agent completed in {result.turns} turns.\n\n"
                    f"{result.summary}\n\n"
                    f"{manifest_str}"
                )
            else:
                return (
                    f"Asset Sub-Agent encountered issues (turns: {result.turns}):\n"
                    f"{result.error or 'Unknown error'}\n\n"
                    f"Partial results:\n{result.summary}"
                )
                
        except Exception as e:
            logger.error(f"Asset Sub-Agent error: {e}")
            return f"ERROR: Asset Sub-Agent failed: {str(e)}"

    def _parse_typescript_errors(self, output: str) -> List[Dict[str, Any]]:
        """
        Parse TypeScript compiler output into structured error format.
        
        Args:
            output: Raw tsc output string
            
        Returns:
            List of error dictionaries with file, line, col, code, message
        """
        errors = []
        
        # Pattern for tsc errors: "src/file.ts(line,col): error TSxxxx: message"
        # Also handles: "src/file.ts:line:col - error TSxxxx: message" (alternative format)
        patterns = [
            # Format: file(line,col): error TSxxxx: message
            r'^(.+?)\((\d+),(\d+)\):\s*error\s+(TS\d+):\s*(.+)$',
            # Format: file:line:col - error TSxxxx: message
            r'^(.+?):(\d+):(\d+)\s*-\s*error\s+(TS\d+):\s*(.+)$',
        ]
        
        for line in output.split('\n'):
            line = line.strip()
            if not line:
                continue
                
            for pattern in patterns:
                match = re.match(pattern, line)
                if match:
                    file_path, line_num, col, code, message = match.groups()
                    errors.append({
                        "file": file_path.strip(),
                        "line": int(line_num),
                        "col": int(col),
                        "code": code,
                        "message": message.strip()
                    })
                    break
        
        return errors

    def _format_type_errors(
        self, 
        errors: List[Dict[str, Any]], 
        modified_files: Optional[List[str]] = None
    ) -> str:
        """
        Format parsed type errors into a readable string for the AI.
        
        Args:
            errors: List of parsed error dictionaries
            modified_files: If provided, only show errors in these files
            
        Returns:
            Formatted error string or empty string if no errors
        """
        if not errors:
            return ""
        
        # Filter to modified files if specified
        if modified_files:
            # Normalize paths for comparison
            normalized_files = [f.lstrip('./') for f in modified_files]
            filtered_errors = []
            for e in errors:
                error_file = e["file"]
                # Check if error file matches any of the modified files
                for mod_file in normalized_files:
                    if mod_file in error_file or error_file in mod_file:
                        filtered_errors.append(e)
                        break
            errors = filtered_errors
        
        if not errors:
            return ""
        
        lines = [f"\nTYPE ERRORS DETECTED ({len(errors)}):"]
        for e in errors[:10]:  # Limit to 10 errors
            lines.append(f"  - {e['file']}:{e['line']}:{e['col']} - {e['code']}: {e['message']}")
        
        if len(errors) > 10:
            lines.append(f"  ... and {len(errors) - 10} more errors")
        
        return "\n".join(lines)

    async def _run_type_check(self, modified_files: Optional[List[str]] = None) -> str:
        """
        Run TypeScript type checking without emitting files.
        
        Args:
            modified_files: Optional list of paths to filter errors to (can be single string or list)
            
        Returns:
            Formatted error string or empty string if no errors
        """
        # Normalize input - accept both single string and list
        if isinstance(modified_files, str):
            modified_files = [modified_files]
        
        try:
            # Run tsc --noEmit directly (npx ensures we use local typescript)
            process = await asyncio.create_subprocess_exec(
                'npx', 'tsc', '--noEmit',
                cwd=str(self.game_path),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            
            stdout, stderr = await process.communicate()
            output = stdout.decode('utf-8') + stderr.decode('utf-8')
            
            if process.returncode == 0:
                return ""  # No errors
            
            # Parse errors from output
            errors = self._parse_typescript_errors(output)
            
            if not errors:
                # tsc failed but we couldn't parse errors - return raw output
                if output.strip():
                    return f"\nTYPE CHECK WARNING:\n{output[:500]}"
                return ""
            
            return self._format_type_errors(errors, modified_files)
            
        except FileNotFoundError:
            logger.warning("TypeScript compiler not found, skipping type check")
            return ""
        except Exception as e:
            logger.error(f"Type check error: {e}")
            return ""  # Don't block on type check failures

    def _parse_vite_errors(self, output: str) -> List[Dict[str, Any]]:
        """
        Parse Vite build errors into structured format.
        
        Args:
            output: Raw Vite build output
            
        Returns:
            List of error dictionaries with file, line, message
        """
        errors = []
        
        # Multi-line patterns - need to check across the whole output
        # Vite module resolution error: "Could not resolve X from Y"
        # followed by "file: /path/to/file.ts"
        resolve_match = re.search(
            r'Could not resolve ["\']([^"\']+)["\'] from ["\']([^"\']+)["\']',
            output
        )
        if resolve_match:
            module_name = resolve_match.group(1)
            source_file = resolve_match.group(2)
            # Try to extract just the relative path
            if '/src/' in source_file:
                source_file = 'src/' + source_file.split('/src/')[-1]
            errors.append({
                "file": source_file,
                "line": 1,
                "col": 1,
                "code": "MODULE",
                "message": f"Cannot resolve module '{module_name}'"
            })
        
        # Pattern for Vite/Rollup errors with file location
        patterns = [
            # Vite error format: file:line:col
            r'(?:error|ERROR)[:\s]+.*?(\S+\.ts):(\d+):(\d+)[:\s]+(.+?)(?:\n|$)',
            # Rollup error format
            r'(\S+\.ts)\s*\((\d+):(\d+)\)[:\s]+(.+?)(?:\n|$)',
            # esbuild/Vite format: file:line:col: error: message
            r'^(\S+\.ts):(\d+):(\d+):\s*error:\s*(.+)$',
        ]
        
        for line in output.split('\n'):
            line = line.strip()
            if not line:
                continue
            
            # Try standard error patterns
            for pattern in patterns:
                match = re.search(pattern, line, re.IGNORECASE)
                if match:
                    groups = match.groups()
                    if len(groups) >= 4:
                        errors.append({
                            "file": groups[0],
                            "line": int(groups[1]),
                            "col": int(groups[2]),
                            "code": "VITE",
                            "message": groups[3].strip()
                        })
                    break
        
        return errors

    def _format_build_errors(self, output: str) -> str:
        """
        Format build output into a more structured, readable format.
        
        Args:
            output: Raw build output
            
        Returns:
            Formatted error string
        """
        # First try to parse TypeScript errors
        ts_errors = self._parse_typescript_errors(output)
        
        # Then try Vite-specific errors
        vite_errors = self._parse_vite_errors(output)
        
        # Combine and deduplicate
        all_errors = ts_errors + vite_errors
        
        if not all_errors:
            # No structured errors found - return truncated raw output
            return f"BUILD FAILED:\n{output[:2000]}"
        
        # Format structured errors
        lines = [f"BUILD FAILED - {len(all_errors)} error(s):"]
        lines.append("")
        
        for i, e in enumerate(all_errors[:15], 1):
            if e.get("line", 0) > 0:
                lines.append(f"  {i}. {e['file']}:{e['line']}:{e['col']}")
                lines.append(f"     {e['code']}: {e['message']}")
            else:
                lines.append(f"  {i}. {e['message']}")
        
        if len(all_errors) > 15:
            lines.append(f"\n  ... and {len(all_errors) - 15} more errors")
        
        lines.append("")
        lines.append("Fix the errors above and run build again.")
        
        return "\n".join(lines)

    async def _run_build(self) -> str:
        """
        Run npm build to compile the game.
        Returns structured error output for easier debugging.

        Returns:
            Build output including success message or structured errors
        """
        try:
            logger.info(f"Running npm build in {self.game_path}")
            
            process = await asyncio.create_subprocess_exec(
                'npm', 'run', 'build',
                cwd=str(self.game_path),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )

            try:
                stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=300)
            except asyncio.TimeoutError:
                process.kill()
                await process.communicate()
                self.last_build_success = False
                return "BUILD ERROR: Timed out after 5 minutes"

            output = stdout.decode('utf-8') + stderr.decode('utf-8')
            self.build_output = output
            self.last_build_success = process.returncode == 0

            if self.last_build_success:
                logger.info("Build successful")
                return "BUILD SUCCESSFUL. Game is ready at dist/index.html"
            else:
                logger.warning(f"Build failed with return code {process.returncode}")
                # Return structured error output
                return self._format_build_errors(output)

        except Exception as e:
            logger.error(f"Build process error: {e}")
            self.last_build_success = False
            return f"BUILD ERROR: {str(e)}"

    async def _run_playtest(self, duration: int = 5) -> str:
        """
        Run headless playtest to detect runtime errors.

        Detects:
        1. JS exceptions/crashes
        2. Game canvas not rendering
        3. Infinite loop/freeze (timeout)
        4. Missing assets (404 errors)
        5. Invariant violations (from injected checker)

        Args:
            duration: Seconds to run the game (default: 5)

        Returns:
            Playtest report with any errors found
        """
        # Check if build was successful
        if not self.last_build_success:
            return "PLAYTEST SKIPPED: Build was not successful. Run build first."

        try:
            from playwright.async_api import async_playwright
        except ImportError:
            logger.error("Playwright not installed")
            return "PLAYTEST ERROR: Playwright not installed. Run: pip install playwright && playwright install chromium"

        # Collected errors
        js_errors: List[str] = []
        network_errors: List[str] = []
        
        dist_path = self.game_path / "dist"
        index_path = dist_path / "index.html"
        if not index_path.exists():
            return "PLAYTEST ERROR: dist/index.html not found. Build may have failed."

        # Start a local HTTP server for the game (required for ES modules)
        import http.server
        import threading
        import socket
        
        def find_free_port():
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.bind(('', 0))
                return s.getsockname()[1]
        
        port = find_free_port()
        
        class QuietHandler(http.server.SimpleHTTPRequestHandler):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, directory=str(dist_path), **kwargs)
            def log_message(self, format, *args):
                pass  # Suppress logging
        
        httpd = http.server.HTTPServer(('127.0.0.1', port), QuietHandler)
        server_thread = threading.Thread(target=httpd.serve_forever)
        server_thread.daemon = True
        server_thread.start()
        
        game_url = f"http://127.0.0.1:{port}/index.html"
        logger.info(f"Starting playtest for {duration}s: {game_url}")

        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                context = await browser.new_context()
                page = await context.new_page()

                # Collect JS errors
                def handle_page_error(error):
                    error_msg = str(error)
                    js_errors.append(f"[JS_ERROR] {error_msg}")
                    logger.warning(f"JS Error: {error_msg}")

                page.on("pageerror", handle_page_error)

                # Collect console errors
                def handle_console(msg):
                    if msg.type == "error":
                        js_errors.append(f"[CONSOLE_ERROR] {msg.text}")

                page.on("console", handle_console)

                # Collect 404 errors
                def handle_response(response):
                    if response.status >= 400:
                        network_errors.append(f"[{response.status}] {response.url}")
                        logger.warning(f"Network error: {response.status} {response.url}")

                page.on("response", handle_response)

                # Navigate to game
                try:
                    await page.goto(game_url, timeout=30000)
                except Exception as e:
                    await browser.close()
                    httpd.shutdown()
                    return f"PLAYTEST ERROR: Failed to load game: {str(e)}"

                # Inject invariant checker script
                if INVARIANT_CHECKER_PATH.exists():
                    invariant_script = INVARIANT_CHECKER_PATH.read_text(encoding='utf-8')
                    await page.evaluate(invariant_script)
                    logger.info("Injected invariant checker")
                else:
                    logger.warning(f"Invariant checker not found at {INVARIANT_CHECKER_PATH}")

                # Wait for game to run
                await page.wait_for_timeout(duration * 1000)

                # Check canvas
                canvas_info = await page.evaluate("""
                    () => {
                        const canvas = document.querySelector('canvas');
                        if (!canvas) return { exists: false };
                        return {
                            exists: true,
                            width: canvas.width,
                            height: canvas.height
                        };
                    }
                """)

                # Get invariant checker results
                invariant_results = await page.evaluate("""
                    () => {
                        return {
                            errors: window.__PHASER_ERRORS__ || [],
                            stats: window.__PHASER_STATS__ || {}
                        };
                    }
                """)

                await browser.close()

                # Build report
                report_lines = ["=== PLAYTEST REPORT ===", f"Duration: {duration} seconds"]

                # Canvas status
                if canvas_info.get("exists"):
                    report_lines.append(f"Canvas: OK ({canvas_info['width']}x{canvas_info['height']})")
                else:
                    report_lines.append("Canvas: NOT FOUND (game may not have rendered)")
                    js_errors.append("[RENDER_ERROR] No canvas element found")

                # FPS from invariant checker
                stats = invariant_results.get("stats", {})
                if stats.get("fps"):
                    report_lines.append(f"FPS: {stats['fps']:.0f}")

                # Combine all errors
                all_errors = js_errors + network_errors
                
                # Add invariant errors
                for inv_error in invariant_results.get("errors", []):
                    error_type = inv_error.get("type", "UNKNOWN")
                    error_msg = inv_error.get("message", "No message")
                    all_errors.append(f"[INVARIANT:{error_type}] {error_msg}")

                if all_errors:
                    report_lines.append("")
                    report_lines.append(f"ERRORS FOUND ({len(all_errors)}):")
                    for error in all_errors[:10]:  # Limit to first 10 errors
                        report_lines.append(f"  - {error}")
                    if len(all_errors) > 10:
                        report_lines.append(f"  ... and {len(all_errors) - 10} more errors")
                    report_lines.append("")
                    report_lines.append("Recommendation: Fix the errors above and rebuild.")
                else:
                    report_lines.append("")
                    report_lines.append("NO ERRORS FOUND - Game appears to be running correctly!")

                report = "\n".join(report_lines)
                logger.info(f"Playtest complete: {len(all_errors)} errors found")
                httpd.shutdown()
                return report

        except Exception as e:
            logger.error(f"Playtest error: {e}")
            httpd.shutdown()
            return f"PLAYTEST ERROR: {str(e)}"

    async def run_install(self) -> bool:
        """
        Run npm install to install dependencies.

        Returns:
            True if successful, False otherwise
        """
        node_modules = self.game_path / 'node_modules'
        if node_modules.exists():
            logger.info("Shared node_modules available — skipping npm install")
            return True

        try:
            logger.info(f"Running npm install in {self.game_path}")

            process = await asyncio.create_subprocess_exec(
                'npm', 'install',
                cwd=str(self.game_path),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )

            try:
                stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=300)
            except asyncio.TimeoutError:
                process.kill()
                await process.communicate()
                logger.error("npm install timed out after 5 minutes")
                return False

            if process.returncode == 0:
                logger.info("npm install successful")
                return True
            else:
                logger.error(f"npm install failed: {stderr.decode('utf-8')}")
                return False

        except Exception as e:
            logger.error(f"npm install error: {e}")
            return False
