# AI Game Generator

An agentic game generator that creates playable Phaser 3 games from natural language prompts using Claude's Tool Use API.

## How It Works

This project uses an **agentic architecture** where the LLM (Claude) is in control of the code generation loop:

```
User Prompt → Agent Loop → Playable Game
                  ↓
         ┌───────────────┐
         │ 1. Write Code │
         │ 2. Run Build  │
         │ 3. See Errors │
         │ 4. Fix & Retry│
         └───────────────┘
```

The agent has access to two tools:
- `write_file` - Write TypeScript code to files
- `run_build` - Compile the game and get error output

The agent iterates until the build succeeds, automatically fixing TypeScript and compilation errors.

## Features

- **Single Prompt to Game**: Describe a game in plain English, get a playable HTML5 game
- **Self-Correcting**: Agent sees real build errors and fixes them automatically
- **Phaser 3 Based**: Games use the powerful Phaser 3.80.1 game framework
- **TypeScript**: Generated code is fully typed for reliability
- **Fast Iteration**: Typically generates working games in 2-4 turns

## Tech Stack

- **Backend**: FastAPI (Python)
- **AI**: Anthropic Claude with Tool Use
- **Game Engine**: Phaser 3.80.1
- **Build Tool**: Vite + TypeScript
- **Language**: TypeScript

## Project Structure

```
ai_game_generator/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   └── routes.py        # API endpoints
│   │   ├── services/
│   │   │   ├── game_agent.py    # Main agent with tool use
│   │   │   ├── tool_executor.py # Tool implementations
│   │   │   ├── file_manager.py  # File operations
│   │   │   └── game_builder.py  # Build utilities
│   │   ├── templates/
│   │   │   └── phaser_template/ # Base game template
│   │   └── main.py              # FastAPI app
│   ├── requirements.txt
│   └── .env                     # API keys (not in repo)
├── docs/
│   └── API.md                   # API documentation
└── README.md
```

## Setup

### Prerequisites

- Python 3.10+
- Node.js 18+
- Anthropic API key

### Installation

1. Clone the repository:
```bash
git clone https://github.com/yourusername/ai-game-generator.git
cd ai-game-generator
```

2. Set up the backend:
```bash
cd backend
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt
```

3. Create `.env` file:
```bash
cp .env.example .env
# Edit .env and add your ANTHROPIC_API_KEY
```

4. Run the server:
```bash
uvicorn app.main:app --reload --port 8000
```

## Usage

### Generate a Game

```bash
curl -X POST http://localhost:8000/api/generate \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Create a snake game with arrow key controls"}'
```

Response:
```json
{
  "game_id": "abc123",
  "status": "success",
  "message": "Game generated successfully in 3 turns",
  "game_url": "/games/abc123/dist/index.html",
  "turns": 3
}
```

### Play the Game

Open `http://localhost:8000/games/{game_id}/dist/index.html` in your browser.

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/generate` | Generate a new game from prompt |
| GET | `/api/game/{id}/status` | Get game build status |
| GET | `/api/game/{id}/code` | Get generated source code |
| GET | `/api/games` | List all generated games |
| DELETE | `/api/game/{id}` | Delete a game |

See [docs/API.md](docs/API.md) for detailed API documentation.

## Example Prompts

- "Create a snake game where the snake moves with arrow keys and eats food to grow"
- "Make a pong game with two paddles controlled by W/S and arrow keys"
- "Build a simple platformer where a character jumps between platforms"
- "Create a breakout/brick breaker game with a paddle and bouncing ball"
- "Make a flappy bird clone where you tap to fly through obstacles"

## Limitations

- **Single File**: Currently generates single-file games only
- **No Assets**: Uses Phaser primitives (shapes, text) - no images or sounds
- **Simple Games**: Best suited for arcade-style games
- **No Runtime Testing**: Only validates build success, not game logic

## Architecture

The agent uses Anthropic's Tool Use feature:

```python
TOOLS = [
    {
        "name": "write_file",
        "description": "Write TypeScript code to a file",
        "input_schema": {...}
    },
    {
        "name": "run_build", 
        "description": "Compile the game and check for errors",
        "input_schema": {...}
    }
]

# Agent loop
while not success and turns < max_turns:
    response = claude.messages.create(tools=TOOLS, ...)
    for tool_call in response.tool_calls:
        result = execute_tool(tool_call)
        # Feed result back to Claude
```

## License

MIT License

## Contributing

Contributions welcome! Please open an issue first to discuss changes.

