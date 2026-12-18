#!/usr/bin/env bash
set -euo pipefail

echo "=== AEGIS Quick Setup Script ==="

if [ ! -f ".env" ]; then
  cp .env.example .env
  echo "Created .env from .env.example"
fi

echo "-> Installing backend dependencies..."
cd backend
if command -v uv >/dev/null 2>&1; then
  uv venv .venv --python 3.12 || uv venv .venv
  uv pip install --python .venv/bin/python -r requirements.txt
else
  python3 -m venv .venv
  .venv/bin/pip install --upgrade pip
  .venv/bin/pip install -r requirements.txt
fi
cd ..

echo "-> Installing frontend dependencies..."
cd frontend
npm install
cd ..

echo ""
echo "Setup complete!"
echo "Next steps:"
echo "  1. Start PostgreSQL + Redis: docker compose -f infrastructure/docker-compose.yml up -d postgres redis"
echo "  2. (Optional Local LLM) Install Ollama and run: ollama pull qwen2.5:7b-instruct"
echo "  3. Run backend: ./scripts/run_backend.sh"
echo "  4. Run frontend: ./scripts/run_frontend.sh"
