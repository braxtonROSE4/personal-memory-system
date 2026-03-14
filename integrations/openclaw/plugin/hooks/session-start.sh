#!/bin/bash
# PMS SessionStart Hook wrapper for OpenClaw
# Injects Layer 0 identity: profile + style + preferences + experience index + search rules
set -euo pipefail

PLUGIN_DIR="$(cd "$(dirname "$0")/.." && pwd)"
PMS_DIR="${PMS_HOME_PROJECT:-}"

# Resolve PMS installation directory
if [ -z "$PMS_DIR" ]; then
    # Try to read from plugin config
    if [ -f "$PLUGIN_DIR/config.json" ]; then
        PMS_DIR=$(python3 -c "import json; print(json.load(open('$PLUGIN_DIR/config.json')).get('pms_home',''))" 2>/dev/null || true)
    fi
fi

if [ -z "$PMS_DIR" ] || [ ! -d "$PMS_DIR" ]; then
    # Fail-open: no PMS directory configured
    echo '{"continue": true}'
    exit 0
fi

export PMS_HOME_PROJECT="$PMS_DIR"
export PYTHONPATH="$PMS_DIR/.claude/hooks"

exec python3 "$PMS_DIR/.claude/hooks/session-start.py"
