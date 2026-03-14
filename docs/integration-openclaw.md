# Integrating PMS with OpenClaw

PMS gives OpenClaw a **Memory Consumption Layer** — the missing piece that turns passive memory storage into active behavioral enforcement. This guide walks you through the complete integration.

---

## What You're Installing

| Component | What It Does |
|-----------|-------------|
| **Identity files** (MEMORY.md + memory/) | Agent knows who you are, how you write, what you prefer — from the first message of every session |
| **PMS Skill** (SKILL.md) | Behavioral rules: search-before-answering, three-layer progressive loading, experience capture protocol, drift prevention |
| **PMS Plugin** (4 Hooks) | Automated enforcement: identity injection, style drift prevention, learning signal detection, session summarization — all via code, not agent self-discipline |

The Skill tells the agent what it _should_ do. The Plugin _makes it happen_ automatically. You need both.

---

## Prerequisites

- OpenClaw installed and working
- Python 3.8+
- A project directory where you use OpenClaw

---

## Installation

### Step 1: Install PMS

```bash
git clone https://github.com/citrolabs/local-personal-memory-system.git
cd local-personal-memory-system
python3 scripts/auto-install.py --name "Your Name"
```

This creates your PMS installation with `_me/` profile files, `.claude/hooks/` scripts, and `config.json`. Note the installation path — you'll need it in Step 4.

### Step 2: Set Up Identity Files

Copy the structured memory templates to your OpenClaw project:

```bash
cp integrations/openclaw/templates/MEMORY.md /path/to/your/project/MEMORY.md

mkdir -p /path/to/your/project/memory
cp integrations/openclaw/templates/_me/profile.md /path/to/your/project/memory/
cp integrations/openclaw/templates/_me/writing-style.md /path/to/your/project/memory/
cp integrations/openclaw/templates/_me/preferences.md /path/to/your/project/memory/
cp integrations/openclaw/templates/_me/lessons.md /path/to/your/project/memory/
```

Edit each file with your actual information:

| File | What to Fill In |
|------|----------------|
| `MEMORY.md` | Name, role, product, stage, active domains |
| `memory/profile.md` | Detailed profile: responsibilities, current focus, key decisions |
| `memory/writing-style.md` | Your tone, expression patterns, banned expressions |
| `memory/preferences.md` | Communication preferences, tools, work habits |
| `memory/lessons.md` | Leave empty — lessons accumulate automatically as you work |

### Step 3: Install the Skill

```bash
cp integrations/openclaw/skill/SKILL.md /path/to/your/openclaw/skills/personal-memory-consumption/SKILL.md
```

Or via URL-based installation (if supported):

```
/skill install https://github.com/citrolabs/local-personal-memory-system/integrations/openclaw/skill/SKILL.md
```

### Step 4: Install the Plugin

Automated:

```bash
cd integrations/openclaw/plugin
python3 setup.py --pms-home /path/to/your/pms-install
```

Or manually:

```bash
cp -r integrations/openclaw/plugin ~/.claude/plugins/personal-memory-consumption
chmod +x ~/.claude/plugins/personal-memory-consumption/hooks/*.sh
# Edit config.json — set pms_home to your PMS installation path
```

Or via environment variable (alternative to editing config.json):

```bash
export PMS_HOME_PROJECT="/path/to/your/pms-install"
```

### Step 5: Verify

Start a new OpenClaw session. You should see all four mechanisms working:

| Mechanism | How to Verify |
|-----------|-------------|
| Identity injection | Agent knows your name, role, and project from the first message |
| Style enforcement | Agent's output matches your documented writing style |
| Search-first behavior | Before answering substantive questions, agent searches accumulated lessons |
| Learning detection | After meaningful work, you see "Captured a lesson: ..." messages |
| Drift prevention | Over long sessions, agent maintains consistent style (doesn't revert to defaults) |
| Session summary | At session end, a structured summary appears in `.claude/memory/sessions/` |

---

## How the Four Hooks Work

```
Session start ──────────── Every user message ──────── After every AI reply ──────── Session end
      │                          │                           │                          │
      ▼                          ▼                           ▼                          ▼
session-start.sh            user-prompt.sh              on-stop.sh               session-end.sh
      │                          │                           │                          │
      ▼                          ▼                           ▼                          ▼
Layer 0 injection:         Drift prevention:            Signal detection:          Summary generation:
• profile                  • re-inject format rules     • 6 signal types           • structured session MD
• writing style            • re-inject banned           • heartbeat review         • extract pending learnings
• preferences                expressions                  every 7 rounds           • trigger index sync
• experience index         • detect ratings             • track file changes       • cleanup work state
• mandatory search rules   • detect frustration         • completion detection
```

### Why Hooks Matter for Experience Capture

Without hooks, experience capture depends entirely on the agent "remembering" to do it. In practice:

- The agent forgets to search lessons before answering → **SessionStart hook forces search rules**
- The agent's style drifts after 10+ messages → **UserPromptSubmit hook re-injects style rules every message**
- A correction happens but the agent doesn't notice → **Stop hook's regex patterns catch 6 types of learning signals automatically**
- Session ends without summary → **SessionEnd hook generates one and extracts pending learnings**

The Skill provides the behavioral framework. The hooks enforce it.

---

## Directory Structure After Installation

```
your-project/
├── MEMORY.md                            # Structured memory entry point (auto-loaded)
├── memory/
│   ├── profile.md                       # Who you are
│   ├── writing-style.md                 # How you write
│   ├── preferences.md                   # How you work
│   └── lessons.md                       # What you've learned (grows over time)
│
├── [openclaw-skills-dir]/
│   └── personal-memory-consumption/
│       └── SKILL.md                     # Behavioral rules (search, load, capture, prevent drift)
│
└── [openclaw-plugins-dir]/
    └── personal-memory-consumption/
        ├── hooks.json                   # Hook registration (4 events)
        ├── config.json                  # PMS installation path
        ├── setup.py                     # Automated installer
        └── hooks/
            ├── session-start.sh         # → Identity injection
            ├── user-prompt.sh           # → Drift prevention
            ├── on-stop.sh               # → Signal detection
            └── session-end.sh           # → Summary generation
```

---

## Configuration

PMS behavior is controlled by `config.json` in your PMS installation directory:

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

---

## FAQ

### Does this replace OpenClaw's built-in memory?

No. PMS works **on top of** OpenClaw's memory infrastructure. OpenClaw handles storage and search; PMS adds the consumption layer that turns stored memories into behavioral rules.

### Will this conflict with other OpenClaw skills or plugins?

No. The PMS Skill adds behavioral rules for memory usage. The Plugin hooks into standard lifecycle events. Neither modifies OpenClaw internals or overrides other components.

### Can I customize the experience categories?

Yes. The 6 signal types (correction, insight, error, cognitive shift, method discovery, anti-pattern) are defined in PMS's pattern files at `PMS_HOME/.claude/hooks/lib/patterns/`. Add, remove, or modify patterns to match your workflow.

### What if I use OpenClaw for multiple projects?

The identity files (MEMORY.md, memory/) are per-project — install them in each project directory. The Plugin is installed once globally. Lessons that are cross-project go in `memory/lessons.md`; domain-specific lessons go in their respective domain files.

### How is this different from just writing a detailed MEMORY.md?

Structure + behavior + enforcement. A detailed MEMORY.md gives the agent information. PMS gives the agent **rules** (Skill) and **automated enforcement** (Plugin). The difference is between "here's some context" and "here's how you must behave, enforced by code."

---

## Troubleshooting

**Agent doesn't load identity**:
- Check plugin `config.json` — is `pms_home` set correctly?
- Does `_me/profile.md` exist in your PMS installation and contain your info?
- Are `.sh` files executable? (`chmod +x hooks/*.sh`)

**Hook timeout errors**:
- Default: 10s for SessionStart/SessionEnd, 5s for others
- Increase timeouts in `hooks.json` if needed

**No learning signals detected**:
- Check that PMS patterns match your language setting in `config.json`
- Patterns are at `PMS_HOME/.claude/hooks/lib/patterns/`

---

## Feedback & Contribution

- Issues: [GitHub Issues](https://github.com/citrolabs/local-personal-memory-system/issues)
- Plugin internals: [`integrations/openclaw/plugin/README.md`](../integrations/openclaw/plugin/README.md)
