"""
Tool executor for the game generation agent.
Handles execution of write_file and run_build tools.
"""
import asyncio
from pathlib import Path
from typing import Dict, Any
import logging

logger = logging.getLogger(__name__)


class ToolExecutor:
    """Executes tools called by the game generation agent."""

    def __init__(self, game_path: Path):
        """
        Initialize the tool executor.

        Args:
            game_path: Path to the game directory
        """
        self.game_path = game_path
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
        elif tool_name == "run_build":
            return await self._run_build()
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

