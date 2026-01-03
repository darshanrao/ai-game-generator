# AI Game Generator

Generate playable Phaser 3 games from natural language prompts using Claude AI.

## Quick Start

### Prerequisites

- [Docker](https://docs.docker.com/get-docker/)
- Node.js 18+
- [Anthropic API key](https://console.anthropic.com/)

### Backend Setup

1. Copy `backend/.env.example` to `backend/.env` and fill in your API keys.

2. Build and run:

```bash
docker build -t ai-game-generator ./backend

docker run -p 8000:8000 \
  -v $(pwd)/generated_games:/app/generated_games \
  --env-file backend/.env \
  --name game-gen \
  ai-game-generator
```

The API will be available at `http://localhost:8000`.

**Useful commands:**

```bash
# View logs
docker logs -f game-gen

# Stop the container
docker stop game-gen

# Restart the container
docker start game-gen

# Remove and rebuild
docker rm game-gen
docker build -t ai-game-generator ./backend
```

### Frontend Setup

```bash
cd frontend

# Install dependencies
npm install

# Run development server
npm run dev
```

The frontend will be available at `http://localhost:3000`.

## Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `ANTHROPIC_API_KEY` | Yes | Your Anthropic API key |
| `CONTEXT7_API_KEY` | No | Context7 API key for enhanced Phaser documentation |
| `CORS_ORIGINS` | No | Allowed origins (default: `http://localhost:3000,http://localhost:5173`) |

## API Documentation

See [docs/API.md](docs/API.md) for detailed API documentation.

## License

MIT License
