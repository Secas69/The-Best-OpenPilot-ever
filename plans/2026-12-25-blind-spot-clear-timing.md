# Faster blind spot release on Tesla HW1

Date: 2026-12-25
Branches: dev

## Goal

On a Tesla HW1 (Model S) the HUD blind spot icon and the lane change block clear noticeably faster
after the lane is free again: with no close sensor reading the flag drops after the hold time and the
icon fades out right after, so the indicator is gone in about 0.75 s instead of about 2.2 s.

## Background

- For `CAR.TESLA_MODEL_S_HW1` (`BSM_CARS`) `carState.leftBlindspot` / `rightBlindspot` are not the
  car's DAS values: `CarStateExt.update_blind_spot()` in
  `opendbc_repo/opendbc/sunnypilot/car/tesla/carstate_ext.py` derives them from the side facing
  parking sensors (`PARK_sdiFrontLeftCorner`, `PARK_sdiRearLeftCorner`, `PARK_sdiRearLeft` and the
  right counterparts, 25 Hz, 20-300 cm) with `BSM_CONFIRM_FRAMES = 2` consecutive close frames and
  `BSM_HOLD_S = 1.5` s of hold after the last confirmed detection. `update_legacy()` does not set the
  flags at all; the `DAS_status` lines in `carstate.py` only run for non-legacy cars.
- The car's own DAS blind spot levels (`AutopilotStatus.DAS_blindSpotRearLeft/Right`, 0-3, 255 when
  stale) are published read-only in `CarStateSP.dasBlindSpotRearLeft/Right` and only shown in the
  Developer "Vehicle Status" screen - they never drive the HUD icon. So the car can show "free" while
  our own ultrasonic flag still holds.
- Two delays add up: `BSM_HOLD_S = 1.5` s in the car state and the HUD fade
  `FirstOrderFilter(0, 0.15, 1/fps)` with the visibility threshold `x > 0.01` in
  `openpilot/selfdrive/ui/sunnypilot/onroad/blind_spot_indicators.py` (0.73 s at 60 fps, about 0.8 s
  at the 20 fps of the tizi UI). Together about 2.2 s.
- The 1.5 s hold exists because the corner sensors do not see the middle of an adjacent car, so a
  shorter hold trades a bit of coverage against the release time. 0.5 s keeps 12 sensor frames of
  grace while a confirmed detection stops a car-sized gap from flickering.

## Scope

- Files:
  - `opendbc_repo/opendbc/sunnypilot/car/tesla/carstate_ext.py` (`BSM_HOLD_S` and its comment)
  - `opendbc_repo/opendbc/car/tesla/tests/test_tesla.py` (`TestBlindSpots.test_holds_then_clears`)
  - `openpilot/selfdrive/ui/sunnypilot/onroad/blind_spot_indicators.py` (fade time constant)
  - this plan
- Submodules: `opendbc_repo` (commit on `Secas69/opendbc` `hw1`, then the pointer bump here)
- Out of scope: the DAS level publishing, `BSM_CARS` / Model X HW1 coverage, the turn signal widget
  (already reacts instantly), the auto lane change timers, panda and the safety model.

## Steps

- [ ] Lower `BSM_HOLD_S` in `carstate_ext.py` from 1.5 to 0.5 s and adjust its comment.
- [ ] Adapt `TestBlindSpots.test_holds_then_clears` to the new hold (still held at 0.4 s after the
      last close frames, cleared at 0.6 s) and keep the other blind spot tests unchanged.
- [ ] Lower the fade time constant in `blind_spot_indicators.py` from 0.15 to 0.05 s for both sides
      (fade in and out stay symmetric, the clear is about 0.25 s).
- [ ] Run the Tesla interface tests and lint on the changed files, update this plan, request review.

## Verification

- [ ] Tests/lint:
  - `python -m unittest opendbc.car.tesla.tests.test_tesla` in `opendbc_repo` (needs the opendbc test
    environment of the repository).
  - `uvx ruff check` on the changed Python files, `scripts/lint/check_indentation.py` on them.
  - `raylib_nb` is not available on this Windows host, so the UI file is only checked statically
    (syntax, ruff); the onroad rendering is checked on the device after the update.
- [ ] Plan-match check against this file before the commits.
- [ ] Independent subagent review (reviewer, verdict): both `glm-5.3-flash` and
      `deepseek-v4.1-flash` review the plan and the diff; fix every finding and re-review until both
      report no bugs remain.

## Status

- [ ] in progress
- [ ] done
