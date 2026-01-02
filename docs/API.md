# API Documentation

Base URL: `http://localhost:8000`

## Endpoints

### Generate Game

Create a new game from a natural language prompt.

**POST** `/api/generate`

#### Request Body

```json
{
  "prompt": "string (required) - Description of the game to create",
  "game_id": "string (optional) - Custom game ID, auto-generated if not provided"
}
```

#### Response

```json
{
  "game_id": "string - Unique identifier for the game",
  "status": "string - 'success' or 'failed'",
  "message": "string - Human-readable status message",
  "game_url": "string | null - URL to play the game (if successful)",
  "turns": "number - How many agent turns it took"
}
```

#### Example

```bash
curl -X POST http://localhost:8000/api/generate \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Create a snake game where the snake moves with arrow keys and eats food to grow longer"
  }'
```

Response:
```json
{
  "game_id": "a8a30c5e-42a3-4739-8324-80c505833083",
  "status": "success",
  "message": "Game generated successfully in 3 turns",
  "game_url": "/games/a8a30c5e-42a3-4739-8324-80c505833083/dist/index.html",
  "turns": 3
}
```

---

### Get Game Status

Check the status of a generated game.

**GET** `/api/game/{game_id}/status`

#### Path Parameters

| Parameter | Type | Description |
|-----------|------|-------------|
| game_id | string | The game's unique identifier |

#### Response

```json
{
  "game_id": "string",
  "exists": "boolean - Whether the game exists",
  "build_status": "string | null - 'success', 'failed', or 'unknown'",
  "game_url": "string | null - URL to play (if built successfully)"
}
```

#### Example

```bash
curl http://localhost:8000/api/game/a8a30c5e-42a3-4739-8324-80c505833083/status
```

Response:
```json
{
  "game_id": "a8a30c5e-42a3-4739-8324-80c505833083",
  "exists": true,
  "build_status": "success",
  "game_url": "/games/a8a30c5e-42a3-4739-8324-80c505833083/dist/index.html"
}
```

---

### Get Game Source Code

Retrieve the generated TypeScript source code.

**GET** `/api/game/{game_id}/code`

#### Path Parameters

| Parameter | Type | Description |
|-----------|------|-------------|
| game_id | string | The game's unique identifier |

#### Response

```json
{
  "game_id": "string",
  "code": "string - The TypeScript source code"
}
```

#### Example

```bash
curl http://localhost:8000/api/game/a8a30c5e-42a3-4739-8324-80c505833083/code
```

---

### List All Games

Get a list of all generated game IDs.

**GET** `/api/games`

#### Response

```json
["game_id_1", "game_id_2", "game_id_3"]
```

#### Example

```bash
curl http://localhost:8000/api/games
```

---

### Delete Game

Delete a generated game and all its files.

**DELETE** `/api/game/{game_id}`

#### Path Parameters

| Parameter | Type | Description |
|-----------|------|-------------|
| game_id | string | The game's unique identifier |

#### Response

```json
{
  "message": "Game {game_id} deleted successfully"
}
```

#### Example

```bash
curl -X DELETE http://localhost:8000/api/game/a8a30c5e-42a3-4739-8324-80c505833083
```

---

### Health Check

Check if the API is running and configured correctly.

**GET** `/health`

#### Response

```json
{
  "status": "healthy",
  "template_exists": true,
  "generated_games_dir_exists": true,
  "api_key_configured": true
}
```

---

## Playing Games

Once a game is generated successfully, you can play it by navigating to:

```
http://localhost:8000/games/{game_id}/dist/index.html
```

The games are served as static files from the `/games` path.

---

## Error Responses

### 400 Bad Request

```json
{
  "detail": "Game prompt cannot be empty"
}
```

### 404 Not Found

```json
{
  "detail": "Game not found"
}
```

### 500 Internal Server Error

```json
{
  "detail": "AI generator not initialized. Check ANTHROPIC_API_KEY."
}
```

---

## Rate Limits

The API does not implement rate limiting, but be aware that:
- Each game generation makes multiple API calls to Anthropic
- Complex games may take 30-60 seconds to generate
- The Anthropic API has its own rate limits

---

## WebSocket Support (Future)

Future versions may include WebSocket support for real-time generation progress updates.

