# Steering override disengages openpilot without MADS and without Cooperative Steering

Date: 2026-12-25
Branches: dev

## Goal

On a Tesla Model S/X HW1 (`TeslaFlagsSP.MADS_STALK` is set for every HW1 car) a firm turn of the
steering wheel must disengage openpilot again like before the HW1 MADS stalk work, whenever the
`Mads` toggle is off and Cooperative Steering (`TeslaCoopSteering`) is off: `steeringDisengage` ->
`EventName.steerDisengage` -> `ET.USER_DISABLE` (full openpilot disengage with the disengage alert and
the "Steering Pressed" no-entry) and the panda drops `controls_allowed` (`safety.steering_disengage`).

When the `Mads` toggle is on, a firm wheel turn keeps ending only steering (`lkasDisable`, cruise
stays). When Cooperative Steering is on (with MADS off or on), the HW1 `SteerHandover` give-back stays
in charge and openpilot stays engaged. Cars without the `MADS_STALK` flag are unchanged.

## Background

- `CarState.steeringDisengage` is set on `hands_on_level >= 3` or `EAC_INHIBITED` with
  `EAC_ERROR_HIGH_ANGLE_RATE_SAFETY` (`opendbc_repo/opendbc/car/tesla/carstate.py` lines 98-99 and
  195-196 for legacy). `CarEvents.create_common_events` raises `EventName.steerDisengage` on its
  rising edge (`openpilot/selfdrive/car/car_events.py` line 182). `EVENTS[steerDisengage]` has
  `ET.USER_DISABLE` and `ET.NO_ENTRY` (`openpilot/selfdrive/selfdrived/events.py` lines 544-547), so
  the main state machine (`openpilot/selfdrive/selfdrived/state.py` lines 31-33) goes to `disabled`.
- HW1 MADS stalk work changed that:
  - `opendbc_repo/opendbc/car/tesla/interface.py` lines 109-112 set `TeslaFlagsSP.MADS_STALK` (32)
    and `TeslaSafetyFlagsSP.MADS_STALK` (16) unconditionally for `TESLA_MODEL_S_HW1` /
    `TESLA_MODEL_X_HW1` (opendbc commits `7b63c40d` conditional and `33a5f2cf` unconditional).
  - `opendbc_repo/opendbc/safety/modes/tesla_legacy.h` lines 203-212 (opendbc commit `6e6a4729`):
    with `safety_setup.tesla_legacy_mads_stalk` the wheel disengage no longer sets
    `safety.steering_disengage` (so `disengage_on_press` in `opendbc/safety/safety.h` line 334 and
    `generic_rx_checks` never clear `controls_allowed`); instead the rising edge only calls
    `mads_exit_controls(MADS_DISENGAGE_REASON_STEERING_DISENGAGE)`, which touches
    `controls_allowed_lateral` only and does nothing when MADS lateral control is not active.
    This happens regardless of the `Mads` toggle.
  - `openpilot/sunnypilot/selfdrive/car/car_specific.py` lines 46-50 (commit `189d9b7854`): the
    Tesla branch removes `EventName.steerDisengage` from the main events and adds
    `EventNameSP.lkasDisable` to `events_sp` whenever `CP_SP.flags & TeslaFlagsSP.MADS_STALK` is set,
    without checking the `Mads` toggle or Cooperative Steering.
- With the `Mads` toggle off the result is a no-op override: `selfdrived.step()`
  (`openpilot/selfdrive/selfdrived/selfdrived.py` line 695) passes only `self.events` to the main
  state machine, and `ModularAssistiveDrivingSystem.update()` returns early when `enabled_toggle` is
  false (`openpilot/sunnypilot/mads/mads.py` lines 234-235), so the MADS state machine never consumes
  `lkasDisable`. `steerOverride` (`CS.steeringPressed`) is only `ET.OVERRIDE_LATERAL`, so openpilot
  stays `overriding` and keeps commanding its model angle against the driver. In the drive logs the
  angle request stayed on the model angle (type 1, ANGLE_CONTROL) while the driver held the wheel;
  openpilot released only in the short windows in which the EPS reported `steerFaultTemporary`
  (`EAC_INHIBITED`), which drops `CC.latActive` in `controlsd.py` line 122, and then pulled again.
- The MADS-on path works as intended: the MADS state machine consumes `lkasDisable`
  (`openpilot/sunnypilot/mads/state.py` lines 53-58) and ends steering while cruise stays.
- Cooperative Steering on: `SteerHandover` (`opendbc_repo/opendbc/car/tesla/carcontroller.py` lines
  59-88, `steer_handover.py`) gives the wheel back at >= 2.0 Nm for 0.2 s and eases back in after 0.3 s
  below 1.0 Nm; openpilot is supposed to stay engaged there. It is controlled by the same
  `TeslaCoopSteering` parameter (`opendbc_repo/opendbc/sunnypilot/car/interfaces.py` lines 140-145,
  `TeslaFlagsSP.COOP_STEERING`).
- `mads.remove_steering_faults_while_off()` (`openpilot/sunnypilot/mads/mads.py` lines 103-108) runs
  on every selfdrived step (`selfdrived.py` line 305) and only keys on `stalk_switching`, so with the
  `Mads` toggle off it also strips `steerTempUnavailable` / `steerTempUnavailableSilent` from the
  events, hiding the steering fault warning/soft-disable that the old behavior produced on an EPAS
  inhibit.
- The panda knows the `Mads` toggle: `openpilot/sunnypilot/mads/helpers.py` `set_alternative_experience`
  sets `CP.alternativeExperience` `ENABLE_MADS` from the `Mads` param (called from
  `openpilot/selfdrive/car/card.py` line 133); `pandad/panda_safety.cc` forwards it and the safety
  stores it in `safety.m_mads_state.system_enabled` (`opendbc/safety/sunnypilot/mads.h` lines
  140-152). Cooperative Steering is not known to the panda yet: `_initialize_coop_steering` sets only
  `CP_SP.flags`; `CP_SP.safetyParam` (Int16) is forwarded as `safety_param_sp`
  (`panda_safety.cc` lines 81, 93-94) and read via `GET_FLAG(safety_setup.current_safety_param_sp, ...)`.
  `TeslaSafetyFlagsSP` (`opendbc_repo/opendbc/sunnypilot/car/tesla/values.py` lines 28-36) currently
  uses 1..64; 128 is reserved by `plans/2026-12-23-hw1-stock-aeb-optional.md` (`STOCK_AEB`), so 256
  is allocated for Cooperative Steering.

## Scope

- Files:
  - `openpilot/sunnypilot/selfdrive/car/car_specific.py` (Tesla rule in `CarSpecificEventsSP.update`,
    new `mads_enabled` constructor argument)
  - `openpilot/selfdrive/selfdrived/selfdrived.py` (pass `self.mads.enabled_toggle` into
    `CarSpecificEventsSP`)
  - `openpilot/sunnypilot/mads/mads.py` (`remove_steering_faults_while_off` gate)
  - `openpilot/sunnypilot/mads/tests/test_mads_stalk_switching.py` (`TestWheelTurn`,
    `TestSteeringFaultWhileOff`, existing `CarSpecificEventsSP` call sites)
  - `opendbc_repo/opendbc/sunnypilot/car/tesla/values.py` (`TeslaSafetyFlagsSP.COOP_STEERING = 256`)
  - `opendbc_repo/opendbc/sunnypilot/car/interfaces.py` (`_initialize_coop_steering` also sets
    `CP_SP.safetyParam`)
  - `opendbc_repo/opendbc/safety/declarations.h` (`tesla_legacy_coop_steering` safety setup field)
  - `opendbc_repo/opendbc/safety/modes/tesla_legacy.h` (`TESLA_PARAM_SP_COOP_STEERING = 256`,
    extraction, gated wheel disengage branch)
  - `opendbc_repo/opendbc/safety/tests/test_tesla.py` (wheel turn with MADS off / coop flag)
  - `opendbc_repo/opendbc/car/tesla/tests/test_tesla.py` (coop flag and safetyParam bit)
  - this plan
- Submodules: `opendbc_repo` (commit in `Secas69/opendbc` `hw1`, then the pointer bump here).
- Out of scope: `panda/` submodule source, the HW1 stalk RX table selection, cruise/stalk button
  behavior, non-HW1 Teslas and other brands, Cooperative Steering handover thresholds, UI texts.

## Steps

- [x] `CarSpecificEventsSP.__init__(self, CP, CP_SP, mads_enabled: bool)`: store `mads_enabled`;
      `selfdrived.py` line 195 passes `self.mads.enabled_toggle`. The Tesla rule converts
      `steerDisengage` to `lkasDisable` only when `CP_SP.flags & TeslaFlagsSP.MADS_STALK` and
      (`mads_enabled` or `CP_SP.flags & TeslaFlagsSP.COOP_STEERING`); otherwise it leaves the event
      in the main events (old full disengage).
- [x] `mads.remove_steering_faults_while_off()`: only strip `steerTempUnavailable` /
      `steerTempUnavailableSilent` when `stalk_switching` and (`enabled_toggle` or
      `CP_SP.flags & TeslaFlagsSP.COOP_STEERING`), so with `Mads` off and Cooperative Steering off
      the steering fault events stay as before.
- [x] opendbc: add `TeslaSafetyFlagsSP.COOP_STEERING = 256`; in `_initialize_coop_steering` set
      `CP_SP.safetyParam |= TeslaSafetyFlagsSP.COOP_STEERING` when the coop flag is applied; add
      `TESLA_PARAM_SP_COOP_STEERING = 256` in `tesla_legacy.h` and
      `safety_setup.tesla_legacy_coop_steering = tesla_legacy_hw1 && GET_FLAG(...)`; in the 0x370
      RX block use the steering-only path only when `tesla_legacy_mads_stalk && (safety.m_mads_state.system_enabled || tesla_legacy_coop_steering)`,
      else set `safety.steering_disengage = wheel_disengage` (old full exit through
      `disengage_on_press`).
- [x] Tests: openpilot `TestWheelTurn` cases (MADS on + coop off -> conversion; MADS off + coop off
      -> `steerDisengage` kept, no `lkasDisable`; MADS off + coop on -> conversion) and the existing
      `test_firm_turn_only_ends_steering` switched to the MADS-on case;
      `TestSteeringFaultWhileOff` covers stripping only when MADS or coop is active; safety tests
      `TestTeslaLegacyHW1MadsStalk`: wheel turn with MADS system disabled, stalk flag set, coop flag
      off clears `controls_allowed`; with coop flag (MADS still disabled) keeps `controls_allowed`;
      interface test: `TeslaCoopSteering=1` sets both `TeslaFlagsSP.COOP_STEERING` and
      `TeslaSafetyFlagsSP.COOP_STEERING` in `CP_SP`.
- [x] Run tests and lint, update this plan, request review from both `glm-5.3-flash` and
      `deepseek-v4.1-flash`, fix and re-review until both report no bugs, then commit opendbc first
      and the pointer bump here.

## Verification

- [x] Tests/lint:
  - `cd opendbc_repo && ../.venv/Scripts/python.exe -m unittest opendbc.car.tesla.tests.test_tesla`:
    Ran 90 tests, OK (89 before plus `TestCoopSteering.test_safety_flag_follows_coop_steering`).
  - `cd opendbc_repo && ../.venv/Scripts/python.exe -m unittest opendbc.safety.tests.test_tesla`:
    run in a Linux Python environment with cffi (the Windows venv has no cffi): Ran 530 tests,
    OK (skipped=48), including the two new MADS-off / coop-flag wheel turn tests.
  - `openpilot.sunnypilot.mads.tests.test_mads_stalk_switching`: 17 tests OK;
    `test_mads_state_machine`: 10 OK; `test_mads_steering_mode`: 25 OK; `selfdrived.tests.test_state_machine`:
    7 OK; `selfdrive.car.tests.test_car_events`: 8 OK (same Linux Python environment).
  - `cd opendbc_repo && ../.venv/Scripts/python.exe -m unittest opendbc.car.tests.test_models`:
    Ran 0 tests, OK (skipped=1; the fuzzy carstate/panda checks need route data that is not on this host).
  - `uvx ruff check` on all changed Python files: All checks passed. `scripts/lint/check_indentation.py`:
    exit 0. `py_compile` of the changed Python files: OK. The safety C change is compiled by the
    libsafety cffi tests.
- [x] Plan-match check against this file.
- [x] Independent subagent review (reviewer, verdict): both `glm-5.3-flash` and
      `deepseek-v4.1-flash` reviewed the plan and the diff.
      Round 1: `glm-5.3-flash` no bugs (minor notes only); `deepseek-v4.1-flash` found that safety
      bit 128 is already reserved for Stock AEB in `plans/2026-12-23-hw1-stock-aeb-optional.md`
      (`TESLA_PARAM_SP_STOCK_AEB` / `TeslaSafetyFlagsSP.STOCK_AEB = 128`). Fixed by allocating 256
      for `TeslaSafetyFlagsSP.COOP_STEERING` / `TESLA_PARAM_SP_COOP_STEERING`, documenting the 128
      reservation here, and correcting the helpers.py path in this plan.
      Round 2: both `glm-5.3-flash` and `deepseek-v4.1-flash` report no bugs; verified 256 fits
      UInt16/Int16, no leftover 128 for Cooperative Steering, no collision with other Tesla flags or
      plan reservations, and the diff is consistent. `glm-5.3-flash` noted this review record was
      still missing; this update adds it.
- [ ] On-device check (user): after the update (panda firmware rebuilt with the new safety) on the HW1
      car: with `Mads` off and Cooperative Steering off a firm wheel turn disengages openpilot
      (disengage alert, state disabled, panda drops `controls_allowed`); with `Mads` on only steering
      ends and cruise stays; with Cooperative Steering on and `Mads` off a firm push gives the wheel
      back and openpilot stays engaged.

## Status

- [x] in progress
- [x] done

Note: the on-device check above is left for the user.
