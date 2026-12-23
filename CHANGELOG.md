# FaceGallery changes

## 0.2.3 · Windows x64 prerelease · 2026-12-23

First GitHub installer. This release collects the local 0.2.0–0.2.2 updates below for users of the earlier source build.

- Bundles the MIT license for FaceGallery alongside third-party notices. Includes a downloadable SHA-256 checksum.
- Adds a visual quick start with screenshots from an isolated catalogue of generated portraits, a guide to reviewing uncertain matches and a gallery benchmark chart.
- Checks the packaged service version against the desktop package in the restart test.
- Keeps the storage identifier, schema 7, YuNet and SFace versions and recognition thresholds unchanged from 0.2.2.

The installer is unsigned. See the [release notes](docs/releases/v0.2.3.md) for upgrade steps and known limitations.

## 0.2.2 · Local Windows x64 update

- Queue renames and confirmed merges alongside Review decisions. Keep the current screen and allow edits to unrelated people during saves.
- Open rename dialogs from the displayed card. Prepare the shared-photo check for a merge in the background.
- Show pending and failed changes across views. Retry or dismiss failed saves from People or Review. Keep the existing schema, storage and recognition data.

## 0.2.1 · Local Windows x64 update

- Keep reviewing while confirmations, rejections and skips save in order. Preserve selections on other cards and show failed saves with retry controls.
- Reduce repeated queries and portrait refreshes. Allow accepted edits to resume after a restart and defer normal exit during saving.
- Retain catalogue schema 7 and existing recognition versions. No new recognition pass is required for the update.

## 0.2.0 · Windows x64 release candidate

- Includes the Python runtime, local service, folder dialogs, YuNet and SFace models in a Windows installation. The app keeps its existing storage identifier.
- Loads both models from verified bytes so installation paths can contain Unicode characters. Uninstall preserves catalogue storage and removes only the app's own matching startup command.
- Pages People results on the local service, improves large Library queries, limits concurrent previews and avoids repeated work for unchanged recognition profiles.
- Limits OpenCV threads by performance mode. Balanced reduces CPU usage and may take longer to finish indexing.
- Guards against simultaneous launches sharing a configuration and displays app and model information in Settings.
- Retains 9.3 theme and zoom settings. Existing catalogue upgrades still require confirmation and a verified backup. No new embedding format or recognition thresholds.

See [installation and recovery](docs/packaging.md), [performance](docs/performance.md) and [outstanding release checks](docs/release-checklist.md). This build is unsigned.

## Milestone 9.3

Larger portraits, independent photo and People zoom, scroll restoration, a choice of Light, Dark or System, and a simplified library update prompt.
