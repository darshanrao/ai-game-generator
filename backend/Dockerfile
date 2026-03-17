FROM python:3.12-slim

WORKDIR /app

# Install system dependencies for Playwright and Node.js
RUN apt-get update && apt-get install -y \
    libnss3 libnspr4 libatk1.0-0 libatk-bridge2.0-0 \
    libcups2 libdrm2 libxkbcommon0 libxcomposite1 \
    libxdamage1 libxfixes3 libxrandr2 libgbm1 libasound2 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install Node.js 20
RUN curl -fsSL https://deb.nodesource.com/setup_20.x | bash - \
    && apt-get install -y nodejs \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Install Playwright browsers
RUN playwright install chromium

# ---- template deps layer (cached unless package.json changes) ----
COPY app/templates/phaser_template/package*.json ./app/templates/phaser_template/
RUN cd ./app/templates/phaser_template && npm install

# ---- rest of application (node_modules already installed above) ----
COPY app/ ./app/

# Create directory for generated games (mount as volume in production)
RUN mkdir -p ./generated_games

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD curl -f http://localhost:${PORT:-8000}/health || exit 1

# Railway injects $PORT; fall back to 8000 for local docker run
CMD uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}
