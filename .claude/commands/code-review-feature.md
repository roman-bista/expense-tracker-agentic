
---
description: Run parallel code quality and security reviews for a completed Spendly feature
argument-hint: "<spec-name>"
allowed-tools: Read, Grep, Glob, Bash(git diff)
---

Run a parallel code review for the feature specified in `$ARGUMENTS`.

## Step 1: Validate Arguments

If no argument is provided, stop and say:

"Please provide a spec name. Usage: /code-review-feature <spec-name>"

Example: `/code-review-feature 07-expense-add`

Verify that `.claude/specs/$ARGUMENTS.md` exists.

If it does not exist, stop and say:

"Spec file not found. Please check the spec name and try again."

---

## Step 2: Gather Context

Read the feature specification:

`.claude/specs/$ARGUMENTS.md`

Get the changes using:

`git diff`

Also inspect untracked files relevant to the feature.

Identify:
- Files changed or newly created
- The feature's intended behavior
- Relevant database changes
- Relevant routes and templates

Only review code related to the specified feature.

---

## Step 3: Launch Parallel Reviews

Invoke both agents simultaneously using the Agent tool.

### Agent 1: spendly-quality-reviewer

Pass the following context:

- Feature specification: `.claude/specs/$ARGUMENTS.md`
- Git diff for the feature
- Changed and newly created source files

Instruction:

Review code quality, maintainability, readability, project structure, and adherence to existing project conventions.

### Agent 2: spendly-security-reviewer

Pass the same context:

- Feature specification: `.claude/specs/$ARGUMENTS.md`
- Git diff for the feature
- Changed and newly created source files

Instruction:

Review security vulnerabilities, authentication, authorization, SQL injection, input validation, and data protection.

Both agents must review the same feature independently and run in parallel.

---

## Step 4: Wait for Both Agents

Wait until both agents have completed their reviews.

Do not modify any source code.

Collect their findings.

---

## Step 5: Produce Combined Report

Present the results in this format:

# Code Review Report — $ARGUMENTS

## 1. Quality Review

Summarize findings from spendly-quality-reviewer.

For each finding include:
- File and location
- What was observed
- Why it matters
- Suggested improvement

## 2. Security Review

Summarize findings from spendly-security-reviewer.

For each finding include:
- File and location
- Security concern
- Potential impact
- Suggested improvement

## 3. Summary

Include:

- Total quality findings
- Total security findings
- Critical issues
- Recommended improvements

## 4. Final Verdict

Choose one:

- READY FOR MERGE — No significant issues found.
- NEEDS ATTENTION — Improvements are recommended.
- SECURITY CONCERNS — Important security issues need attention.

---

## Behavioral Rules

- Never modify source code during a review.
- Never automatically fix reported issues.
- Review only the changed feature.
- Do not report speculative vulnerabilities as confirmed issues.
- Explain findings in beginner-friendly language.
- Distinguish critical problems from optional improvements.
- Respect the existing Spendly architecture and dependencies.
- Both reviewers must complete before producing the final report.
