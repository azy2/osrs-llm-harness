---
name: osrs-development
description: Modify, debug, review, or test the osrswiki, osrs_math, osrsdps, setup, cache, and test code in this repository.
---

# OSRS project development

Keep persistent work in this repository and preserve support across operating
systems and agent harnesses.

## Workflow

1. Read each subsystem skill touched by the task and its relevant references.
2. Inspect the current worktree and preserve unrelated changes.
3. Reproduce bugs with the narrowest useful test or script.
4. Fix reusable gaps in the library. Avoid leaving a hand-parsed workaround as
   the permanent path.
5. Record confirmed, reusable failures in `TOOLING_GAPS.md` after checking for
   the same root cause. Update an existing entry when one exists.
6. Run focused checks while iterating, then the full relevant suite when
   practical.
7. Report every requested outcome as complete, failed, or unavailable, with
   the check that supports that status.

Follow `SETUP.md` for provisioning and credentials. Keep secrets outside agent
context.

## Reference trigger

Read [references/testing.md](references/testing.md) before running nontrivial
one-off Python, working on native Windows, selecting test commands, or logging
a tooling gap.
