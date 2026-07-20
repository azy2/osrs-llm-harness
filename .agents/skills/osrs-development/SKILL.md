---
name: osrs-development
description: Development and testing workflow for the osrswiki, osrs_math, osrsdps, setup, cache, and test code. Use when modifying, debugging, reviewing, or testing this project.
---

# OSRS Project Development

Keep source changes and persistent project artifacts inside this repository.
Disposable one-off scripts may use the operating system's temporary directory
and must not be committed. Preserve cross-platform support and avoid
dependencies on a particular agent, model, chat product, or harness.

## Workflow

1. Read the relevant subsystem skill and references before changing its code.
2. Reproduce failures with the narrowest test or script possible.
3. Fix reusable gaps in the library rather than hand-parsing around them.
4. Log new, unexpected, reusable failures or missing capabilities in
   `TOOLING_GAPS.md`; check for an existing entry first. Do not log documented
   expected behavior. Update the same entry when fixed rather than deleting it.
5. Run focused tests, then the full suite when practical.
6. Follow `SETUP.md` for environment or credential setup; never collect secrets.

## References

Read [references/testing.md](references/testing.md) for Nix/direnv usage, safe
one-off Python scripts, native Windows notes, test commands, and the tooling-gap
log policy.
