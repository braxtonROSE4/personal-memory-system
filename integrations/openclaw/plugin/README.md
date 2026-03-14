# PMS Plugin for OpenClaw

This plugin integrates PMS's **Memory Consumption Layer** into OpenClaw through its native Hook system. Instead of relying on Skill instructions (which the agent might ignore), the plugin uses automated hooks that fire at every stage of the session lifecycle.

## What It Does

| Hook | Fires When | What It Does |
|------|-----------|-------------|
| **SessionStart** | Session begins | Injects Layer 0 identity: profile, writing style, preferences, experience index, mandatory search rules |
| **UserPromptSubmit** | Every user message | Drift prevention: re-injects format/style rules. Detects ratings and frustration signals |
| **Stop** | Every agent response | Detects 6 types of learning signals (correction, insight, error, cognitive shift, method discovery, anti-pattern). Heartbeat review every 7 rounds |
| **SessionEnd** | Session ends | Generates structured session summary, extracts pending learnings, triggers index sync, cleanup |

## Skill vs Plugin

| Aspect | Skill (behavioral rules) | Plugin (automated enforcement) |
|--------|--------------------------|-------------------------------|
| How it works | Instructions the agent _should_ follow | Hooks that _automatically_ execute |
| Identity injection | Agent must remember to load files | Auto-injected every session start |
| Drift prevention | Agent must self-check | Auto-injected every user message |
| Signal detection | Agent must recognize signals | Regex patterns fire automatically |
| Session summary | Agent must write summary | Auto-generated on session end |
| Reliability | Depends on agent compliance | Code execution — guaranteed |

## Prerequisites

1. **PMS installed** — You need a working PMS installation with `_me/` profile files filled in and `.claude/hooks/` scripts present
2. **Python 3.8+** — Hook scripts are Python
3. **OpenClaw** — With hook/plugin support

## Installation

### Option 1: Automated setup

```bash
cd integrations/openclaw/plugin
python3 setup.py --pms-home /path/to/your/pms-install
```

This will:
- Copy plugin files to OpenClaw's plugin directory
- Set the `pms_home` path in config.json
- Make hook wrappers executable

### Option 2: Manual setup

1. Copy the entire `plugin/` directory to your OpenClaw plugins location:

```bash
cp -r integrations/openclaw/plugin ~/.claude/plugins/personal-memory-consumption
```

2. Edit `config.json` — set `pms_home` to your PMS installation path:

```json
{
  "pms_home": "/path/to/your/pms-install"
}
```

3. Make hook wrappers executable:

```bash
chmod +x ~/.claude/plugins/personal-memory-consumption/hooks/*.sh
```

### Option 3: Environment variable

Instead of editing config.json, set the `PMS_HOME_PROJECT` environment variable:

```bash
export PMS_HOME_PROJECT="/path/to/your/pms-install"
```

## Architecture

```
OpenClaw Hook Event
    │
    ▼
Shell wrapper (hooks/*.sh)
    │  resolves PMS_HOME_PROJECT
    │  sets PYTHONPATH to PMS hooks
    │
    ▼
PMS Python Hook (session-start.py / user-prompt.py / on-stop.py / session-end.py)
    │  reads _me/ profile files
    │  reads/writes state files
    │
    ▼
JSON output → OpenClaw
    {"continue": true, "systemMessage": "..."}
```

The shell wrappers are thin adapters. All the actual logic lives in PMS's Python hooks, which are reused directly. This means:
- **Single source of truth** — update PMS hooks, plugin automatically gets the update
- **Fail-open** — any error outputs `{"continue": true}`, never blocks conversation
- **No code duplication** — wrappers only resolve paths and delegate

## File Structure

```
plugin/
├── hooks.json              # OpenClaw hook registration (4 events)
├── config.json             # PMS home path configuration
├── setup.py                # Automated installer
├── README.md               # This file
└── hooks/
    ├── session-start.sh    # → PMS session-start.py
    ├── user-prompt.sh      # → PMS user-prompt.py
    ├── on-stop.sh          # → PMS on-stop.py
    └── session-end.sh      # → PMS session-end.py
```

## Verification

After installation, start a new OpenClaw session. You should see:

1. **Layer 0 identity loaded** — The agent knows your name, role, and project from the first message
2. **Style rules active** — The agent follows your documented writing style
3. **Search-first behavior** — Before answering substantive questions, the agent searches lessons
4. **Learning detection** — After meaningful work, you'll see "Captured a lesson: ..." messages

## Troubleshooting

**Agent doesn't load identity**:
- Check `config.json` — is `pms_home` set correctly?
- Check PMS installation — does `_me/profile.md` exist and contain your info?
- Check hook permissions — are `.sh` files executable?

**Hook timeout errors**:
- Default timeout is 10s for SessionStart/SessionEnd, 5s for others
- If your PMS installation is on a slow disk, increase timeouts in `hooks.json`

**No learning signals detected**:
- Signals are detected via regex patterns in `PMS_HOME/.claude/hooks/lib/patterns/`
- Check that the patterns match your language setting in `config.json`

## Configuration

PMS behavior is controlled by `config.json` in your PMS installation directory (not the plugin config):

```json
{
  "user": {
    "language": "en"
  },
  "system": {
    "heartbeat_interval": 7,
    "closing_warning_round": 15,
    "mandatory_search_enabled": true,
    "lesson_injection_enabled": false
  }
}
```

| Setting | Default | Description |
|---------|---------|-------------|
| `user.language` | `"en"` | `"en"` or `"zh"` — affects all hook messages |
| `system.heartbeat_interval` | `7` | Rounds between heartbeat experience reviews |
| `system.closing_warning_round` | `15` | Round at which closing protocol triggers |
| `system.mandatory_search_enabled` | `true` | Force agent to search lessons before answering |
| `system.lesson_injection_enabled` | `false` | Auto-inject matched lessons per user message |
