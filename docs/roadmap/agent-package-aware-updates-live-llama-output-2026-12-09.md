# Agent package-aware updates and live llama.cpp build output

Date: 2026-12-09
Target: IAlocal Agent 0.31.11
Base: `main`

## Objective

Make local Agent updates depend on changes to the deployed Agent package, not arbitrary repository commits. Make the llama.cpp build output observable while the build is running and preserve the concrete failure cause across the final status refresh.

## Design decisions

- Keep `agent/environment-manifest.json` as the authoritative list of Agent runtime modules and support files.
- Compare the installed `source_commit` with the current `main` commit through GitHub's compare endpoint.
- Reinstall only when the Agent version changes or a changed path intersects the installed/latest manifest package, including the installer and manifest.
- Exclude site assets, site pages, documentation, and `agent/tests/**` from Agent deployment decisions.
- Preserve `source_commit` as the revision actually installed. A website-only commit may be recorded as checked, but must never be recorded as installed.
- Fail closed if GitHub omits the changed-file list or returns the 300-file compare cap; never claim the package is current on incomplete evidence.
- Keep the 12-hour systemd user timer and the existing backup/atomic deployment process.

## Runtime output behavior

- The Agent continues to expose a bounded tail of the build log through the existing local status endpoint.
- During an active build, the browser polls every 1.8 seconds and updates a dedicated output panel.
- If the page is reopened while a build or managed server startup is active, background polling resumes every 2.5 seconds until the state stabilizes.
- Preserve the last output and the diagnostics independently; output updates must not overwrite the failure code or systemd diagnostic.
- After the final status refresh, retain the automation exception, Agent build error, systemd diagnostic, and the pre-failure context.
- Build readiness remains distinct from inference validation. The existing capacity preflight, managed loopback health check, and persisted smoke-test gates remain mandatory.

## Validation gates

- Python unit tests cover website-only changes, runtime module changes with unchanged semantic version, new manifest modules, incomplete compare responses, version bumps, and duplicate scheduling.
- Node contract tests cover the live output panel, bounded polling behavior, cache invalidation, and preservation of status-request ordering.
- Chromium V2 verifies that compiler output changes are visible before build completion and that the full build → recommend → start → health → smoke-test flow remains intact.
- Python 3.10 and 3.12 CI, IA Roadmap V1 static quality, and Chromium V2 web quality must pass before merge.
- Physical build and inference on Zyphon remain a separate host-validation gate; browser mocks do not prove hardware execution.

## Acceptance criteria

1. Site-only commits never schedule Agent reinstallation.
2. Any deployed Agent module or installer change is detected even if the semantic version was not incremented.
3. The current release is identified as 0.31.11 in both the Agent source and environment manifest.
4. Build output visibly advances during compilation and after a page reload.
5. A failed workflow leaves the actionable error and original diagnostic visible.
6. Existing resource and inference safety gates are unchanged.
