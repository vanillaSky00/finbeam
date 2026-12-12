---
name: write-pr
description: Draft or revise a concise PR title and description from the actual diff and a repro of the changed behavior. Use when preparing a PR for the team's review, even if the user only says "open a PR", "PR this branch", or "write the PR description".
---

# Write a PR

Keep PRs easy to review for a small team. An issue is not required for each change.

Use [writing-clearly-and-concisely](../writing-clearly-and-concisely/SKILL.md) for the wording: active voice, concrete words, only the detail a reviewer needs.

Return the title and body. Publish or update a remote PR only when asked, using any authorization already given. Preserve Markdown newlines when posting.

## Title

Format: `<type>(<scope>): <imperative summary>`

- `type` matches the ticked Type of Change: `feat`, `fix`, `refactor`, `docs`, `ci`, `perf`.
- `scope`: the area changed, named the way the repo names it.
- Under 70 characters in total. Keep issue and PR numbers in the body, not the title.

Examples:

- Good: `feat(review): route uncertain leave requests to human review`
- Good: `fix(metrics): exclude human-review cases from decision accuracy`
- Good: `fix(deploy): preserve Hermes config ownership`
- Bad: `Sum qty for rows with quoted commas in item names` (no type or scope)
- Bad: `Update ReviewOutput and metrics.py` (vague)

## Rules

- Read the intended diff against the PR's base branch; skip unrelated local edits.
- Start the Description with a tag on its own line, with no explanation after the tag: `two-way door` if a revert fully restores the previous behavior and data, `one-way door` if not (data deletion or migration, schema changes, published APIs or contracts, external side effects).
- Say each fact once in prose. Explain what changed and why in one or two sentences; Changes Made lists only details the Description doesn't give that help the reviewer understand the behavior or a meaningful tradeoff; `Fixes #N` goes only in Related Issues.
- How to Test holds a repro only when the changed behavior needs one: clean checkout, smallest input, copy-pasteable. For a bug fix, link the issue's repro instead of copying its setup, and give only the commands, runnable after that setup, that show the result. Run the repro on the base branch and this branch (this branch only for a new feature), quote verbatim only the result lines that show the change, and record the short commit SHAs.
- Report only results from a repro that actually ran; otherwise write `Not run` with the steps. If no repro is needed, write `Not needed — <reason>` rather than inventing one. Link existing setup docs instead of repeating them.
- Don't list unit tests, linters, formatters, or AI-written test pass counts as testing steps or evidence; show the reproduced behavior instead.
- Tick only verified checklist items; an "if needed" item counts when nothing was needed, and "Self-reviewed" is left for the human author. Link an existing issue or bug record when relevant; don't create one to fill the PR.
- Omit Related Issues and Screenshots when they don't apply; include screenshots only for visible changes when useful. For a tiny change, keep each section to a sentence or short list.
- End agent-drafted bodies with one attribution line, `Generated-by: <tool>` (e.g. `Generated-by: Claude Code`), in place of any default footer; don't claim human review that didn't occur.

## Template

Replace the template's instructions with facts.

````markdown
## Description

`two-way door` or `one-way door`

What changed and why.

## Type of Change

- [ ] New feature
- [ ] Bug fix
- [ ] Refactoring (no functional changes)
- [ ] Documentation update
- [ ] Infrastructure / CI/CD
- [ ] Performance improvement

## Changes Made

- Specific change and its effect.

## How to Test

Repro steps, or `Not needed — <reason>`.

Ran on `<base SHA>` (base branch, omit for a new feature) and `<branch SHA>` (this branch).

Before (base branch, omit for a new feature):
```text
<verbatim result>
```

After (this branch):
```text
<verbatim result>
```

State `Not run` when the required repro has not been executed.

## Checklist

- [ ] Code follows the project's style guidelines
- [ ] Self-reviewed the code for obvious errors
- [ ] Added or updated tests where needed
- [ ] Repro run, or no repro needed with a reason
- [ ] Updated documentation if needed
- [ ] No new warnings or console errors introduced

## Related Issues

Link an existing issue or bug record, if relevant.

## Screenshots

Include only when useful for a visible change.
````
