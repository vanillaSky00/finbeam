# Write Issue

A skill that drafts a thin, clean bug issue for a repository: a `[TYPE][Component]` title, pinned permalinks, a copy-pasteable repro, and a control.

## Purpose

Maintainers triage faster when an issue states the trigger, the symptom, and the proof in few words. This skill returns the issue title and body, following the headings and order of one worked example.

## When to Use

- Filing a bug against a repository
- Turning an investigation into an issue a maintainer can reproduce

**Trigger phrases:**
- "Write an issue for this bug"
- "Draft a bug report for this repo"

## How It Works

1. **Title** - `[TYPE][Component] <trigger> <symptom>`, under 90 characters
2. **Pin the version** - link code as `/blob/<tag-or-SHA>/<path>#Lx-Ly`, never `main`
3. **Repro and control** - start from a clean clone of the tag; the control changes one variable and passes
4. **Evidence** - quote errors, status codes, and response bodies verbatim
5. **Cause** - head it "Likely cause", or "Cause" once confirmed; add a Mermaid flowchart with `Proven` / `Hypothesis` edges when the cause crosses several components

If the repo has its own issue template, the skill keeps its headings and applies these rules to the content.

The skill uses [writing-clearly-and-concisely](../writing-clearly-and-concisely/) for the wording.

## Usage Example

**Before:**
> Bug with metadata upload

**After:**
> [BUG][Ingestion] Custom metadata field `source` passes validation but fails with IndexError

## Directory Structure

```
write-issue/
  SKILL.md    # Skill definition, rules, and full example issue
  README.md   # This file
```

## Installation

**Claude Code:**
```bash
cp -r skills/write-issue skills/writing-clearly-and-concisely ~/.claude/skills/
```

`write-issue` links to `writing-clearly-and-concisely`, so copy both.

**Claude.ai:**
Add the skill to project knowledge or paste SKILL.md contents into your conversation.

## Attribution

- Original skill by [vanillaSky00](https://github.com/vanillaSky00)
- Based on vanillaSky00's issue and PR from https://github.com/NVIDIA/NeMo-Retriever/issues/2780#issuecomment-7452339012
- Writing rules from [writing-clearly-and-concisely](../writing-clearly-and-concisely/), originally by joshuadavidthomas ([joshuadavidthomas/agent-skills](https://github.com/joshuadavidthomas/agent-skills), MIT)
