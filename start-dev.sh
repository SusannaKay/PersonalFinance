#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FRONTEND_DIR="$PROJECT_DIR/frontend"
BACKEND_URL="http://127.0.0.1:8001"
FRONTEND_URL="http://127.0.0.1:5173"

BACKEND_PID=""
FRONTEND_PID=""

cleanup() {
  echo ""
  echo "🛑 Spengo PersonalFinance..."
  if [[ -n "${FRONTEND_PID:-}" ]] && kill -0 "$FRONTEND_PID" 2>/dev/null; then
    kill "$FRONTEND_PID" 2>/dev/null || true
  fi
  if [[ -n "${BACKEND_PID:-}" ]] && kill -0 "$BACKEND_PID" 2>/dev/null; then
    kill "$BACKEND_PID" 2>/dev/null || true
  fi
  wait 2>/dev/null || true
  echo "Fatto."
}
trap cleanup EXIT INT TERM

require_command() {
  if ! command -v "$1" >/dev/null 2>&1; then
    echo "❌ Comando mancante: $1"
    exit 1
  fi
}

wait_for_url() {
  local url="$1"
  local name="$2"
  local attempts="${3:-40}"

  for ((i=1; i<=attempts; i++)); do
    if curl -fsS "$url" >/dev/null 2>&1; then
      echo "✅ $name pronto: $url"
      return 0
    fi
    sleep 0.5
  done

  echo "⚠️  $name non ha risposto subito su $url, ma il processo è avviato."
  return 0
}

require_command curl
require_command npm

if [[ ! -d "$PROJECT_DIR/.venv" ]]; then
  echo "❌ Virtualenv non trovata: $PROJECT_DIR/.venv"
  echo "Crea prima l'ambiente con: python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt"
  exit 1
fi

if [[ ! -f "$PROJECT_DIR/run_api.py" ]]; then
  echo "❌ Non trovo run_api.py in $PROJECT_DIR"
  exit 1
fi

if [[ ! -d "$FRONTEND_DIR" ]]; then
  echo "❌ Non trovo la cartella frontend: $FRONTEND_DIR"
  exit 1
fi

if [[ ! -d "$FRONTEND_DIR/node_modules" ]]; then
  echo "📦 node_modules non trovato: installo dipendenze frontend..."
  (cd "$FRONTEND_DIR" && npm install)
fi

echo "🚀 Avvio PersonalFinance"
echo "Backend:  $BACKEND_URL"
echo "Frontend: $FRONTEND_URL"
echo "Premi Ctrl+C qui per spegnere entrambi."
echo ""

(
  cd "$PROJECT_DIR"
  source "$PROJECT_DIR/.venv/bin/activate"
  python run_api.py
) &
BACKEND_PID=$!

wait_for_url "$BACKEND_URL/docs" "Backend"

(
  cd "$FRONTEND_DIR"
  npm run dev -- --host 127.0.0.1
) &
FRONTEND_PID=$!

wait_for_url "$FRONTEND_URL" "Frontend"

echo ""
echo "✨ Tutto avviato. Apri: $FRONTEND_URL"
echo "Logs backend/frontend qui sotto. Ctrl+C per uscire."
echo ""

wait "$BACKEND_PID" "$FRONTEND_PID"
