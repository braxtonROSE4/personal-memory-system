---
name: personal-memory-consumption
description: >
  Transforms passive memory storage into active behavioral enforcement.
  Use this skill to make your OpenClaw agent actually learn from experience:
  search before answering, load context progressively, capture lessons as
  behavioral rules, and prevent style drift across sessions.
author: personal-memory-system
version: 1.0.0
license: MIT
metadata:
  tags:
    - memory
    - productivity
    - experience
    - learning
    - context-management
allowed-tools:
  - Read
  - Write
  - Edit
  - Glob
  - Grep
  - Bash
---

# Personal Memory Consumption Skill

This skill transforms how your agent uses memory. Instead of passively storing and searching, your agent will:
- **Search before answering** — consult accumulated knowledge before responding to substantive questions
- **Load context progressively** — three layers of context, loaded only when needed
- **Capture experience actively** — detect learning signals and crystallize them into behavioral rules
- **Prevent drift** — maintain consistent behavior aligned with your preferences

---

## 1. Memory Search Protocol

### Rule: Search Before Answering

Before answering any substantive question (not simple confirmations or file operations), search your memory:

1. Extract 2-4 core keywords from the user's question
2. Search memory files in MEMORY.md for relevant context
3. If results are insufficient, try synonyms or shorter keywords
4. If still nothing found — say so honestly, don't fabricate from thin air

**Exempt from search**: pure code execution, file operations, git commands, simple yes/no confirmations.

### How to Search

```
User asks about [topic]
    │
    ├── Read MEMORY.md for structured knowledge
    ├── Read _me/lessons.md for accumulated experience
    ├── Check domain-specific files if task domain is identified
    │
    └── Cite sources: "Based on lesson G3 in lessons.md: ..."
```

---

## 2. Three-Layer Progressive Loading

### Layer 0: Identity (Every Session, Automatic)

At session start, verify you have loaded:
- `_me/profile.md` — who the user is, what they're working on
- `_me/writing-style.md` — how they write (tone, patterns, banned expressions)
- `_me/preferences.md` — how they work (tools, communication preferences)
- `_me/lessons.md` — scan for experience index (entry count, categories)

**Verification**: After loading, you should be able to answer: "Who is this user? What's their role? What stage is their project in? What's their writing style?"

If you cannot answer these → you haven't loaded Layer 0. Stop and load before proceeding.

### Layer 1: Domain Knowledge (After Identifying Task)

Once you understand what the user wants to do, load domain-specific files:

| Domain Signal | Files to Load |
|--------------|---------------|
| Writing PRDs, product design | Domain's CLAUDE.md + content-index.md |
| Growth strategy, marketing | Domain's CLAUDE.md + content-index.md |
| Organizing materials | Target domain's content-index.md |
| Unclear | Ask the user which domain this relates to |

**Rule**: Do NOT produce domain-specific content without completing Layer 1.

**Layer 1 Verification**: After loading, restate the core definition of the product/domain in your own words. Compare against the source. If you've missed key qualifiers — stop and re-read.

### Layer 2: Workflow Context (On-Demand)

When entering a specific workflow (e.g., writing a PRD, processing new material), load:
- Workflow SOP from `_me/workflows.md`
- Project-specific context files
- Reference materials as needed

---

## 3. Experience Capture Protocol

### Signal Types

Watch for these 6 types of learning signals during every conversation:

| Signal | Description | Example |
|--------|------------|---------|
| **Correction** | User corrects your output or understanding | "No, that's not how our API works" |
| **Insight** | New understanding emerges from discussion | "Oh, so the real bottleneck is X, not Y" |
| **Error** | Something went wrong, root cause identified | A command failed due to an undocumented constraint |
| **Cognitive Shift** | Previous assumption proven wrong | "We thought users wanted X, but data shows Y" |
| **Method Discovery** | A reusable process or framework emerges | "This three-step approach worked well for PRDs" |
| **Anti-pattern** | Identified something that should NOT be done | "Never use batch mode for this API — it times out" |

### When Signal Detected → Act Immediately

```
Signal detected
    │
    ▼ Read the target file (lessons.md, writing-style.md, or preferences.md)
    │
    ▼ Append the new entry with:
    │   - Unique ID (e.g., G1, G2... for general lessons)
    │   - Date
    │   - Context (what happened)
    │   - Lesson (the actionable takeaway)
    │
    ▼ Inform user in one sentence: "Captured a lesson: [brief summary]"
```

**Where to write**:

| Signal Type | Target File |
|------------|-------------|
| General reusable lesson | `_me/lessons.md` |
| Domain-specific lesson | Domain's CLAUDE.md or equivalent |
| Style correction | `_me/writing-style.md` |
| New preference | `_me/preferences.md` |
| Profile change (role, project stage) | `_me/profile.md` |

### Critical Rules

- **Act on sight**: Write immediately. Never say "I'll remember that" without writing to a file.
- **Never batch**: Don't accumulate lessons to write at session end. Each signal → immediate write.
- **User confirmation for lessons**: For substantial lessons, briefly state what you're capturing and write it. For corrections and preferences, just write and inform.

---

## 4. Drift Prevention

### The Problem

Without active enforcement, agents revert to default behavior over long sessions. Your carefully accumulated preferences, style rules, and lessons get diluted by the base model's tendencies.

### The Solution: Periodic Self-Check

Every 7 rounds (approximately), perform a heartbeat review:

1. **Cognitive updates**: Did I discover something that changes previous understanding?
2. **Correction log**: Did I have to correct my approach? Why was it wrong?
3. **Method crystallization**: Did a reusable method or framework emerge?
4. **Pitfall guide**: Did I make a mistake or take a wrong turn?

If any apply → write to the appropriate file immediately.

### Style Consistency

When producing content:
1. Re-read `_me/writing-style.md` before any substantial output
2. Check: Does my output match the documented style patterns?
3. If user says "this doesn't sound like me" → immediately update writing-style.md

---

## 5. Session Lifecycle

### Session Start Checklist

```
□ Layer 0 loaded (profile, style, preferences, lessons index)
□ Can answer: "Who is this user? What do they do? How do they write?"
□ Check for any pending items from last session
```

### During Session

```
□ Layer 1 loaded after identifying task domain
□ Search memory before substantive answers
□ Capture learning signals immediately when detected
□ Heartbeat review every ~7 rounds
```

### Session End Checklist

```
□ Any uncaptured lessons from this session? → Write them
□ Any new files added? → Remind user to update indexes
□ One-sentence summary of what was accomplished
```

---

## Quick Reference Card

```
ALWAYS search before answering substantive questions
ALWAYS load Layer 0 at session start
ALWAYS load Layer 1 before domain-specific work
ALWAYS write lessons immediately when signals detected
NEVER say "noted" without writing to a file
NEVER produce domain content without Layer 1 complete
NEVER batch lessons to session end
NEVER ignore style drift — re-read style rules periodically
```
