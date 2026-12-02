---
description: Commit, push, create PR, squash merge, and clean up after a feature is complete
allowed-tools: Read, Grep, Glob, Bash, mcp__github__create_pull_request, mcp__github__merge_pull_request, mcp__github__delete_branch
---

# Ship Feature

Automate the complete GitHub shipping workflow after a feature implementation is complete.

## Step 1 — Identify Current Branch

Run:

```bash
git branch --show-current
git status
```

Store the current branch as `CURRENT_BRANCH`.

Rules:
- Never commit directly to `main`.
- If the current branch is `main`, stop and report.
- Confirm that the current branch contains the feature being shipped.
- Do not discard existing user changes.

## Step 2 — Review Changes

Run:

```bash
git status --short
git diff
git diff --staged
git log main..HEAD --oneline
```

Read the relevant feature specification from `.claude/specs/`.

Review all modified, staged, and untracked files.

Check for:
- Unexpected file modifications.
- Sensitive information or credentials.
- `.env` files.
- `.venv` directories.
- Cache files.
- Local database files.
- Unrelated changes.

Never commit secrets, credentials, or unrelated user files.

If unexpected or sensitive files are found, stop and ask the user.

## Step 3 — Generate Commit Message

Analyze the changes and relevant feature specification.

Generate an appropriate Conventional Commit message.

Use these conventions:

- `feat:` New feature
- `fix:` Bug fix
- `refactor:` Code restructuring
- `test:` Test-related changes
- `docs:` Documentation changes
- `chore:` Maintenance or configuration

Examples:

```text
feat: implement expense editing functionality
fix: prevent unauthorized expense updates
test: add expense editing test coverage
```

Stage only the reviewed feature files.

Run:

```bash
git add <reviewed-files>
git diff --cached
```

Commit:

```bash
git commit -m "feat: describe the implemented feature"
```

Verify that the commit succeeds.

## Step 4 — Push Feature Branch

Push the current feature branch:

```bash
git push -u origin "$CURRENT_BRANCH"
```

If the branch already has an upstream, a normal push is also acceptable.

Verify that the remote branch contains the latest commit.

If pushing fails, stop and report the error.

## Step 5 — Check GitHub Issues

Check the repository's open GitHub issues.

If GitHub CLI is available and authenticated, run:

```bash
gh issue list --state open
```

Provide:
- Total number of open issues.
- Issue numbers and titles.
- A brief summary of relevant issues.
- Any issues related to the current feature.

Do not close or modify issues automatically.

If issue information cannot be retrieved, report that clearly.

## Step 6 — Create Pull Request

Check whether a pull request already exists for the current feature branch.

If one does not exist, create a new pull request targeting `main` using GitHub MCP.

PR title should follow Conventional Commit style.

Example:

```text
feat: implement expense editing functionality
```

PR description must include:

### Summary
- What was implemented.
- Why the feature was needed.

### Implementation Details
- Backend changes.
- Database changes.
- API changes.
- Frontend changes, if applicable.

### Testing
- Tests performed.
- Test results.
- Any known limitations.

### References
- Relevant feature specification.
- Related GitHub issues, if applicable.

Verify that the PR was successfully created.

If PR creation fails, stop immediately. Never proceed to merge.

## Step 7 — Review Pull Request

Before merging, verify:

- PR targets `main`.
- All intended changes are included.
- CI checks have completed successfully.
- Tests are passing.
- No unresolved merge conflicts exist.
- No unresolved blocking review comments exist.
- The final diff matches the feature specification.

If any blocking issue exists, stop and report it.

Do not bypass branch protection rules or required reviews.

## Step 8 — Squash Merge

Merge the pull request using GitHub MCP.

Always use:

```text
squash
```

Verify:
- The PR status is merged.
- The merge commit exists.
- The target branch is `main`.

Never proceed if the merge fails.

## Step 9 — Delete Remote Feature Branch

After confirming the PR was successfully merged, delete the remote feature branch using GitHub MCP.

Delete only:

```text
CURRENT_BRANCH
```

Never delete `main`.

Verify that the remote feature branch has been deleted.

## Step 10 — Switch to Main and Pull Latest

Run:

```bash
git switch main
git pull origin main
```

Verify that local `main` is synchronized with `origin/main`.

## Step 11 — Delete Local Feature Branch

Delete the local feature branch:

```bash
git branch -d "$CURRENT_BRANCH"
```

Only delete it after confirming the PR was successfully merged.

Never use force deletion.

## Step 12 — Final Verification

Run:

```bash
git branch --show-current
git status
git log -1 --oneline
git branch
```

Confirm:
- Current branch is `main`.
- Latest changes are synchronized.
- Working tree is clean.
- Local feature branch is deleted.
- Remote feature branch is deleted.
- Pull request is successfully merged.

If any operation fails, report the exact failure instead of claiming success.

---

## Final Summary

Print:

--------------------------------------------------

/ship-feature complete

✓ Committed — <message>
✓ Pushed — <branch>
✓ PR created and merged
✓ Remote branch deleted
✓ Switched to main
✓ Local branch deleted

Next: run /create-spec for the next feature

--------------------------------------------------

## Rules

- Never commit directly to `main`.
- Always use squash merge.
- Always delete both remote and local branches after merge.
- If GitHub MCP is not connected, stop and say:

  "GitHub MCP is not connected. Run /mcp to check connection."

- If push fails due to no upstream, use:

  `git push -u origin CURRENT_BRANCH`

- Never proceed to merge if PR creation fails.
- Never delete the feature branch before confirming successful merge.
- Never force-delete branches.
- Never overwrite or discard uncommitted user changes.
- Never commit secrets, credentials, `.env`, or local environment files.
- Never bypass branch protection or required CI checks.
- Verify every GitHub operation before reporting success.
- If any step fails, stop and report the reason.