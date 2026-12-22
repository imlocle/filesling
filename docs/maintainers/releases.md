# Release Guide

FileSling releases are created from Git tags matching `v*`. The release workflow builds the Python distributions and desktop artifacts, then attaches them to a GitHub Release.

## Artifacts

The workflow in `.github/workflows/publish.yml` builds:

- Python wheel and source distribution on Ubuntu.
- `FileSling.dmg` on macOS.
- `FileSling-Windows.zip` on Windows.

It does not publish packages to PyPI. The quality workflow is separate and runs on pushes to `dev` and pull requests targeting `main` or `dev`.

## Before a release

- Review the changes and confirm the working tree is in the state you expect.
- Review `docs/project/changelog.md` and update the version in `pyproject.toml` and `src/utils/constants.py` together.
- Run the quality commands you want to require for this release and review their results.
- Confirm `dev` is ready to merge into `main`.

## Automated release command

The Makefile provides:

```bash
make release V=X.Y.Z
```

This command edits both version fields, commits the version bump, pushes `dev`, checks out `main`, merges and pushes `dev`, creates and pushes the `vX.Y.Z` tag, then checks out `dev` again. It performs real Git operations and does not first verify that the working tree is clean. Review your branch and uncommitted changes before running it. The `sed -i ''` syntax in the Makefile is macOS-specific.

## Manual release steps

If you do not use the Makefile command:

```bash
git checkout dev
# Update pyproject.toml and src/utils/constants.py to the same X.Y.Z version.
git add pyproject.toml src/utils/constants.py
git commit -m "bump version to X.Y.Z"
git push origin dev

git checkout main
git merge dev
git push origin main

git tag vX.Y.Z
git push origin vX.Y.Z
git checkout dev
```

Pushing the tag starts the build and release workflow. Review the GitHub Actions run and the attached artifacts when it completes.

## Local builds

```bash
# Build the wheel and source distribution
python -m build

# Build the macOS app bundle with PyInstaller
./scripts/build_exe.sh

# Build and verify the macOS release disk image
make build-macos
```

The standalone script produces `dist/FileSling.app`. On an Apple Silicon Mac,
use an ARM64 Python 3.13 environment with `requirements.txt`,
`pymobiledevice3`, and `pyinstaller` installed. The `build-macos` target uses
`.venv/bin/python` by default and writes the verified image to
`dist/FileSling.dmg`. The tagged workflow runs the same target.

## Recovery from a failed tagged build

If GitHub cancels the macOS job while it waits for a hosted runner, the build
has yet to run. You can rerun that job or recover the release with a local DMG
when runner capacity remains unavailable.

1. Build from a clean checkout of the exact release tag on an Apple Silicon Mac.
   For tags with the `build-macos` target, run `make build-macos`. For earlier
   tags, follow the macOS build and DMG commands in that tag's
   `.github/workflows/publish.yml` and run `hdiutil verify FileSling.dmg`.
2. Download and extract the successful `dist` and `windows-zip` artifacts from
   the same tagged GitHub Actions run.
3. Check whether a GitHub Release already exists for the tag. If the release
   job was skipped, create a draft using the existing tag and attach the wheel,
   source archive, `FileSling-Windows.zip`, and verified `FileSling.dmg`.
   Review the asset list before publishing.

If a build step itself fails, fix the underlying issue and release from a tag
that includes the fix. Prefer a new patch version when a release has already
been announced or distributed.
