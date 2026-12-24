# Live vehicle status in the Developer panel

Date: 2026-12-24
Branches: dev

## Goal

The Developer settings panel (`DeveloperLayoutSP`) gets a new row "Vehicle Status" directly below
"Error Log". Tapping it opens a live, scrollable status screen with sensible values for all cars:
vehicle profile and state, CAN bus and panda health, radar, openpilot state, blind spot, learned
calibration, GPS and device status. Tesla HW1 extras (standalone parking sensors, body readouts,
raw DAS blind spot status) are shown in their own rows/sections and marked so, and read "No data"
on other cars. The screen refreshes while it is open and shows when a data source is missing
instead of showing stale or guessed values.

## Background

- The Developer panel is `openpilot/selfdrive/ui/sunnypilot/layouts/settings/developer.py`
  (`DeveloperLayoutSP`). Its "Error Log" row is a `button_item` that pushes `HtmlModalSP` through
  `gui_app.push_widget`; rows live in `self._scroller` and visibility is updated in
  `_update_state()` (`error_log_btn` is hidden on release branches).
- The UI process already subscribes to the needed cereal services in `ui_state.sm`: `carState`,
  `carStateSP`, `carParams`, `carParamsSP`, `carControl`, `controlsState`, `selfdriveState`,
  `selfdriveStateSP`, `onroadEvents`, `radarState`, `pandaStates`, `deviceState`,
  `vehicleParameters`, `lateralTorqueParameters`, `lateralDelay`, `gpsLocationExternal`,
  `gpsLocation`, `modelV2`, ... Only `radarTracks` is missing; it carries the current radar point
  list (published at 4 Hz with empty data when the car has no radar parser).
- Generic `CarState` values populated by all/most brands: `canValid`/`canTimeout`/`canErrorCounter`,
  `vEgo`/`vEgoRaw`/`aEgo`, `steeringAngleDeg`, `steeringTorque`, `steeringRateDeg` (12/15 brands),
  `steeringPressed`, `steerFaultTemporary`, `steerFaultPermanent` (9/15), `gearShifter`,
  `cruiseState` (`enabled`/`available`/`speed`/`standstill`/`nonAdaptive`), `accFaulted` (12/15),
  `gasPressed`, `brakePressed`, `standstill`, `doorOpen`, `seatbeltUnlatched`, `leftBlinker`/
  `rightBlinker`, `leftBlindspot`/`rightBlindspot` (12/15). `wheelSpeeds`, `fuelGauge` and `charging`
  are not populated by any real brand; `parkingBrake` (7/15), `espDisabled` (8/15), `stockAeb` (9/15),
  `stockFcw` (7/15) and `stockLkas` (1/15) have too little coverage and cannot be told apart from an
  unsupported default `false`. They are still shown, but only in the separate "Unreliable" section at
  the very bottom of the screen, so they are not read as trustworthy status.
- Static `CarParams` info for all cars: `brand`, `carFingerprint`, `fuzzyFingerprint`, `pcmCruise`,
  `openpilotLongitudinalControl`, `alphaLongitudinalAvailable`, `steerControlType`, `radarUnavailable`,
  `passive`, `dashcamOnly`, `notCar`. `CarParamsSP.neuralNetworkLateralControl.model.name` names the
  sunnypilot NN lateral model (`MOCK`/empty when none).
- `carControl` has `enabled`, `latActive`, `longActive`, `cruiseControl.override` and `actuators`
  (`torque` [0,1], `accel` m/s², `longControlState` off/pid/stopping/starting, `gas`, `brake`).
  `selfdriveState` has `state`, `enabled`, `active`, `engageable`, `alertText1`/`alertText2`, alert
  type/status; `selfdriveStateSP.mads` has `state`/`enabled`/`active`/`available`. `onroadEvents` is
  the active event list.
- `radarState.radarErrors` tells radar CAN error, radar fault, wrong config and temporary
  unavailability; `radarTracks.points` gives the radar object list; `leadOne` carries `present`,
  `radar` (radar vs vision) and `dRel`/`vRel`.
- `pandaStates[0]` carries the per-bus `canState0/1/2` (`busOff`, `busOffCnt`, `errorWarning`,
  `errorPassive`, `receiveErrorCnt`, `transmitErrorCnt`, `totalTxLostCnt`, `totalRxLostCnt`),
  `safetyModel`, `safetyParam`, `controlsAllowed`, `harnessStatus`, `ignitionLine`/`ignitionCan`,
  `voltage` (mV), `current` (mA), `faults`/`faultStatus`, `safetyRxInvalid`, `safetyTxBlocked` and
  `safetyRxChecksInvalid` for all cars.
- Learned calibration messages already subscribed: `vehicleParameters` (LiveParameters, per-field
  valid flags: `steerRatio`, `angleOffsetDeg`, `stiffnessFactor`, `roll`), `lateralTorqueParameters`
  (`valid`, `latAccelFactorFiltered`, `frictionCoefficientFiltered`, `calPerc`) and `lateralDelay`
  (`status` unestimated/estimated/invalid, `lateralDelay`, `calPerc`).
- GPS: `gpsLocationExternal` and `gpsLocation` (`hasFix`, `satelliteCount`, `horizontalAccuracy`,
  `bearingDeg`, `altitude`, `speed`); prefer external when valid.
- `deviceState` has `thermalStatus`, `maxTempC`, `freeSpacePercent`, `memoryUsagePercent`,
  `cpuUsagePercent` (per core list), `gpuUsagePercent`, `powerDrawW`, `networkType`/`networkStrength`.
- On Tesla HW1 the blind spot flags in `carState` are derived from the parking sensors on Model S
  HW1 only (`opendbc/sunnypilot/car/tesla/carstate_ext.py`, `BSM_CARS`); Model X HW1 stays false. That
  detection stays unchanged. The parking sensor messages (`PARK_sdiFront`/`PARK_sdiRear`, cm,
  500 = nothing in range, 511 = sensor off) are already parsed on the chassis bus for both HW1 cars
  through `BodyInfo.get_messages()` (no alive check), and `carStateSP.body.parkSensorsFront`/`parkSensorsRear`
  hold the six front and six rear distances left to right while the frames are fresh. The body
  readouts (`carStateSP.body`: temperatures, accelerator pedal, brake stroke, motor torque/rpm,
  config) are filled for both HW1 cars and empty on other cars.
- Raw DAS blind spot status: `AutopilotStatus` (0x399) is already parsed on the Autopilot party bus
  for both HW1 cars without an alive check (`CarStateExt.get_ap_party_messages`) and contains
  `DAS_blindSpotRearLeft` and `DAS_blindSpotRearRight` (2 bit: 0 NO_WARNING, 1 WARNING_LEVEL_1,
  2 WARNING_LEVEL_2, 3 SNA). `CarStateExt` already copies the frame into `ap_status` and
  `ap_status_ts` for the side collision relay. The values are not in any sunnypilot message yet;
  add them read-only to `CarStateSP` as `dasBlindSpotRearLeft` and `dasBlindSpotRearRight` (UInt8,
  255 = no fresh data) in both the opendbc dataclass (`opendbc/car/structs.py`) and
  `openpilot/cereal/custom.capnp`, filled in `CarStateExt.update_ext` for HW1 cars while the frame
  is fresh (1 s), default 255 for everything else. This does not change any control behavior.

## Behavior

- New Developer row: title "Vehicle Status", button "VIEW", description "Live status of CAN buses,
  radar, openpilot, sensors and device."; placed directly after the Error Log row and hidden like
  the Error Log row on release branches (`not self._is_release_branch`).
- The callback pushes a new `VehicleStatusDialog` (Widget) on the GUI stack, like the Error Log
  dialog.
- The dialog is a dark modal panel (same style as `ConfirmDialog`, rich layout): title, scrollable
  body and a "Close" button (plus ESC) that calls `gui_app.pop_widget()`.
- Data refreshes at 5 Hz while the dialog is open (throttled in `_update_state()`); rendering
  happens every frame and scrolling stays smooth. Values are collected by a pure function taking the
  `ui_state.sm` style message access plus `CarParams`, `CarParamsSP` and the metric flag, so it can
  be unit tested without a window.
- The body is not just a plain text list. It is built from a small set of reusable drawing pieces so
  the state is readable at a glance without getting crowded:
  - a row of colored status tiles at the top (CAN, panda, radar, GPS, openpilot, thermal): each a
    rounded dark tile with a short label and a colored dot/value, green = ok, yellow = warning /
    unavailable, grey = no data, red = fault;
  - a compact car diagram for the parking sensors and blind spots: a simple top-down car silhouette
    drawn with raylib shapes (rounded body rectangle plus a small front windscreen shape and wheel
    hints), with the six front and six rear distances as small colored boxes with the cm text
    placed around the outline (front left to right above the car, rear left to right below), color
    = grey nothing in range, green/yellow/red by distance, dark "off" for 511; two blind spot
    markers left and right of the car show the openpilot blind spot flags for all cars (red border
    when detected) and, on Tesla HW1, the raw DAS levels below them; the diagram shows "No data"
    for cars without parking sensor data;
  - for the remaining sections compact key/value rows in two columns (label left, value right,
    colored by severity), with section headings and thin separators, at most one or two rows per
    concept so the screen stays light.
- The last section, titled "Unreliable", sits below everything else and is visually dimmed with a
  short note that the car may not report these values and `false` can also mean "not supported".
- Missing or invalid services: a service that is not alive (never received or timed out) shows
  "No data" instead of stale values (`sm.alive`, `sm.valid` where a service has a meaningful valid
  flag, like GPS and `radarTracks`). `carState`/`carStateSP` stay readable while alive even when
  `canValid` is false so the CAN rows can show Invalid / Bus timeout instead of hiding the last
  values. Rows from model-specific sources (body readouts, parking sensors, raw DAS blind spot)
  show "No data" / "n/a" on cars that do not provide them.

Sections and rows (generic sources first, model-specific sources marked):

1. Vehicle (all cars): brand and platform (`CP.brand`, `CP.carFingerprint`, plus "fuzzy" when
   `fuzzyFingerprint`), openpilot mode (normal / passive / dashcam only / not a car), longitudinal
   (openpilot / stock, with alpha availability), steering control type (`steerControlType`),
   NN lateral model name (`carParamsSP`, "MOCK"/empty = none), gear, speed, cruise state
   (enabled/available/set speed/non-adaptive, ACC fault), steering angle and steering pressed,
   steering faults (temporary/permanent), pedals (gas/brake), standstill, doors, seatbelt, blinkers.
2. CAN and panda (all cars): car CAN valid/timeout and no-frame cycles
   (`carState.canErrorCounter`); per panda bus 0/1/2 from `pandaStates[0].canState0/1/2`
   (OK / "Error warning" / "Error passive" / "Bus off" with bus-off count, rx/tx error counters and
   lost tx/rx counters); panda safety model, safety param, controls allowed, harness, ignition,
   panda voltage and current, panda faults, safety RX invalid / TX blocked / RX checks invalid.
3. Radar (all cars): radar configured (not `CP.radarUnavailable`), radar data (`radarTracks`
   alive/valid and point count), radar errors from `radarState.radarErrors` (none / CAN error /
   radar fault / wrong config / temporarily unavailable), lead vehicle (`leadOne` present, radar vs
   vision, dRel, vRel).
4. Openpilot (all cars): selfdrive state, engageable, MADS state, lateral active, longitudinal
   active, cruise override, long control state, commanded accel (m/s²) and torque ([0, 1] scaled to
   percent), current alert text, active onroad event names.
5. Blind spot (also compact rows; the diagram above shows the same values at a glance): openpilot
   flags left and right from `carState.leftBlindspot`/`rightBlindspot` (Detected / Clear, all cars
   that report them); raw DAS status left and right from
   `carStateSP.dasBlindSpotRearLeft`/`dasBlindSpotRearRight` (Tesla HW1 only: none / level 1 /
   level 2 / SNA, or "n/a" for 255; levels 1 and 2 are red, consistent with the diagram).
6. Calibration (all cars): steer ratio (`vehicleParameters.steerRatio` when `steerRatioValid`,
   otherwise "Calibrating"), steering angle offset (`angleOffsetDeg` when `angleOffsetValid`),
   lateral delay (`lateralDelay.status` and `lateralDelay` in ms when estimated, otherwise cal %),
   torque calibration (`lateralTorqueParameters.valid`, otherwise `calPerc`).
7. GPS (all cars with a GPS source): fix status ("3D fix, N sats" from `hasFix`/`satelliteCount`,
   otherwise "No fix"), horizontal accuracy in m. No coordinates are shown.
8. Device (all cars): thermal status, max temperature, free space, memory usage, CPU usage (highest
   core from `cpuUsagePercent`), power draw.
9. Parking sensors and blind spot diagram (Tesla HW1 parking sensor data, from `carStateSP.body`):
   front six distances left to right and rear six distances left to right around the car outline;
   cm, "-" for 500 (nothing in range), "off" for 511 (sensor off), "No data" when the list is empty
   or `body.valid` is false. Blind spot markers use `carState.leftBlindspot`/`rightBlindspot` for all
   cars and, on Tesla HW1, the raw DAS levels from
   `carStateSP.dasBlindSpotRearLeft`/`dasBlindSpotRearRight` (level 0/1/2, SNA, or "n/a" for 255).
10. Body (Tesla HW1, from `carStateSP.body`, "No data" when `body.valid` is false): cabin and
    outside temperature, accelerator pedal, brake stroke, motor torque and rpm, car config (AWD,
    air suspension, RHD, country).
11. Unreliable (all cars, at the very bottom): the low-coverage or never-populated `CarState`
    fields `wheelSpeeds` (front left/right, rear left/right in km/h with metric or mph), `fuelGauge`,
    `charging`, `parkingBrake`, `espDisabled`, `stockAeb`, `stockFcw`, `stockLkas`, shown as plain
    yes/no values in a dimmed section with the note that unsupported values read as false / 0.

## Scope

- Files/directories:
  - `openpilot/selfdrive/ui/sunnypilot/layouts/settings/developer.py`: Vehicle Status button row,
    callback, visibility.
  - `openpilot/selfdrive/ui/sunnypilot/layouts/settings/vehicle_status.py` (new): the
    `VehicleStatusDialog` widget (panel, tiles, car diagram, sections, scrolling, 5 Hz refresh).
  - `openpilot/selfdrive/ui/sunnypilot/layouts/settings/vehicle_status_data.py` (new): pure data
    collection/formatting and layout helpers (severity, parking sensor text/colors, `distribute`,
    blind spot text) without UI imports, so unit tests run on hosts without raylib.
  - `openpilot/selfdrive/ui/ui_state.py`: add `"radarTracks"` to the `SubMaster` service list.
  - `openpilot/cereal/custom.capnp`: `CarStateSP.dasBlindSpotRearLeft` and
    `CarStateSP.dasBlindSpotRearRight` (UInt8, 255 = no fresh data), names matching the opendbc
    dataclass fields.
  - `openpilot/selfdrive/ui/sunnypilot/tests/test_vehicle_status.py` (new): collector/formatter
    tests with fake messages for all sections (vehicle profile and state, CAN/panda states and bus
    status derivation, radar errors and points, openpilot/MADS/events, blind spot flags and raw DAS
    levels plus 255, calibration validity, GPS fix, device values, parking sensor 500/511/empty
    handling, body invalid, unreliable values, missing services, metric/imperial) plus pure layout
    helpers for the diagram bounds, sensor positions and color/severity mapping (so the diagram
    geometry and color mapping are tested without a window).
- Submodules:
  - `opendbc_repo` (`Secas69/opendbc` branch `hw1`):
    - `opendbc/car/structs.py`: `CarStateSP.dasBlindSpotRearLeft`/`dasBlindSpotRearRight` (default 255).
    - `opendbc/sunnypilot/car/tesla/carstate_ext.py`: fill both from `AutopilotStatus` in
      `update_ext` for HW1 cars with a 1 s freshness check, 255 when stale or missing.
    - `opendbc/car/tesla/tests/test_tesla.py`: tests for fresh values, stale/missing frames -> 255,
      and the 255 default on non-HW1 cars.
    - Commit in the submodule first, then bump the submodule pointer in the main repository in the
      same task.
- Out of scope: changing blind spot detection (`BSM_CARS` stays Model S HW1), parsing
  `PARK_sdiBlindSpotLeft`/`PARK_sdiBlindSpotRight` from `PARK_status2`, extra Bosch radar
  diagnostics, reworking the unreliable `CarState` fields or gating them per brand, an onroad HUD
  overlay, PitStop pages, new params or manual translations, the mici developer layout.

## Steps

- [x] Change the opendbc `CarStateSP` dataclass and `CarStateExt` for the raw DAS blind spot fields,
      add the opendbc tests and commit in the `opendbc_repo` submodule (`92d59de3`).
- [x] Add the matching `CarStateSP` fields to `openpilot/cereal/custom.capnp` (default 255) and bump
      the `opendbc_repo` pointer.
- [x] Add `radarTracks` to the UI `SubMaster` list in `openpilot/selfdrive/ui/ui_state.py`.
- [x] Implement the pure status collector and value/severity formatting in
      `openpilot/selfdrive/ui/sunnypilot/layouts/settings/vehicle_status_data.py` for all sections,
      including the generic rows, raw DAS blind spot mapping, calibration, GPS, device, the
      standalone parking sensor formatting and the "Unreliable" values.
- [x] Implement `VehicleStatusDialog` (dark panel, title, scroller with top status tiles, car
      diagram for parking sensors and blind spots, compact section rows, dimmed "Unreliable" section
      at the bottom, 5 Hz refresh, Close button, ESC).
- [x] Add the "Vehicle Status" row below "Error Log" in `DeveloperLayoutSP` and push the dialog in
      its callback.
- [x] Add unit tests for the collector/formatter.
- [x] Run lint and unit tests, update this plan, request review.

## Verification

- [x] Tests/lint:
  - `python -m unittest opendbc.car.tesla.tests.test_tesla`: 86 tests OK (Windows venv, opendbc_repo).
  - `python -m unittest openpilot.selfdrive.ui.sunnypilot.tests.test_vehicle_status`: 29 tests OK
    (runs with the project `.venv` and with the system Python 3.14).
  - `convert_to_capnp` check: `CarStateSP` default -> 255, values 1/2 round-trip.
  - `uvx ruff check` on the changed main-repository Python files: all checks passed; opendbc
    files clean against the repository config apart from pre-existing findings.
  - `scripts/lint/check_indentation.py` on the changed files: pass; dependency budget check: pass.
  - `raylib_nb` and `fcntl` are not available on this Windows host, so `scripts/lint/lint.sh` as a
    whole, `ty` and the widget import cannot be run locally; verified on the comma device after
    the update instead.
- [x] Plan-match check against this file before commit.
- [x] Independent subagent review (reviewer, verdict): both `glm-5.3-flash` and
      `deepseek-v4.1-flash` review the diff; fix every finding and re-review until clean.
      Round 1 findings (both): diagram geometry overflowed the panel / caption overlapped the rear
      boxes; combined radar errors could downgrade BAD to WARN; missing Blind spot section and
      Standstill row; GPS source ignored `valid`; nits (cumulative lost counters, cruise set speed,
      invalid plural, preEnabled tile, thermal text, DAS label on non-HW1, close button child,
      dimmed flag, accelPedal expression). All fixed; tests extended (86 opendbc, 27 UI).
      Round 2 findings (both): DAS row severity did not match the diagram; `heartbeatLost` missing
      from the Panda faults row; plan wording about invalid services was too broad; duplicated
      parking no-data text in the diagram; DAS label rect overlapped the car by ~6 px; layout
      helpers not tested for the diagram bounds / severity mapping. All fixed (shared
      `das_blind_spot_severity`, `diagram_layout` bounds helper, single no-data caption, narrower
      DAS label, plan wording narrowed; tests now 29 UI).
      Round 3 verdict: both reviewers report no bugs remain (deepseek-v4.1-flash, glm-5.3-flash).
- [x] Device check: device updated through the built-in updater to `3c3e938de0` (submodule
      `opendbc_repo` at `92d59de3e3`), manager and UI process running without crashes, car
      disconnected so live modules show No data as expected. Rendering checked on the device with
      the raylib software renderer (BIG=1, 2160x1080): real live substate capture (CAN OK, Panda
      Harness warning because no car harness, Radar/GPS/openpilot No data, thermal OK, empty car
      diagram with L/R markers) and a fully populated Tesla HW1 demo snapshot (tiles with green/
      red values, colored parking sensor boxes around the car, DAS labels under the markers,
      section rows, dimmed Unreliable section at the bottom). Live onroad values on the car remain
      for the user to confirm.

## Status

- [x] in progress (implementation done, waiting for review and device verification)
- [x] done
