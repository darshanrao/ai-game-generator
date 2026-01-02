"""
Tool executor for the game generation agent.
Handles execution of write_file, read_file, list_directory, run_build, and get_phaser_docs tools.
"""
import asyncio
from pathlib import Path
from typing import Dict, Any, Optional
import logging
import httpx

logger = logging.getLogger(__name__)


class ToolExecutor:
    """Executes tools called by the game generation agent."""

    def __init__(self, game_path: Path, context7_api_key: Optional[str] = None):
        """
        Initialize the tool executor.

        Args:
            game_path: Path to the game directory
            context7_api_key: API key for Context7 documentation service
        """
        self.game_path = game_path
        self.context7_api_key = context7_api_key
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
        if tool_name == "write_file":
            return self._write_file(tool_input["path"], tool_input["content"])
        elif tool_name == "read_file":
            return self._read_file(tool_input["path"])
        elif tool_name == "list_directory":
            return self._list_directory(tool_input["path"])
        elif tool_name == "run_build":
            return await self._run_build()
        elif tool_name == "get_phaser_docs":
            return await self._get_phaser_docs(tool_input["query"])
        else:
            return f"Unknown tool: {tool_name}"

    def _write_file(self, path: str, content: str) -> str:
        """
        Write content to a file in the game directory.

        Args:
            path: Relative path to the file (e.g., 'src/game.ts')
            content: Content to write

        Returns:
            Success message or error
        """
        try:
            file_path = self.game_path / path
            file_path.parent.mkdir(parents=True, exist_ok=True)
            file_path.write_text(content, encoding='utf-8')
            
            logger.info(f"Wrote {len(content)} characters to {path}")
            return f"Successfully wrote {len(content)} characters to {path}"
        except Exception as e:
            logger.error(f"Failed to write file {path}: {e}")
            return f"Error writing file: {str(e)}"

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

    def _list_directory(self, path: str) -> str:
        """
        List contents of a directory in the game project.

        Args:
            path: Relative path to directory (e.g., 'src' or 'src/scenes')

        Returns:
            Directory listing or error message
        """
        try:
            dir_path = self.game_path / path
            if not dir_path.exists():
                return f"Error: Directory '{path}' not found"
            if not dir_path.is_dir():
                return f"Error: '{path}' is not a directory"
            
            items = []
            for item in sorted(dir_path.iterdir()):
                if item.name.startswith('.'):
                    continue  # Skip hidden files
                prefix = "[DIR]" if item.is_dir() else "[FILE]"
                items.append(f"{prefix} {item.name}")
            
            if not items:
                return "Empty directory"
            
            logger.info(f"Listed {len(items)} items in {path}")
            return "\n".join(items)
        except Exception as e:
            logger.error(f"Failed to list directory {path}: {e}")
            return f"Error listing directory: {str(e)}"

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

    async def _run_build(self) -> str:
        """
        Run npm build to compile the game.

        Returns:
            Build output including success message or errors
        """
        try:
            logger.info(f"Running npm build in {self.game_path}")
            
            process = await asyncio.create_subprocess_exec(
                'npm', 'run', 'build',
                cwd=str(self.game_path),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            
            stdout, stderr = await process.communicate()
            output = stdout.decode('utf-8') + stderr.decode('utf-8')
            self.build_output = output
            self.last_build_success = process.returncode == 0

            if self.last_build_success:
                logger.info("Build successful")
                return "BUILD SUCCESSFUL. Game is ready at dist/index.html"
            else:
                logger.warning(f"Build failed with return code {process.returncode}")
                # Return the full error output so the LLM can see and fix errors
                return f"BUILD FAILED:\n{output}"

        except Exception as e:
            logger.error(f"Build process error: {e}")
            self.last_build_success = False
            return f"BUILD ERROR: {str(e)}"

    async def run_install(self) -> bool:
        """
        Run npm install to install dependencies.

        Returns:
            True if successful, False otherwise
        """
        try:
            logger.info(f"Running npm install in {self.game_path}")
            
            process = await asyncio.create_subprocess_exec(
                'npm', 'install',
                cwd=str(self.game_path),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            
            stdout, stderr = await process.communicate()
            
            if process.returncode == 0:
                logger.info("npm install successful")
                return True
            else:
                logger.error(f"npm install failed: {stderr.decode('utf-8')}")
                return False

        except Exception as e:
            logger.error(f"npm install error: {e}")
            return False
