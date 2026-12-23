# Optional stock AEB passthrough for Tesla HW1 with openpilot longitudinal

Date: 2026-12-23
Branches: dev

## Goal

On Tesla HW1 (Model S/X 2014-16) the car's own Automatic Emergency Braking (AEB) must keep working
while openpilot controls longitudinal (Alpha Longitudinal). It is an optional feature: a new
Developer-panel toggle "Emergency Braking (Optional)" (param `TeslaStockAeb`, default off) with the
same confirmation dialog + button cooldown timer as Blendful with the stock model. The feature uses
the same method as the upstream HW1 Autopark passthrough: the panda reads the AP1 ECU's own
`DAS_control`, latches the stock AEB, lets the stock `DAS_control` (with the AEB decel request) reach
the car and keeps openpilot's `DAS_control` off the bus while the stock AEB is in control.

## Background (what the code does today, and whether the Autopark method can work)

- Upstream re-enabled HW1 Autopark with a pass-through in `opendbc/safety/modes/tesla_legacy.h`
  (`4cd26506` "tesla_legacy: let the HW1 Autopark through", `ce69a0e7` "keep autopark going until the
  car's cruise is off"): the RX hook reads the AP1 ECU's own commands (`DAS_steeringControlType ==
  ANGLE_CONTROL` on 0x488, `DAS_accState` in APC states 5/6/9/11 on 0x2b9), latches
  `safety.tesla_legacy_stock_autopark` (rising edge; kept while the ECU still reports it and then
  while the car's cruise is still engaged, `still_holding`), and while latched the forward hook lets
  the stock 0x488 and 0x2b9 through and the TX hook rejects openpilot's copies. `carstate.py`
  `update_hw1_autopark` mirrors the latch.
- The AP1 ECU computes AEB itself and signals it in its own `DAS_control` (0x2b9 on bus 2) as
  `DAS_aebEvent == 1` (`AEB_ACTIVE`; see `opendbc/dbc/tesla_can.dbc` and `carstate.py` line ~241,
  which already sets `CS.stockAeb`; `car_events.py` raises `EventName.stockAeb`, the "BRAKE! Stock
  AEB: Risk of Collision" alert). With openpilot longitudinal the panda replaces the ECU's
  `DAS_control` with openpilot's (`TeslaCANRaven.create_longitudinal_command`,
  `fwd_hook` blocks 0x2b9 from bus 2 while `tesla_legacy_das_control_sent` and not stock long).
  This is why the Developer-panel warning says Alpha Longitudinal may disable AEB.
- `tesla_legacy.h` already has a level-based AEB path copied from the HW2/HW3 `tesla.h` mode: the RX
  hook sets `safety.tesla_legacy_stock_aeb = (DAS_aebEvent == 1)` from the stock `DAS_control`,
  `fwd_hook` stops blocking stock `DAS_control` while it is set, and the TX hook rejects openpilot's
  `DAS_control` while `stock_aeb` or `stock_autopark`. It is not gated by any param, has no latch
  (it drops the moment the ECU's latest frame is not `AEB_ACTIVE`), does not end openpilot's
  engagement, and has no HW1 test.
- The 1.x safety API limits the Autopark pattern in one point: `fwd_hook(bus_num, addr)` gets no
  frame data, and the panda calls `safety_fwd_hook` before `safety_rx_hook` for each received frame
  (`panda/board/drivers/bxcan.h`, `fdcan.h`). The frame that first carries `DAS_aebEvent == 1` is
  therefore still blocked; the next stock frame (25 Hz, 40 ms later) is forwarded once the latch is
  set. Tinkla/Unity's older safety API read the data inside its `fwd_hook` and forwarded that same
  frame (`xnor/tesla-unity` `panda/board/safety/safety_tesla.h` lines ~1217-1224, with
  `FLAG_TESLA_IGNORE_STOCK_AEB` as the inverse option, and it set `controls_allowed = false` on AEB).
- With Alpha Longitudinal off (`tesla_legacy_hw1_stock_long`) the stock `DAS_control` is forwarded
  unconditionally, so stock AEB already works there; this plan only changes the openpilot-long case.
- Conclusion: the Autopark method works for AEB in principle. Differences: AEB can start while
  openpilot is engaged (Autopark latches only while `!controls_allowed`), so the AEB latch also
  latches while engaged and ends openpilot's control at the rising edge (like Unity's
  `controls_allowed = false`); and the 1-frame delay exists as long as the safety API and panda
  hook order stay as they are.

## Behavior

- Toggle ON, Tesla HW1, openpilot long, `DAS_aebEvent == 1` (rising edge): latch `stock_aeb` and
  `exit_controls()`; while latched forward the stock `DAS_control` and reject openpilot's
  `DAS_control`; hold the latch while the ECU reports AEB and then while the car's cruise is still
  engaged (`still_holding`, same as Autopark), release when neither is true. openpilot is
  disengaged by the latch and the driver re-engages after the car's cruise went off.
- Toggle OFF (default): HW1 keeps openpilot long in control and does not pass the stock AEB frames
  through (the optional gate). HW2/HW3 legacy external-panda cars keep their existing unconditional
  behaviour. Stock-long HW1 (Alpha Longitudinal off) is unchanged.
- Param `TeslaStockAeb` (`PERSISTENT | BACKUP`, BOOL, default `"0"`). It is read when the car
  interface is built at start, so changing it needs a new onroad cycle; the toggle sets
  `OnroadCycleRequested` like the Alpha Longitudinal toggle.

## Scope

- Submodule `opendbc_repo` (Secas69/opendbc `hw1`):
  - `opendbc/safety/declarations.h`: `tesla_legacy_hw1_stock_aeb` in `SafetySetup`,
    `tesla_legacy_stock_aeb_prev` in `SafetyState`.
  - `opendbc/safety/modes/tesla_legacy.h`: `TESLA_PARAM_SP_STOCK_AEB = 128`, init, RX latch +
    `exit_controls()`, fwd/TX gating with the latch, resets.
  - `opendbc/safety/tests/test_tesla.py`: new `TestTeslaLegacyHW1StockAeb` (toggle on/off, multi-frame
    `AEB_ACTIVE`, the documented one-frame delay, latch/hold/release on cruise, HW2/HW3 and stock
    long unaffected).
  - `opendbc/sunnypilot/car/tesla/values.py`: `TeslaFlagsSP.STOCK_AEB = 256`,
    `TeslaSafetyFlagsSP.STOCK_AEB = 128`.
  - `opendbc/sunnypilot/car/interfaces.py`: `_initialize_tesla_stock_aeb` called from
    `setup_interfaces` (brand tesla, HW1 `MADS_STALK` marker, `CP.openpilotLongitudinalControl`,
    param == 1 -> sets both flags).
  - `opendbc/car/tesla/tests/test_tesla.py`: interface test for the flag gating.
  - `opendbc/car/tesla/todo_HW1.md`: update the AEB passthrough note.
- Superproject:
  - `openpilot/common/params_keys.h`: `TeslaStockAeb`.
  - `openpilot/sunnypilot/selfdrive/car/interfaces.py`: add `TeslaStockAeb` to the tesla keys in
    `initialize_params`.
  - `openpilot/selfdrive/ui/sunnypilot/layouts/settings/developer.py`: toggle "Emergency Braking
    (Optional)", warning `ConfirmDialog(..., button_cooldown=1.0)` like Blendful
    (`_on_blendful_toggled` in `models.py`), visible only for Tesla HW1 with
    `ShowAdvancedControls` on a non-release branch, enabled while not engaged; on confirm write the
    param and `OnroadCycleRequested`; on cancel leave it off; disabling writes `False` +
    `OnroadCycleRequested`.
  - `openpilot/selfdrive/ui/sunnypilot/tests/test_stock_aeb_warning.py`: cooldown, cancel, confirm,
    disable and visibility gating, modelled on `test_blendful_stock_warning.py`.
  - `.github/README.md`: one feature line for the optional stock AEB.
- Out of scope: the mici small-screen Developer panel, Sunnylink SDUI pages (`developer.yaml`,
  `settings_ui.json`), panda firmware and the safety API signature/hook order (only if the
  verification shows the one-frame delay breaks AEB, then as a separate plan), HW2/HW3 behaviour,
  and any openpilot-sent AEB event (forbidden, unchanged).

## Steps

- [ ] Commit this plan first (`plan: optional stock AEB passthrough for Tesla HW1`).
- [ ] Safety: add the param sp flag, latch + `exit_controls()` (HW1, flag on, not stock long), gate
      the existing `stock_aeb` path for HW1, keep the legacy external-panda path unchanged, reset in
      init.
- [ ] Safety tests: `TestTeslaLegacyHW1StockAeb` in `opendbc/safety/tests/test_tesla.py`.
- [ ] Car interface: new CP_SP flags in `values.py`, `_initialize_tesla_stock_aeb` in
      `opendbc/sunnypilot/car/interfaces.py`, `TeslaStockAeb` in `params_keys.h` and in
      `openpilot/sunnypilot/selfdrive/car/interfaces.py`, interface tests.
- [ ] UI: Developer toggle + warning dialog with `button_cooldown=1.0`, handler, visibility/enable
      gating, `OnroadCycleRequested`; UI tests.
- [ ] Docs: `.github/README.md` feature line, `todo_HW1.md`.
- [ ] Run lint and the tests that run on the host; record the safety-test result from Linux/CI.
- [ ] Independent review by both subagents (`deepseek-v4.1-flash` and `glm-5.3-flash`), fix every
      finding and re-review until both report no bugs.
- [ ] Plan-match check, privacy scan, commit the submodule change first and the pointer bump in the
      same task.

## Verification

- [ ] Safety tests (`opendbc/safety/tests/test_tesla.py`) on Linux/CI (needs the safety C build) and
      opendbc car tests (`opendbc/car/tesla/tests/test_tesla.py`).
- [ ] openpilot tests: UI warning test, params tests; ruff and `py_compile` on the changed files.
- [ ] Plan-match check: diff touches only the files in Scope.
- [ ] Independent subagent review: `deepseek-v4.1-flash` and `glm-5.3-flash`, both no bugs before
      commit.
- [ ] Device check: toggle visible on a Tesla HW1 only (with Show Advanced Controls), warning dialog
      buttons disabled for the first second, cancel leaves the param off, confirm writes
      `TeslaStockAeb` and requests the onroad cycle; param reaches `CarParamsSP.safetyParam` bit 128
      with Alpha Longitudinal on; with Alpha Longitudinal off no bit is set.
- [ ] Car/bench check (needs the car or a panda CAN bench, CAN log): with the toggle on and Alpha
      Longitudinal on, a stock `DAS_control` frame with `DAS_aebEvent == 1` is followed by forwarded
      stock `DAS_control` frames and rejected openpilot `DAS_control` frames within one 25 Hz frame
      (40 ms), `controls_allowed` drops and the latch holds until the car's cruise is off. This also
      confirms that the AP1 ECU keeps `DAS_aebEvent == 1` over consecutive frames.

## Risks and open points

1. If the AP1 ECU only sends `DAS_aebEvent == 1` in a single frame, the 1.x hook order drops exactly
   that frame. The plan documents the one-frame delay in a safety test; if the car/bench check shows
   a single-frame pulse, a follow-up has to make the forward decision data-aware (panda firmware and
   safety API change).
2. Whether the ESP accepts the switch between openpilot's and the AP1 ECU's `DAS_control` stream
   (counter continuity) is the same assumption the upstream HW2/HW3 stock AEB passthrough makes;
   confirm in the car/bench check.
3. `exit_controls()` at the AEB rising edge leads to openpilot's `controlsMismatch` disable while the
   `stockAeb` BRAKE alert is active; check the alert priority on the device and, if "Controls
   Mismatch" covers the BRAKE alert, reconsider whether to end controls from the panda or only keep
   openpilot's `DAS_control` rejected while the latch is set.
4. The latch hold uses the car's cruise state (`still_holding`, like Autopark): if the car keeps
   cruise engaged after AEB, the stock `DAS_control` (stock ACC) stays in control until the driver
   cancels cruise; if the car cancels cruise on AEB, the latch releases after `aebEvent` drops.
5. Toggle OFF changes today's HW1 behaviour: currently the level-based AEB forwarding is active
   unconditionally on HW1. Off = stock AEB frames are blocked while openpilot long controls (the
   optional gate), on = passthrough. If "off = today's behaviour, on = latch + exit_controls" is
   preferred instead, say so before implementation.

## Status

- [ ] in progress
- [ ] done
