---
id: SOP-GIT-05
title: Git Detached HEAD and Index Lock Recovery
access_level: employee
owner: developer-productivity
last_reviewed: 2026-11-12
severity_default: Low
---

## Scope

Applies to local Git repositories where a developer enters a detached HEAD state after checking out a commit hash/tag, hits a stale `.git/index.lock` error after an interrupted IDE operation, or needs safe recovery from an aborted merge.

## Error Signatures

- `You are in 'detached HEAD' state`
- `fatal: Unable to create '.git/index.lock': File exists`
- `Another git process seems to be running in this repository`
- `error: Merging is not possible because you have unmerged files`
- `fatal: You have not concluded your merge (MERGE_HEAD exists)`

## Probable Root Cause

Checking out a raw commit SHA, remote tracking ref, or tag places Git in detached HEAD mode so new commits are not attached to a named branch. Separately, if an editor, rebase, or terminal crashes mid-command, Git leaves behind `.git/index.lock` to prevent concurrent index corruption, blocking subsequent commits, checkouts, or merges until verified and removed.

## Resolution Steps

1. Run `git status` to confirm whether you are in detached HEAD state, in an incomplete merge, or blocked by a lock file.
2. If you made commits in detached HEAD state and want to preserve them, create a rescue branch immediately by replacing `<BRANCH_NAME>` with a short descriptive name (for example `fix-login`).
3. Use `git reflog -n 10` to verify commit hashes if you already switched away from detached commits and need to locate the last commit SHA.
4. If `.git/index.lock` blocks execution, verify no Git process is currently running (check Task Manager or run `tasklist /FI "IMAGENAME eq git.exe"` on Windows), then remove only the `.git/index.lock` file.
5. If an incomplete merge is blocking work and you want to return cleanly to the pre-merge state, run `git merge --abort`.

## CLI Fix

```bash
git status
git switch -c rescue/<BRANCH_NAME>
git reflog -n 10
git merge --abort
```

## Verification

Run `git status` and `git branch --show-current`. Output must show an active branch name (not detached HEAD), no `MERGE_HEAD` warning, and no `.git/index.lock` errors when staging a file.

## Escalation Criteria

Escalate to IT Support if `git fsck --full` reports corrupt objects inside `.git/objects`, or if antivirus real-time scanning repeatedly locks `.git/index.lock` during normal IDE operations.
