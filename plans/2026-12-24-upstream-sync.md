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
- Fork Konik behaviour kept on top of upstream's uploader refusal fix: a 403 whose body says
  "Queued Worker" (repeated PUT of a file already queued) still marks the file done at once; other
  401/403 stay refused with upstream's retry and give-up logic.
- The upstream `tethering_ip_address()` (device UI reads `HotspotGateway`) targets the NetworkManager
  client the fork replaced; on the fork the gateway lives in the networkd hotspot keyfile, so a saved
  `HotspotGateway` is written into the keyfile at PitStop startup even when there is none yet.

## Steps

- [x] Create backup branch `backup/dev-pre-upstream-sync-20261224` and work branch
      `merge/2026-12-24-upstream-sync` from `dev`, commit this plan first (`ffd6c35dc0`).
- [x] Merge `upstream/dev` (`0576afe9b7`) into the work branch (`2db57043cf`) and resolve the conflict
      files: `openpilot/pitstop/handlers.py`, `hotspot.py`, `tests/test_hotspot.py`, both sunnylink
      layouts, `uploader.py`, the `opendbc_repo` pin. `wifi_manager.py` takes the fork's networkd
      client unchanged (upstream only changed NetworkManager code the fork removed); `params_keys.h`,
      `schema.py`, `server.py`, `backups/manager.py` and `settings_ui.json` auto-merged. Semantic
      adaptations: `test_schema.py` route stub gets a params mock (build_app installs the onroad
      warning middleware), README upstream sync note.
- [x] `opendbc_repo`: merge `P6g9YHK6/opendbc` `dev` (`32fb6bdd`) into `hw1` (`60a97557`), conflict in
      `opendbc/car/tesla/carcontroller.py` keeps the fork's angle steering anchor (`lat_active_prev`)
      on `steer_active`; the new controller test for HW1 with Cooperative Steering off is adapted to
      the anchor (measured angle on the first active frame, full rate step from the next).
- [x] Local checks: ruff repo-wide and on changed opendbc files, codespell with `.codespellignore` on
      touched files, indentation and dependency checks, py_compile. openpilot unit tests ran in the WSL
      Ubuntu environment (`~/openpilot-venv`, Python 3.12) after building `libparams_c`, `msgq._ipc` and
      `msgq.visionipc._visionipc` with scons (with `-Wno-error`: system gcc flags differ from clang):
      211 PitStop tests OK, 126 navigation/uploader/sunnylink tests OK (1 skipped); Windows venv: 161
      opendbc Tesla + angle steering tests OK (1 skipped). `ty` could not run on the Windows host (the
      venv lacks `raylib_nb` and other Linux-only packages); it runs in CI.
- [x] Independent review rounds by `deepseek-v4.1-flash` and `glm-5.3-flash`: round 1 both
      CHANGES REQUESTED (403 "Queued Worker" upload regression, saved `HotspotGateway` ignored when no
      hotspot keyfile exists, fallback test asserting a successful move, stale nmcli wording, refusals
      entry not pruned for a gone file). Fixed in `beff0a0194`; round 2 both APPROVED.
- [x] Fast-forward `dev` to the reviewed work branch, update this plan status.

## Verification

- [x] Merge is conflict-free and complete: all 17 upstream commits contained (`git merge-base
      --is-ancestor 0576afe9b7 dev`), only `wifi_manager.py` unchanged against `dev` on purpose
      (networkd client); no conflict markers left; `git diff --check` clean.
- [x] Tests/lint: ruff clean repo-wide; codespell clean with `.codespellignore`; py_compile clean;
      WSL Linux: 211 PitStop tests OK, 126 navigation/loggerd uploader/sunnylink tests OK (1 skipped);
      Windows venv: 161 opendbc Tesla + angle steering tests OK (1 skipped). Safety C tests still run in
      CI only (no panda C changes in this sync).
- [x] `git diff` privacy scan (no personal data, no paths outside the repository).
- [x] Plan-match check: diff stays inside the scope above plus the semantic adaptations listed in the
      steps.
- [x] Independent subagent review (`deepseek-v4.1-flash` round 2 APPROVED, `glm-5.3-flash` round 2
      APPROVED at `beff0a0194`).

## Status

- [x] done

