# Upstream sync 2026-12-24 (P6g9YHK6/SunnyPilot-TeslaHW1)

Date: 2026-12-24
Branches: dev (work branch `merge/2026-12-24-upstream-sync`, backup
`backup/dev-pre-upstream-sync-20261224`; `master` follows later and is out of scope)

## Goal

Bring `dev` from its current upstream state (`P6g9YHK6/SunnyPilot-TeslaHW1` `upstream/dev`
`5a025c0b0`, synced 2026-12-22) to `upstream/dev` `0576afe9b7` (17 commits, 2026-12-22 to
2026-12-23) without losing any fork feature. The new upstream work covers:

- routing choice (`NavRouting`: auto, mapbox, comma, osm) in navd and PitStop Navigate, staying on
  the car's route and asking PitStop for the car's new one, offline routing on the comma from the
  offline maps (`offline_router.py`, road networks per map square, faster route search), reuse of
  the car's last route when it keeps none, Unlink moved under Advanced in the Tesla settings;
- PitStop robustness: startup no longer leaves it down on a failing hotspot or port 80, the Restart
  button restarts in-process (`execv`), warnings before actions that can disturb a drive
  (`onroad_warning.py`), hotspot moved off comma's factory gateway at startup;
- sunnylink: backup UI comes back after a settings restore, backup manager keeps its final status;
- uploader: a refused upload (401/403) is retried with a fresh upload URL instead of counting as
  done;
- Tesla HW1: Cooperative Steering switches soft engage and give-back on HW1 (with opendbc bump
  `69ca8c36` -> `32fb6bdd`), neutral wording in settings.

## Scope

- Files/directories: merge of `upstream/dev` (`0576afe9b7`) into `dev`. Upstream changes 40 files;
  13 of them were also changed locally since `5a025c0b0` and are the expected conflict group:
  `opendbc_repo`, `openpilot/common/params_keys.h`, `openpilot/pitstop/handlers.py`,
  `openpilot/pitstop/hotspot.py`, `openpilot/pitstop/schema.py`, `openpilot/pitstop/server.py`,
  `openpilot/pitstop/tests/test_hotspot.py`,
  `openpilot/selfdrive/ui/sunnypilot/layouts/settings/sunnylink.py`,
  `openpilot/selfdrive/ui/sunnypilot/mici/layouts/sunnylink.py`,
  `openpilot/sunnypilot/sunnylink/backups/manager.py`,
  `openpilot/sunnypilot/sunnylink/settings_ui.json`, `openpilot/system/loggerd/uploader.py`,
  `openpilot/system/ui/lib/wifi_manager.py`.
- Submodules: `opendbc_repo` (`Secas69/opendbc` `hw1`) merges `P6g9YHK6/opendbc` `dev`
  `32fb6bdd` (3 commits: soft engage and give-back on a firm push with `steer_handover.py`,
  neutral wording in Auto Height, readouts and safety comments, Cooperative Steering follow-up)
  on top of the existing `hw1` state `521028d6`; superproject pin bumped to that merge commit.
  No other submodule changes upstream.
- Out of scope: `master` branch, device deployment, `sp`/`comma` remotes (no new commits were in
  scope of this sync), changes in `Secas69/opendbc` or `Secas69/panda` outside the merge above,
  personal data/logs, new features beyond upstream.

## Decisions

- Take all 17 commits of `upstream/dev` as is; fork behaviour and fork-only settings keys stay where
  upstream did not fix the same thing.
- The `opendbc` update is merged into `Secas69/opendbc` `hw1` (not rebased) and the pin bumped in
  the same task.

## Steps

- [ ] Create backup branch `backup/dev-pre-upstream-sync-20261224` and work branch
      `merge/2026-12-24-upstream-sync` from `dev`, commit this plan first.
- [ ] Merge `upstream/dev` (`0576afe9b7`) into the work branch and resolve the conflicts in the 13
      overlapping files, keeping fork additions (Sentry/dashcam endpoints, PitStop fork pages,
      networkd hotspot gateway, fork params keys, uploader fork behaviour, sunnylink fork UI).
- [ ] `opendbc_repo`: merge `P6g9YHK6/opendbc` `dev` (`32fb6bdd`) into `hw1`, bump the superproject
      pin together with the merge.
- [ ] Local checks: ruff, codespell on touched files, py_compile, available PitStop/navigation/
      uploader/sunnylink unit tests that run on the Windows host, opendbc Tesla tests.
- [ ] Independent review rounds by `deepseek-v4.1-flash` and `glm-5.3-flash`; fix all findings and
      re-review until both approve.
- [ ] Fast-forward `dev` to the reviewed work branch, update this plan status.

## Verification

- [ ] Merge is conflict-free and complete: `git diff upstream/dev..HEAD -- <upstream-only files>`
      shows no fork regressions; `git log 5a025c0b0..0576afe9b7` fully contained.
- [ ] Tests/lint: ruff clean on changed files, codespell clean on touched files, py_compile clean;
      unit tests that run on the Windows host pass (PitStop, navigation, uploader, sunnylink
      backups, opendbc Tesla; note anything that cannot run on Windows and must run in CI).
- [ ] `git diff` privacy scan (no personal data, no paths outside the repository).
- [ ] Plan-match check: diff stays inside the scope above.
- [ ] Independent subagent review (`deepseek-v4.1-flash` and `glm-5.3-flash`), verdict recorded.

## Status

- [ ] in progress
- [ ] done
