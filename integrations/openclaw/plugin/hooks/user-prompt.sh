#!/bin/bash
# PMS UserPromptSubmit Hook wrapper for OpenClaw
# Format drift prevention + rating capture + optional lesson injection
set -euo pipefail

PLUGIN_DIR="$(cd "$(dirname "$0")/.." && pwd)"
PMS_DIR="${PMS_HOME_PROJECT:-}"

if [ -z "$PMS_DIR" ]; then
    if [ -f "$PLUGIN_DIR/config.json" ]; then
        PMS_DIR=$(python3 -c "import json; print(json.load(open('$PLUGIN_DIR/config.json')).get('pms_home',''))" 2>/dev/null || true)
    fi
fi

if [ -z "$PMS_DIR" ] || [ ! -d "$PMS_DIR" ]; then
    echo '{"continue": true}'
    exit 0
fi

export PMS_HOME_PROJECT="$PMS_DIR"
export PYTHONPATH="$PMS_DIR/.claude/hooks"

exec python3 "$PMS_DIR/.claude/hooks/user-prompt.py"
