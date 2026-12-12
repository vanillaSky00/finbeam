# Write PR

A skill that drafts or revises a concise PR title and description from the actual diff and a repro of the changed behavior.

## Purpose

A small team reviews faster when a PR says what changed, why, and whether it can be undone. This skill reads the diff against the base branch and fills a fixed template with facts, not filler.

## When to Use

- Preparing a PR for the team's review
- Revising a PR title or description after the diff changes

**Trigger phrases:**
- "Write a PR for this branch"
- "Draft the PR description"

## How It Works

1. **Read the diff** - against the PR's base branch, excluding unrelated local edits
2. **Tag the door** - start the Description with `two-way door` (a revert restores everything) or `one-way door` (migrations, deletions, published APIs, external side effects)
3. **Title** - `type(scope): summary`, with the type matching the ticked Type of Change, under 70 characters
4. **How to Test** - a copy-pasteable repro run on the base branch and this branch (this branch only for a new feature), with the result lines quoted verbatim and the commit SHAs, or `Not needed - <reason>` / `Not run`; unit-test and lint passes don't count as evidence
5. **Return the title and body** - publish to a remote PR only when asked

The skill uses [writing-clearly-and-concisely](../writing-clearly-and-concisely/) for the wording.

## Usage Example

**Before:**
> Update ReviewOutput and metrics.py

**After:**
> fix(metrics): exclude human-review cases from decision accuracy

## Directory Structure

```
write-pr/
  SKILL.md    # Skill definition, rules, and PR template
  README.md   # This file
```

## Installation

**Claude Code:**
```bash
cp -r skills/write-pr skills/writing-clearly-and-concisely ~/.claude/skills/
```

`write-pr` links to `writing-clearly-and-concisely`, so copy both.

**Claude.ai:**
Add the skill to project knowledge or paste SKILL.md contents into your conversation.

## Attribution

- Original skill by [vanillaSky00](https://github.com/vanillaSky00)
- Based on vanillaSky00's issue and PR from https://github.com/NVIDIA/NeMo-Retriever/issues/2780#issuecomment-7452339012
- Writing rules from [writing-clearly-and-concisely](../writing-clearly-and-concisely/), originally by joshuadavidthomas ([joshuadavidthomas/agent-skills](https://github.com/joshuadavidthomas/agent-skills), MIT)
