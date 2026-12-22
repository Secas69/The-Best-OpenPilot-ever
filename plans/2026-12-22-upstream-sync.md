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

## Decisions (from the user)

- Take the newest openpilot upstream (`commaai/openpilot` master), except commaai #39712 (tinygrad bump
  and new model pkls) and #39715 (tinygrad IR3 compile): keep the sunnypilot/tinygrad pin `8ece4637`.
- Re-enable Tesla F4 (white/black) panda support by porting xnor's latest panda commits (stm32f4 target).
- Upgrade the msgq submodule through our own fork `Secas69/msgq` (commaai `5ec72fdd`).
- Take openpilot #39719 (networkd, no NetworkManager/D-Bus) and adapt PitStop's hotspot and Wi-Fi
  metered pages to networkd, including the custom hotspot gateway.

## Steps

- [x] Backup branch `backup/dev-pre-upstream-sync-20261222`, work branch
      `merge/2026-12-22-upstream-sync` from `dev`, commit this plan first.
- [x] Merge `upstream/dev` (`cfc9d4c8f`, then follow-up `5a025c0b0`) into the work branch and resolve
      the 30 conflict files (commits `525a7b276`, `60c94eb96`).
- [x] Merge `comma/master` (`9d2c41b2f`): 15 commits taken, #39712 and #39715 excluded in the merge
      resolution (tinygrad pin, model pkl pointers, modeld SConscript/helpers/modeld.py stay at the
      fork state); jeepney removed from pyproject and uv.lock (`0552667baf`).
- [x] `opendbc_repo`: `hw1` rebuilt on sunnypilot/opendbc `4cae2ae0` with the fork commits, merged with
      P6g9YHK6/opendbc dev `69ca8c36`, ported xnor's MG ZS/MG ZS EV and EPS firmware (`bfc26b5d`),
      plus review fixes (`f567b160`: MG safety outside debug builds, NO_SDM1 bit, duplicate route).
- [x] `panda`: `f4` rebuilt on sunnypilot/panda `bb6cef0d` with xnor's 6 F4 commits (`efa9a6ee`);
      F4 flashing enabled in Python and C++ pandad (MCU-type signature, Rivian long-kit handling,
      panda_f4.bin.signed, F4 in SUPPORTED_PANDA_TYPES).
- [x] `msgq_repo`: `Secas69/msgq` fork created, master at commaai `5ec72fdd`, `.gitmodules` and pin
      updated.
- [x] Semantic adaptation: PitStop hotspot/metered to networkd's socket, networkd custom hotspot
      gateway (default 100.100.0.1, keyfile persistence, live restart, DHCP range excluding gateway),
      Sentry mixin wiring into the new PitStop server, duplicate pitstop process entry removed,
      chestnut bundle guard (`987f8badcf`, review commits).
- [x] Local checks: ruff repo-wide, codespell on touched files, py_compile, opendbc tests, privacy
      scan.
- [x] Independent review rounds by `deepseek-v4.1-flash` and `glm-5.3-flash`; all findings fixed and
      re-reviewed until both approved at `ffcbce9827`.
- [x] Fast-forward `dev`, push `dev` and the submodule branches, update this plan status.

## Verification

- [x] ruff (`uvx ruff check openpilot`) clean repo-wide; codespell clean on touched files; py_compile
      clean; uv.lock consistent (`uv lock --check`).
- [x] opendbc tests: `opendbc/car/tesla/tests/test_tesla.py`, angle steering suites, sunnypilot car
      list and docs tests: 158 passed, 139 skipped, 2550 subtests passed; car_list.json regenerated.
      Safety C tests and pitstop unit tests could not run on the Windows host (no C compiler/cffi,
      no fcntl/libparams_c native build); they run in CI (Linux).
- [x] pandad/panda: Python sources compile; panda submodule commits applied cleanly; stm32f4 build
      left to CI/device toolchain.
- [x] `git diff` privacy scan (no personal data, no paths outside the repository).
- [x] Plan-match check: diff stays inside the scope above plus the PitStop/networkd adaptation.
- [x] Independent subagent review (`deepseek-v4.1-flash` and `glm-5.3-flash`):
      round 1 both CHANGES REQUESTED (fixed pandad F4 signature, Rivian generic flash, MG safety
      debug-only, NO_SDM1, duplicate pitstop process, networkd password/gateway/DHCP, C++ pandad F4,
      keyfile guard, chestnut guard, metered connected gate, duplicate route, docs).
      round 2 deepseek found the C++ F4 firmware check against the Rivian long kit (fixed with
      rivian_long_fw.bin.signed in up_to_date) and glm found the mid-range gateway DHCP leak (fixed).
      round 3 deepseek found IPv4Address subtraction TypeError (fixed with int comparison).
      Both APPROVED at `ffcbce9827`.

## Status

- [x] done
