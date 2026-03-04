# AI Game Generator - Project Memory

## Project Overview
AI-powered system that generates playable Phaser 3 games from natural language prompts using Claude AI.

## Architecture
- **Backend**: Python FastAPI (port 8000) at `backend/`
- **Frontend**: Next.js/React (port 3000) at `frontend/`
- **Generated Games**: Phaser 3 + TypeScript + Vite, stored in `backend/generated_games/`

## Key Files
- `backend/app/services/game_agent.py` - Main Claude agent (agentic loop, 30 max turns)
- `backend/app/services/tool_executor.py` - Tool execution (write, build, test, read)
- `backend/app/services/asset_sub_agent.py` - Asset generation sub-agent (separate Claude instance)
- `backend/app/services/asset_generator.py` - Gemini API image generation
- `backend/app/services/session_store.py` - Session persistence (session.json per game)
- `backend/app/api/routes.py` - FastAPI endpoints
- `backend/app/templates/phaser_template/` - Phaser 3 Vite template all games start from
- `frontend/app/page.tsx` - Main UI page
- `frontend/components/ChatPanel.tsx` - Chat interface
- `frontend/components/GamePreview.tsx` - Game iframe viewer

## Primary API Endpoint
- `POST /api/chat` - Unified endpoint for both new game creation and refinement
  - `message`: user text
  - `game_id`: null for new game, existing ID for refinement

## How Game Generation Works
1. User sends prompt → POST /api/chat
2. Backend creates game directory from Phaser 3 template
3. GameAgent (Claude Sonnet) enters agentic loop:
   - write_files → run_build → on error: read/diff_edit → repeat
   - run_playtest (Playwright headless browser) for runtime validation
   - Max 30 turns
4. Returns game_url pointing to `/games/{game_id}/dist/index.html`

## Agent Tools Available to Claude
write_files, write_file, diff_edit, read_file, list_files_recursive,
view_source_code_definitions_top_level, search_files, run_build,
run_playtest (Playwright), get_phaser_docs (Context7), generate_asset,
prepare_game_assets (AssetSubAgent)

## Models Used
- Game generation: claude-sonnet-4-20250514
- Asset sub-agent: Claude (same family)
- Image generation: Google Gemini via NanoBanana API

## Tech Stack
- Backend: Python 3.12, FastAPI, Uvicorn, Playwright, Pillow, rembg
- Frontend: Next.js 16, React 19, TypeScript, Tailwind CSS 4
- Games: Phaser 3.80.1, TypeScript, Vite
- Deployment: Docker (backend only)

## Session Persistence
Each game has a `session.json` with:
- conversation history (Anthropic API format + simplified frontend format)
- original_prompt, npm_installed flag, timestamps

## Recent Features (from git log)
- Error detection in write function
- diff_edit tool for surgical SEARCH/REPLACE edits
- list_files_recursive, view_source_code_definitions_top_level, search_files tools
- Asset generation sub-agent
- Docker for backend
- Real-time SSE streaming: POST /api/chat/stream, GameAgent.run_stream(), ActivityFeed component

## Streaming Architecture
- `POST /api/chat/stream` → StreamingResponse (text/event-stream)
- `GameAgent.run_stream()` — async generator yielding SSE event dicts
- `frontend/lib/api.ts` — `streamChat()` async generator, `sendMessage()` fallback, `getGameUrl()`
- `frontend/components/ActivityFeed.tsx` — live tool call feed with icons, status, durations
- SSE events: game_created, turn_start, tool_call, tool_result, build_log, agent_message, done, error
- tool_use_id used to match tool_call → tool_result updates
