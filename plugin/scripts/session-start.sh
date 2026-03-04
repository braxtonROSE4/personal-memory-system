#!/bin/bash
PLUGIN_DIR="$(cd "$(dirname "$0")/.." && pwd)"
export PMS_HOME_PROJECT=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['home_project'])" "$PLUGIN_DIR/config.json")
export PYTHONPATH="$PLUGIN_DIR/src"
exec python3 "$PLUGIN_DIR/src/session-start.py"
