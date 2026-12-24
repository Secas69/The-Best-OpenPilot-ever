# Live vehicle status in the Developer panel

Date: 2026-12-24
Branches: dev

## Goal

The Developer settings panel (`DeveloperLayoutSP`) gets a new row "Vehicle Status" directly below
"Error Log". Tapping it opens a live, scrollable status screen that shows what the car is doing
right now: whether the car and its CAN buses are healthy, whether a radar is present and producing
tracks, whether the blind spot monitors see something, body and parking sensor readings, panda
safety state and the openpilot engagement state. The screen refreshes while it is open and shows
when a data source is missing instead of showing stale or guessed values.

## Background

- The Developer panel is `openpilot/selfdrive/ui/sunnypilot/layouts/settings/developer.py`
  (`DeveloperLayoutSP`). Its "Error Log" row is a `button_item` that pushes `HtmlModalSP` through
  `gui_app.push_widget`; rows live in `self._scroller` and visibility is updated in
  `_update_state()` (`error_log_btn` is hidden on release branches).
- The UI process already subscribes to most needed cereal services in `ui_state.sm` (`carState`,
  `carStateSP`, `radarState`, `pandaStates`, `selfdriveState`, `selfdriveStateSP`, `carControl`,
  `carControlSP`, `onroadEvents`, `deviceState`, `carParams`, ...). `radarTracks` is not subscribed
  yet; it carries the current radar point list (and is published at 4 Hz with empty data when the
  car has no radar parser).
- `carState` carries `canValid`/`canTimeout`/`canErrorCounter`,
  `leftBlindspot`/`rightBlindspot`, gear, cruise state, steering, doors and seatbelt. `carStateSP.body`
  carries the Tesla HW1 body and parking sensor readouts. `radarState.radarErrors` tells radar CAN
  error, radar fault, wrong config and temporary unavailability; `radarTracks.points` gives the
  radar object list. `pandaStates[0]` carries the per-bus `canState0/1/2` (bus off, error
  warning/passive, error counters), safety model, controls allowed, harness, ignition, voltage,
  current and faults. `deviceState` has thermal status, max temperature and free space.
- On Tesla HW1 the blind spot flags in `carState` are derived from the parking sensors on Model S
  HW1 only (`opendbc/sunnypilot/car/tesla/carstate_ext.py`, `BSM_CARS`); Model X HW1 stays false. The
  status screen shows the live `carState` flags and the raw parking sensor distances so this can be
  diagnosed; changing BSM detection is out of scope.

## Behavior

- New Developer row: title "Vehicle Status", button "VIEW", description "Live status of CAN buses,
  radar, blind spots, sensors and panda."; placed directly after the Error Log row and hidden like
  the Error Log row on release branches (`not self._is_release_branch`).
- The callback pushes a new `VehicleStatusDialog` (Widget) on the GUI stack, like the Error Log
  dialog.
- The dialog is a dark modal panel (same style as `ConfirmDialog`, rich layout): title, scrollable
  status list and a "Close" button (plus ESC) that calls `gui_app.pop_widget()`.
- Data refreshes at 5 Hz while the dialog is open (throttled in `_update_state()`); rendering
  happens every frame and scrolling stays smooth. Values are collected by a pure function taking the
  `ui_state.sm` style message access plus `CarParams`, `CarParamsSP` and the metric flag, so it can
  be unit tested without a window.
- Rows are grouped by section. Each row shows a label on the left and a value on the right, colored
  by severity: green = healthy / expected, yellow = warning / unavailable / no data, red = fault,
  neutral = plain information.

Sections and rows:

1. Vehicle: model (`CP.carFingerprint`), openpilot longitudinal, gear, speed, cruise state
   (enabled/available/set speed, ACC fault), steering angle and steering pressed, doors, seatbelt.
2. CAN: car CAN valid/timeout/error counter; per panda bus 0/1/2 from `pandaStates[0].canState0/1/2`
   (OK / "Error warning" / "Error passive" / "Bus off" with bus-off count and rx/tx error counters,
   lost tx/rx counters); panda safety model, controls allowed, harness, ignition, panda voltage and
   current, panda faults, safety RX invalid / TX blocked counters.
3. Radar: radar configured (not `CP.radarUnavailable`), radar link (`radarTracks` alive/valid and
   point count), radar errors from `radarState.radarErrors` (none / CAN error / radar fault /
   wrong config / temporarily unavailable), lead vehicle (`leadOne` present, radar vs vision, dRel).
4. Blind spot: left and right flag from `carState.leftBlindspot`/`rightBlindspot`
   (Detected / Clear).
5. Body (`carStateSP.body`, "No data" when `body.valid` is false): cabin and outside temperature,
   accelerator pedal, brake stroke, motor torque and rpm, parking sensors front and rear (cm, "-"
   for no object, "off" for SNA), car config (AWD, air suspension, RHD, country).
6. Openpilot: selfdrive state, MADS state, lateral active, longitudinal active, current alert text,
   active onroad event names.
7. Device: thermal status, max temperature, free space.

Missing or invalid services show "No data" instead of stale values (`sm.alive`/`sm.valid` checks);
when `CP` is not loaded yet, car rows show "unknown".

## Scope

- Files/directories:
  - `openpilot/selfdrive/ui/sunnypilot/layouts/settings/developer.py`: Vehicle Status button row,
    callback, visibility.
  - `openpilot/selfdrive/ui/sunnypilot/layouts/settings/vehicle_status.py` (new): pure data
    collection/formatting and the `VehicleStatusDialog` widget.
  - `openpilot/selfdrive/ui/ui_state.py`: add `"radarTracks"` to the `SubMaster` service list.
  - `openpilot/selfdrive/ui/sunnypilot/tests/test_vehicle_status.py` (new): collector/formatter
    tests with fake messages (radar errors, radar unavailable, blind spot flags, bus off / passive /
    warning, missing services, metric/imperial, parking sensor 500/511 handling, body invalid).
- Submodules: none.
- Out of scope: changes to `opendbc` (e.g. parsing `DAS_blindSpotRearLeft/Right` or extra Bosch
  radar diagnostics, BSM detection on Model X HW1), an onroad HUD overlay, PitStop pages, new
  params or manual translations, the mici developer layout.

## Steps

- [ ] Add `radarTracks` to the UI `SubMaster` list in `openpilot/selfdrive/ui/ui_state.py`.
- [ ] Implement the pure status collector and value/severity formatting in
      `openpilot/selfdrive/ui/sunnypilot/layouts/settings/vehicle_status.py`.
- [ ] Implement `VehicleStatusDialog` (dark panel, title, scroller with section headers and status
      rows, 5 Hz refresh, Close button, ESC).
- [ ] Add the "Vehicle Status" row below "Error Log" in `DeveloperLayoutSP` and push the dialog in
      its callback.
- [ ] Add unit tests for the collector/formatter.
- [ ] Run lint and unit tests, update this plan, request review.

## Verification

- [ ] Tests/lint: `tools/test_runner.py openpilot/selfdrive/ui/sunnypilot/tests/test_vehicle_status.py`,
      `scripts/lint/lint.sh --fast`, `scripts/lint/lint.sh` (or report why a check was not run).
- [ ] Plan-match check against this file before commit.
- [ ] Independent subagent review (reviewer, verdict): both `glm-5.3-flash` and
      `deepseek-v4.1-flash` review the diff; fix every finding and re-review until clean.
- [ ] Device check (manual, by the user): open Settings > Developer > Vehicle Status offroad and
      onroad and confirm the rows show live values (cannot be verified on the dev machine).

## Status

- [ ] in progress
- [ ] done
