# Upstream sync 2026-12-22 (P6g9YHK6, sunnypilot, openpilot 1.0.1, xnor)

Date: 2026-12-22
Branches: dev (work branch `merge/2026-12-22-upstream-sync`, `dev` fast-forwarded after review;
`master` follows later and is out of scope)

## Goal

Bring `dev` from its current upstream state (sunnypilot `273a337e4`, openpilot 1.0) to the newest
state of all four upstreams without losing any fork feature (Tesla HW1 car interface and safety,
FrogPilot speed limit controller, camera sign reader, angle-steering engagement gate, dashcam upload,
Sentry Mode, PitStop and its fork extensions, multi-panda/USB panda stack, fork CI/lint setup,
14 ported cars and the firmware fingerprint batch):

- P6g9YHK6/SunnyPilot-TeslaHW1 `upstream/dev` (`cfc9d4c8f`, 212 commits) which already merges
  sunnypilot/sunnypilot `master` `fa0c401a4` (the 9 sunnypilot commits after `273a337e4`);
- commaai/openpilot `master` `9d2c41b2f` (17 commits after openpilot 1.0), except #39712 (tinygrad
  bump + new model pkls) and #39715 (tinygrad IR3 compile): user decision, keep the sunnypilot
  tinygrad pin `8ece4637`;
- xnor-tech: openpilot `xnor-dev` `1346a3ab2` (pandad multi-panda/USB refresh), opendbc `master-xnor`
  (`6a566acb4` Tesla legacy/MG variants/external panda, `6f035f1c7` Model S HW3 EPS firmware) and
  panda `master-xnor` `a797998a` (stm32f4 target restored, F4 support; relay readback check only on
  H7);
- Tesla F4 panda support re-enabled (user decision): port xnor's 6 panda commits and let pandad flash
  F4 pandas again;
- msgq bump from openpilot #39716 through our own fork `Secas69/msgq` at commaai `5ec72fdd`
  (sunnypilot/msgq is a sync mirror with an identical tree, so nothing is lost).

## Scope

- Superproject: merge of `upstream/dev`, merge of `comma/master`, conflict resolution and semantic
  adaptation. Conflict groups:
  - PitStop: take P6g9YHK6's newer PitStop as base and re-apply the fork additions
    (sentry/dashcam endpoints and panels);
  - `tools/op.sh`: P6g9YHK6's newer fork manager plus fork-specific entries (`tools/forks.conf`);
  - paths where both sides changed: `.codespellignore`, `.github/workflows/tests.yaml`,
    `.gitmodules`, `openpilot/common/hardware/usb.py`, `openpilot/cereal/custom.capnp`,
    `openpilot/common/params_keys.h`, `openpilot/selfdrive/car/card.py`,
    `openpilot/selfdrive/controls/lib/can_api/{__init__,handler,schema}.py`,
    `openpilot/selfdrive/modeld/modeld.py`, `openpilot/selfdrive/selfdrived/selfdrived.py`,
    `openpilot/selfdrive/ui/{mici,sunnypilot}/layouts/settings/developer.py`,
    `openpilot/sunnypilot/modeld_v2/modeld.py`, `openpilot/sunnypilot/models/helpers.py`,
    `openpilot/sunnypilot/selfdrive/controls/controlsd_ext.py`,
    `openpilot/sunnypilot/sunnylink/settings_ui*.json`/`developer.yaml`,
    `openpilot/system/hardware/chestnut/status.py`, `openpilot/system/hardware/hardwared.py`,
    `openpilot/system/manager/process_config.py`, `openpilot/system/updated/updated.py`,
    `openpilot/tools/joystick/joystick_control.py`, `pyproject.toml`,
    `scripts/lint/check_dependencies.py`, `uv.lock`;
  - openpilot merge: `.gitmodules`, `docs/CONTRIBUTING.md`, `launch_chffrplus.sh`, `msgq_repo`,
    `openpilot/common/hardware/comma/hardware.py`, `openpilot/selfdrive/modeld/SConscript`,
    `openpilot/selfdrive/modeld/helpers.py`, `openpilot/selfdrive/modeld/modeld.py`,
    `openpilot/system/ui/lib/wifi_manager.py`, `openpilot/system/ui/mici_setup.py`,
    `openpilot/system/ui/widgets/network.py`, `pyproject.toml`, `tinygrad_repo`, `uv.lock`;
  - revert of commaai #39712 and #39715 after the merge (tinygrad pin stays `8ece4637`, model pkls
    stay at the 1.0 versions);
  - F4 re-enable: `panda` submodule pin and pandad/main-repo places that refuse deprecated F4 pandas.
- Submodules:
  - `opendbc_repo` -> `Secas69/opendbc` `hw1` rebased on sunnypilot/opendbc `4cae2ae0` plus the fork
    commits (angle steering, 14 car ports, Tesla HW1 patch set) plus P6g9YHK6's newer HW1 commits
    (blind spots from parking sensors, stalk cruise/steering, Autopark, alarms, speed units, body
    readouts) plus xnor `6a566acb4` (Tesla legacy refresh, MG-ZS/MG-ZS-EV, aux panda FW query) and
    `6f035f1c7` (Model S HW3 EPS firmware);
  - `panda` -> `Secas69/panda` `f4` rebased on sunnypilot/panda `bb6cef0d` with xnor's 6 commits
    (F4 python support, stm32f4 target restored, include/flasher fixes, MISRA/can_silent fixes,
    safety hardening adaptation, H7-only relay readback) replacing the old partial F4 cherry-pick;
  - `msgq_repo` -> new fork `Secas69/msgq` at commaai `5ec72fdd`;
  - `tinygrad_repo` stays sunnypilot/tinygrad `8ece4637`; `rednose_repo`, `teleoprtc_repo`,
    `openpilot/sunnypilot/neural_network_data` take upstream pins unchanged.
- Out of scope: `master` branch, device deployment, changes in `Secas69/opendbc` or `Secas69/panda`
  outside the described port and rebase, personal data/logs, new features beyond upstream.

## Steps

- [x] Backup branch `backup/dev-pre-upstream-sync-20261222`, work branch
      `merge/2026-12-22-upstream-sync` from `dev`, commit this plan first.
- [ ] Merge `upstream/dev` (`cfc9d4c8f`) into the work branch and resolve the 30 conflict files.
- [ ] Merge `comma/master` (`9d2c41b2f`) and resolve its conflicts; revert commaai #39712
      (`91a66769c`) and #39715 (`b6a49426a`).
- [ ] `opendbc_repo`: rebase `hw1` onto sunnypilot/opendbc `4cae2ae0`, port the newer P6g9YHK6 HW1
      commits and the xnor commits, run the opendbc tests, push `hw1` to `Secas69/opendbc`, write the
      new pin.
- [ ] `panda`: rebuild `f4` on sunnypilot/panda `bb6cef0d` with xnor's 6 F4 commits, re-enable F4
      flashing in pandad/main repo, test, push `f4` to `Secas69/panda`, write the new pin.
- [ ] `msgq_repo`: create `Secas69/msgq` fork at commaai `5ec72fdd`, update `.gitmodules` and pin.
- [ ] Semantic adaptation of fork features (SLC, camera sign reader, angle gate, Sentry, dashcam
      upload, PitStop, multi-panda, static model provisioning) to the merged upstream code.
- [ ] Local checks: ruff, ty, codespell, unit tests, opendbc tests, plan-match and privacy scan.
- [ ] Independent review rounds by `deepseek-v4.1-flash` and `glm-5.3-flash`; fix findings and
      re-review until both approve.
- [ ] Fast-forward `dev`, push `dev` and the submodule branches, update this plan status.

## Verification

- [ ] ruff / ty / codespell clean on the touched Python files; unit tests of affected modules.
- [ ] opendbc tests: Tesla HW1 safety, angle steering tests, ported car tests, car list regenerated.
- [ ] pandad / panda python tests and, if the toolchain is available locally, the stm32f4 build.
- [ ] `git diff` privacy scan (no personal data, no paths outside the repository).
- [ ] Plan-match check: diff stays inside the scope above.
- [ ] Independent subagent review (`deepseek-v4.1-flash` and `glm-5.3-flash`), verdict recorded in
      this plan before the first code commit.

## Status

- [ ] in progress
- [ ] done
