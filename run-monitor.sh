#!/usr/bin/env bash
# Open the AdaptiShield live monitor, and optionally start experiments.
#
#   ./run-monitor.sh                 start the page (if not running) and open it
#   ./run-monitor.sh all             ... and run every experiment, one after another
#   ./run-monitor.sh all 3           ... every experiment, first 3 cases of each (quick check)
#   ./run-monitor.sh run ladder      ... one experiment (any name from monitor/README.md)
#   ./run-monitor.sh stop            stop the page (experiments keep running)
#
# Experiments run in their own processes, so closing the page, this terminal or the
# server never stops them. Pause, Play, Cancel and Resume are on the page.
# PORT=9000 ./run-monitor.sh  uses another port.

set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

PORT="${PORT:-8765}"
URL="http://127.0.0.1:${PORT}"
PY="./venv/bin/python"
LOG="logs/monitor-server.log"
PIDFILE="logs/monitor-server.pid"
mkdir -p logs

server_up() { curl -fsS "${URL}/api/runs" >/dev/null 2>&1; }

post() {   # post <path> <json>; prints the reply, fails on an HTTP error
  local out code
  out=$(curl -sS -w $'\n%{http_code}' -X POST "${URL}$1" -H 'Content-Type: application/json' -d "$2")
  code="${out##*$'\n'}"; out="${out%$'\n'*}"
  echo "$out"
  [[ "$code" == 2* ]]
}

if [[ "${1:-}" == "stop" ]]; then
  if [[ -f "$PIDFILE" ]] && kill "$(cat "$PIDFILE")" 2>/dev/null; then
    rm -f "$PIDFILE"; echo "page stopped (experiments keep running)"
  else
    echo "no server started by this script is running"
  fi
  exit 0
fi

[[ -x "$PY" ]] || { echo "venv not found at $PY"; exit 1; }

if ! curl -fsS http://localhost:11434/api/tags >/dev/null 2>&1; then
  echo "WARNING: Ollama is not answering on port 11434. Experiments will fail."
  echo "         Start it with:  sudo systemctl start ollama"
fi

if server_up && ! curl -fsS "${URL}/api/suites" >/dev/null 2>&1; then
  echo "An older monitor server is running on port ${PORT} without Run all / Pause / Cancel."
  echo "Stop it (Ctrl+C in its terminal, or: pkill -f 'monitor.server') and run this again."
  exit 1
fi

if server_up; then
  echo "page already running at ${URL}"
else
  echo "starting the page at ${URL} (log: ${LOG})"
  nohup "$PY" -m monitor.server --port "$PORT" >"$LOG" 2>&1 &
  echo $! >"$PIDFILE"
  for _ in $(seq 1 50); do server_up && break; sleep 0.2; done
  server_up || { echo "the server did not start; see ${LOG}"; tail -20 "$LOG"; exit 1; }
fi

case "${1:-}" in
  all)
    if [[ -n "${2:-}" ]]; then body="{\"limit\": ${2}}"; else body='{"limit": null}'; fi
    echo "starting Run all ${2:+(first ${2} cases of each)}"
    post /api/suites/start "$body" || { echo "not started (see the reason above)"; }
    ;;
  run)
    [[ -n "${2:-}" ]] || { echo "usage: $0 run <experiment> [limit]"; exit 1; }
    if [[ -n "${3:-}" ]]; then body="{\"experiment\": \"${2}\", \"limit\": ${3}}"; else body="{\"experiment\": \"${2}\"}"; fi
    echo "starting ${2}"
    post /api/runs/start "$body" || { echo "not started (see the reason above)"; }
    ;;
  "") ;;
  *) echo "unknown option '${1}'. Use: all [limit] | run <experiment> [limit] | stop"; exit 1 ;;
esac

if command -v xdg-open >/dev/null 2>&1; then
  xdg-open "$URL" >/dev/null 2>&1 &
  echo "opened ${URL} in your browser"
else
  echo "open ${URL} in your browser"
fi
echo "stop the page later with: $0 stop"
