# Faster blind spot release on Tesla HW1

Date: 2026-12-25
Branches: dev

## Goal

On a Tesla HW1 (Model S) the HUD blind spot icon and the lane change block clear noticeably faster
after the lane is free again: with no close sensor reading the flag drops after the hold time and the
icon fades out right after, so the indicator is gone in about 0.8 s instead of about 2.7 s
(0.5 s freshness window of the cached close reading + 1.5 s hold + 0.73 s fade; the hold restarted on
car state updates while the cached close reading was fresh).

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
  `openpilot/selfdrive/ui/sunnypilot/onroad/blind_spot_indicators.py` (0.73 s at 60 fps, about 0.85 s
  at the 20 fps of the tizi UI). Together hold plus fade is about 2.2 s, plus the cached-reading
  restart effect described below about 2.7 s from the last close sensor frame.
- The 1.5 s hold exists because the corner sensors do not see the middle of an adjacent car, so a
  shorter hold trades a bit of coverage against the release time. 0.5 s keeps about 12 sensor frames
  (25 Hz) of grace while a confirmed detection stops a car-sized gap from flickering.
- `update_blind_spot()` also stamped `bsm_seen_nanos` with the current update time whenever a frame
  was confirmed and still fresh. That restarted the hold on every car state update while the parser
  kept returning a fresh cached close reading - and, after the first attempt with the newest fresh
  frame timestamp, also while another sensor of the same side kept sending clear frames - so the
  flag could last `BSM_MAX_AGE_S + BSM_HOLD_S` (1.0 s with the new 0.5 s hold, 2.0 s with the old
  1.5 s hold) instead of the hold. Stamping it with the timestamp of the newest fresh close reading
  (`close_ts`) and only ever moving that stamp forward removes both effects: the flag clears 0.5 s
  after the last close sensor frame. A plain assignment would let the stamp jump back to a still
  fresh but older cached close reading after a newer close frame went clear, which would cut the
  hold short.
- With the new values the icon is gone about 0.8 s after the last close sensor frame: 0.5 s hold plus
  a fade-out of about 0.28 s at 60 fps (about 0.35 s at 20 fps).

## Scope

- Files:
  - `opendbc_repo/opendbc/sunnypilot/car/tesla/carstate_ext.py` (`BSM_HOLD_S` and its comment, the
    `bsm_seen_nanos` timestamp in `update_blind_spot()`)
  - `opendbc_repo/opendbc/car/tesla/tests/test_tesla.py` (`TestBlindSpots.test_holds_then_clears`,
    `test_hold_is_counted_from_the_sensor_frame`,
    `test_hold_is_counted_from_the_last_close_frame`, `test_hold_never_moves_backwards`)
  - `openpilot/selfdrive/ui/sunnypilot/onroad/blind_spot_indicators.py` (fade time constant)
  - this plan
- Submodules: `opendbc_repo` (commit on `Secas69/opendbc` `hw1`, then the pointer bump here)
- Out of scope: the DAS level publishing, `BSM_CARS` / Model X HW1 coverage, the turn signal widget
  (already reacts instantly), the auto lane change timers, panda and the safety model.

## Steps

- [x] Lower `BSM_HOLD_S` in `carstate_ext.py` from 1.5 to 0.5 s and adjust its comment.
- [x] Stamp `bsm_seen_nanos` with the timestamp of the newest fresh close reading (`close_ts`) instead
      of `now` or the newest fresh frame, and never move the stamp backwards, so the hold is measured
      from the sensor frame and is neither extended when frames stop or only another sensor keeps
      sending clear frames nor shortened by an older cached close reading.
- [x] Adapt `TestBlindSpots.test_holds_then_clears` to the new hold (still held at 0.4 s after the
      last close frames, cleared at 0.6 s) and add
      `TestBlindSpots.test_hold_is_counted_from_the_sensor_frame` (no new frames),
      `TestBlindSpots.test_hold_is_counted_from_the_last_close_frame` (cached close plus clear frames
      from another sensor) and `TestBlindSpots.test_hold_never_moves_backwards` (newer close frame
      followed by clear frames while an older cached close reading is still fresh).
- [x] Lower the fade time constant in `blind_spot_indicators.py` from 0.15 to 0.05 s for both sides
      (fade in and out stay symmetric, the clear is about 0.28 s at 60 fps).
- [x] Run the Tesla interface tests and lint on the changed files, update this plan, request review.

## Verification

- [x] Tests/lint:
  - `cd opendbc_repo && ../.venv/Scripts/python.exe -m unittest opendbc.car.tesla.tests.test_tesla`:
    Ran 89 tests, OK (86 before, plus the three new hold tests). Without the `close_ts` stamping
    `test_hold_is_counted_from_the_last_close_frame` fails at the cleared assertion with `(True, False)`
    instead of `(False, False)` (hold extended); without the monotonic guard
    `test_hold_never_moves_backwards` fails at the still-held assertion with `(False, False)` instead of
    `(True, False)` (hold shortened). Both checked by temporarily restoring the previous condition.
  - `uvx ruff check` on the three changed Python files: All checks passed.
  - `scripts/lint/check_indentation.py` on the three changed files: exit 0.
  - `.venv/Scripts/python.exe -m py_compile` of `blind_spot_indicators.py`: OK.
  - `raylib_nb` is not available on this Windows host, so the UI file is only checked statically
    (syntax, ruff); the onroad rendering is checked on the device after the update.
- [x] Plan-match check against this file before the commits.
- [x] Independent subagent review (reviewer, verdict): both `glm-5.3-flash` and
      `deepseek-v4.1-flash` review the plan and the diff; fix every finding and re-review until both
      report no bugs remain.
      Round 1 verdict: both report no bugs. Nits taken: comment "(about 12 frames at 25 Hz)", plan
      fade numbers, plan checkboxes/status. Finding from `deepseek-v4.1-flash`: the hold restarted on
      every car state update while the parser kept the last close frame; first fix stamped
      `bsm_seen_nanos` with `frame_ts`.
      Round 2 verdict: `glm-5.3-flash` no bugs; `deepseek-v4.1-flash` found that `frame_ts` is the
      newest fresh frame, not the newest fresh close reading, so a cached close value plus clear
      frames from another sensor still restarted the hold (1.0 s). Fixed by tracking `close_ts` and
      stamping `bsm_seen_nanos` with it, with `test_hold_is_counted_from_the_last_close_frame`.
      Round 3 verdict: `glm-5.3-flash` no bugs; `deepseek-v4.1-flash` found that the stamp could
      move backwards (a still fresh cached close reading from the front pulled it back after a newer
      rear close frame went clear), cutting the hold to 0.08 s. Fixed by only advancing the stamp
      when `close_ts` is newer, covered by `test_hold_never_moves_backwards`. Nits taken: plan
      baseline (about 2.7 s) and the 1.0 s/2.0 s hold scoping.
      Round 4 verdict: no bugs from either reviewer (`deepseek-v4.1-flash`, `glm-5.3-flash`); the
      monotonic guard, all branches and the plan record were verified. Nits taken: the state comment
      in `carstate_ext.py` now says "newest confirmed close reading", the test comment names the
      1.54 s freshness limit, plan wording for the baseline and the failure directions. Optional
      extra coverage (an explicit assertion on the first unconfirmed frame and a reset-then-new-close
      test) was not added; the reset path is covered by `test_holds_then_clears` and the reviewer's
      in-memory check.
- [ ] On-device check (user): with a car beside on the left/right the icon still appears and does
      not flicker while the car passes through the sensor gap, and it is gone about 0.8 s after the
      lane is free.

## Status

- [x] in progress
- [x] done

Note: the on-device check above is left for the user; the repository tests, lint and the four review
rounds are done and clean.
