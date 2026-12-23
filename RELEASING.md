# Releasing

Releases are tag-driven. `.github/workflows/ci.yml` runs the checks on every
push and pull request. A pushed `v*` tag also publishes to the
[Comfy Registry](https://registry.comfy.org/publishers/bno84), after the checks
pass. Publishing and pushes need the maintainer's go-ahead.

## One-time setup

Create a personal access token on the Registry publisher page. Add it to this
repository as an Actions secret named `REGISTRY_ACCESS_TOKEN` (Settings →
Secrets and variables → Actions).

## Monitor checks for 0.2.0

- [x] Modernize DeFizzle Monitor diagnostics. Show repeating share,
  multi-lag repetition, steady ripple, attack level, pre-attack noise
  and stereo wobble. Compare the displayed values with the study
  measurements on the same passages. Check both repair modes, mono
  and stereo, and original-only playback. Mark unavailable comparisons
  clearly and verify that the labels and units make sense in ComfyUI.

## Release

1. Set the new version in `pyproject.toml` (`X.Y.Z`, semantic versioning).
   Commit it, e.g. `build(release): prepare X.Y.Z`.
2. Push `main`: `git push origin main`. Wait for CI to pass on that exact
   commit before tagging. If another commit is added, wait for its CI too.
3. Create a signed, annotated tag on the tested commit. Its message becomes
   the Registry changelog:

   ```bash
   git tag -s vX.Y.Z -m "Short summary

   Longer notes for the Registry's Updates section."
   ```

4. Push only the tag: `git push origin vX.Y.Z`. The tag workflow repeats
   the checks and publishes only after they pass.

## What CI checks before publishing

- The tag matches the `pyproject.toml` version.
- `comfy node validate`: Registry metadata and comfy-cli's security scan.
  The scan's rules (`exec`, `eval`, one-line multi-statements) fail here,
  although comfy-cli itself only warns for now.
- CPU tests, JavaScript syntax checks and widget migration tests.

Before release, verify GPU processing and playback, seeking and looping in ComfyUI.
