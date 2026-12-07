#!/bin/bash
# Double-click to start the tracker and open it in your default browser.
# Resolve symlinks so a Desktop symlink works from any working directory.
SOURCE="${BASH_SOURCE[0]}"
while [ -L "$SOURCE" ]; do
    SOURCE_DIR="$(cd -P "$(dirname "$SOURCE")" && pwd)" || exit 1
    SOURCE="$(readlink "$SOURCE")" || exit 1
    case "$SOURCE" in
        /*) ;;
        *) SOURCE="$SOURCE_DIR/$SOURCE" ;;
    esac
done
PROJECT_DIR="$(cd -P "$(dirname "$SOURCE")" && pwd)" || exit 1
cd "$PROJECT_DIR" || exit 1

fail() {
    printf '\n%s\n' "$1" >&2
    printf 'Press Return to close this window.'
    read -r _
    exit 1
}

PYTHON="$(command -v python3)" || fail 'Python 3 is required to run the tracker.'
URL='http://127.0.0.1:8000'
LOG="$PROJECT_DIR/data/server.log"

is_ready() {
    # Check the tracker API, not just whether something is listening on port 8000.
    curl --silent --fail --max-time 1 "$URL/api/state" 2>/dev/null |
        "$PYTHON" -c 'import json, sys
try:
    s = json.load(sys.stdin)
    expected = {"room", "playroom", "dishwasher", "clothes", "dog"}
    valid = isinstance(s["balance"], int) and isinstance(s["transactions"], list) and {c["id"] for c in s["chores"]} == expected
    sys.exit(0 if valid else 1)
except (ValueError, KeyError, TypeError):
    sys.exit(1)' 2>/dev/null
}

if ! is_ready; then
    mkdir -p "$PROJECT_DIR/data" || fail 'Could not create the data directory.'
    printf 'Starting Harriet’s Chore Tracker…\n'
    nohup "$PYTHON" -u "$PROJECT_DIR/app.py" >> "$LOG" 2>&1 < /dev/null &
    SERVER_PID=$!
    READY=0
    for ((attempt=0; attempt<40; attempt++)); do
        if is_ready; then
            READY=1
            break
        fi
        if ! kill -0 "$SERVER_PID" 2>/dev/null; then
            # Another simultaneous launch may have started the server first.
            if is_ready; then READY=1; break; fi
            tail -n 12 "$LOG" >&2
            fail "The tracker could not start. See $LOG (port 8000 may already be in use)."
        fi
        sleep 0.25
    done
    if [ "$READY" -ne 1 ]; then
        fail "The tracker is taking too long to start. See $LOG and try again."
    fi
fi

open "$URL" || fail "Could not open your browser. Visit $URL manually."
printf '\nThe tracker is open in your browser. You can close this Terminal window.\n'
printf 'The server runs in the background until you stop it or restart your Mac.\n'
