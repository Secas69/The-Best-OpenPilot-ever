"""
Copyright (c) 2021-, Haibin Wen, sunnypilot, and a number of other contributors.

This file is part of sunnypilot and is licensed under the MIT License.
See the LICENSE.md file in the root directory for more details.
"""
import unittest
from types import SimpleNamespace

from openpilot.cereal import log, custom
from opendbc.car.structs import car as car_structs
from openpilot.selfdrive.ui.sunnypilot.layouts.settings.vehicle_status_data import (
  CAR_BODY_HEIGHT, DIAGRAM_HEIGHT, DIAGRAM_TOP_MARGIN, PARK_NO_OBJECT, PARK_SENSOR_OFF, SENSOR_BOX_HEIGHT, SENSOR_GAP,
  Severity, collect_vehicle_status, das_blind_spot_severity, das_blind_spot_text, diagram_layout, distribute,
  humanize_enum, park_sensor_severity, park_sensor_text,
)


class FakeSM:
  def __init__(self, messages, invalid=()):
    self._messages = dict(messages)
    self.alive = dict.fromkeys(messages, True)
    self.valid = {name: name not in invalid for name in messages}

  def __getitem__(self, name):
    return self._messages[name]


def car_params(**values):
  cp = car_structs.CarParams.new_message()
  cp.brand = values.get("brand", "tesla")
  cp.carFingerprint = values.get("carFingerprint", "TESLA_MODEL_S_HW1")
  cp.steerControlType = values.get("steerControlType", "angle")
  cp.openpilotLongitudinalControl = values.get("openpilotLongitudinalControl", True)
  cp.radarUnavailable = values.get("radarUnavailable", False)
  return cp


def car_params_sp(nnlc="MOCK"):
  cp_sp = custom.CarParamsSP.new_message()
  cp_sp.neuralNetworkLateralControl.model.name = nnlc
  return cp_sp


def base_messages(**overrides):
  messages = {
    "carState": car_structs.CarState.new_message(),
    "carStateSP": custom.CarStateSP.new_message(),
    "carControl": car_structs.CarControl.new_message(),
    "selfdriveState": log.SelfdriveState.new_message(),
    "selfdriveStateSP": custom.SelfdriveStateSP.new_message(),
    "radarState": log.RadarState.new_message(),
    "radarTracks": car_structs.RadarData.new_message(),
    "pandaStates": [log.PandaState.new_message()],
    "onroadEvents": [],
    "vehicleParameters": log.VehicleParameters.new_message(),
    "lateralDelay": log.LateralDelay.new_message(),
    "lateralTorqueParameters": log.LateralTorqueParameters.new_message(),
    "gpsLocationExternal": log.GpsLocationData.new_message(),
    "deviceState": log.DeviceState.new_message(),
  }
  messages.update(overrides)
  return messages


def collect(messages=None, CP=None, CP_SP=None, is_metric=True, invalid=()):
  return collect_vehicle_status(FakeSM(base_messages(**(messages or {})), invalid), CP or car_params(), CP_SP or car_params_sp(), is_metric)


def section(status, title):
  return next(s for s in status.sections if s.title == title)


def row(status, title, label):
  return next(r for r in section(status, title).rows if r.label == label)


class TestHelpers(unittest.TestCase):
  def test_park_sensor_text(self):
    self.assertEqual("-", park_sensor_text(PARK_NO_OBJECT))
    self.assertEqual("off", park_sensor_text(PARK_SENSOR_OFF))
    self.assertEqual("100", park_sensor_text(100))
    self.assertEqual("?", park_sensor_text(0))

  def test_park_sensor_severity(self):
    self.assertEqual(Severity.BAD, park_sensor_severity(60))
    self.assertEqual(Severity.WARN, park_sensor_severity(61))
    self.assertEqual(Severity.WARN, park_sensor_severity(150))
    self.assertEqual(Severity.OK, park_sensor_severity(151))
    self.assertEqual(Severity.OK, park_sensor_severity(300))
    self.assertEqual(Severity.DIM, park_sensor_severity(PARK_NO_OBJECT))
    self.assertEqual(Severity.DIM, park_sensor_severity(PARK_SENSOR_OFF))
    self.assertEqual(Severity.DIM, park_sensor_severity(0))

  def test_distribute(self):
    self.assertEqual((), distribute(0, -100, 100))
    self.assertEqual((10.,), distribute(1, 0, 20))
    self.assertEqual((-100., 0., 100.), distribute(3, -100, 100))
    self.assertEqual(6, len(distribute(6, -280, 280)))

  def test_das_blind_spot_text(self):
    self.assertEqual(["none", "level 1", "level 2", "SNA", "n/a", "n/a"], [das_blind_spot_text(level) for level in (0, 1, 2, 3, 255, 9)])

  def test_das_blind_spot_severity(self):
    self.assertEqual([Severity.OK, Severity.BAD, Severity.BAD, Severity.DIM, Severity.DIM],
                     [das_blind_spot_severity(level) for level in (0, 1, 2, 3, 255)])

  def test_diagram_bounds(self):
    bounds = diagram_layout()
    self.assertEqual(DIAGRAM_TOP_MARGIN, bounds.front_y)
    self.assertEqual(DIAGRAM_TOP_MARGIN + SENSOR_BOX_HEIGHT + SENSOR_GAP, bounds.body_y)
    self.assertEqual(bounds.body_y + CAR_BODY_HEIGHT + SENSOR_GAP, bounds.rear_y)
    self.assertLessEqual(bounds.rear_y + SENSOR_BOX_HEIGHT, bounds.caption_y)
    self.assertLessEqual(bounds.caption_y + 34, DIAGRAM_HEIGHT)

  def test_humanize_enum(self):
    self.assertEqual("Soft Disabling", humanize_enum("softDisabling"))
    self.assertEqual("Tesla Legacy", humanize_enum("teslaLegacy"))
    self.assertEqual("Drive", humanize_enum("drive"))
    self.assertEqual("Not Connected", humanize_enum("notConnected"))


class TestVehicleStatus(unittest.TestCase):
  def test_no_data_anywhere(self):
    status = collect_vehicle_status(FakeSM({}), None, None, True)
    self.assertEqual(["No data"] * 6, [tile.value for tile in status.tiles])
    self.assertTrue(all(tile.severity == Severity.DIM for tile in status.tiles))
    self.assertFalse(status.park.available)
    self.assertFalse(status.blind.openpilot_available)
    self.assertEqual("No data", row(status, "Vehicle", "Vehicle").value)
    self.assertEqual("No data", row(status, "Body (Tesla HW1)", "Body").value)
    self.assertEqual(["Vehicle", "CAN and panda", "Radar", "Openpilot", "Blind spot", "Calibration", "GPS", "Device",
                      "Body (Tesla HW1)", "Unreliable"], [s.title for s in status.sections])

  def test_vehicle_profile_and_state(self):
    cp = car_params(brand="toyota", carFingerprint="TOYOTA_COROLLA_TSS2", steerControlType="torque", radarUnavailable=True)
    cp.alphaLongitudinalAvailable = True
    cp.fuzzyFingerprint = True
    cs = car_structs.CarState.new_message()
    cs.vEgo = 10.
    cs.gearShifter = "drive"
    cs.cruiseState.enabled = True
    cs.cruiseState.speed = 20.
    cs.steeringAngleDeg = -12.5
    cs.steeringPressed = True
    cs.gasPressed = True
    cs.doorOpen = True
    cs.seatbeltUnlatched = True
    cs.leftBlinker = True
    cs.leftBlindspot = True
    cs.canErrorCounter = 3
    status = collect({"carState": cs}, CP=cp, CP_SP=car_params_sp("nnlc_v2"))

    self.assertEqual("TOYOTA_COROLLA_TSS2 (fuzzy)", row(status, "Vehicle", "Platform").value)
    self.assertEqual("toyota", row(status, "Vehicle", "Brand").value)
    self.assertEqual("openpilot (alpha available)", row(status, "Vehicle", "Longitudinal").value)
    self.assertEqual("Torque", row(status, "Vehicle", "Steering type").value)
    self.assertEqual("nnlc_v2", row(status, "Vehicle", "Lateral model").value)
    self.assertEqual("Drive", row(status, "Vehicle", "Gear").value)
    self.assertEqual("36 km/h", row(status, "Vehicle", "Speed").value)
    self.assertEqual("Active, set 72 km/h", row(status, "Vehicle", "Cruise").value)
    self.assertEqual("-12.5° (pressed)", row(status, "Vehicle", "Steering").value)
    self.assertEqual("Gas", row(status, "Vehicle", "Pedals").value)
    self.assertEqual("No", row(status, "Vehicle", "Standstill").value)
    self.assertEqual("Open", row(status, "Vehicle", "Doors").value)
    self.assertEqual("Unlatched", row(status, "Vehicle", "Seatbelt").value)
    self.assertEqual("Left", row(status, "Vehicle", "Blinkers").value)
    self.assertEqual("3", row(status, "CAN and panda", "No-frame cycles").value)
    self.assertEqual(Severity.WARN, row(status, "CAN and panda", "No-frame cycles").severity)
    self.assertTrue(status.blind.left)
    self.assertFalse(status.blind.right)

  def test_imperial_speed_and_wheel_speeds(self):
    cs = car_structs.CarState.new_message()
    cs.vEgo = 10.
    cs.cruiseState.speed = 10.
    cs.wheelSpeeds.fl = cs.wheelSpeeds.fr = cs.wheelSpeeds.rl = cs.wheelSpeeds.rr = 10.
    status = collect({"carState": cs}, is_metric=False)
    self.assertEqual("22 mph", row(status, "Vehicle", "Speed").value)
    self.assertEqual("FL 22.4, FR 22.4, RL 22.4, RR 22.4 mph", row(status, "Unreliable", "Wheel speeds").value)

  def test_mode_flags(self):
    for attr, expected in (("passive", "Passive"), ("dashcamOnly", "Dashcam only"), ("notCar", "Not a car")):
      cp = car_params()
      setattr(cp, attr, True)
      with self.subTest(attr=attr):
        self.assertEqual(expected, row(collect({}, CP=cp), "Vehicle", "Mode").value)

  def test_can_and_panda(self):
    cs = car_structs.CarState.new_message()
    cs.canValid = True
    cs.canTimeout = False
    panda = log.PandaState.new_message()
    panda.canState0.busOff = True
    panda.canState0.busOffCnt = 2
    panda.canState1.errorPassive = True
    panda.canState1.receiveErrorCnt = 4
    panda.canState2.errorWarning = True
    panda.canState2.transmitErrorCnt = 7
    panda.safetyModel = "teslaLegacy"
    panda.safetyParam = 4
    panda.controlsAllowed = True
    panda.harnessStatus = "normal"
    panda.ignitionLine = True
    panda.voltage = 12300
    panda.current = 450
    panda.safetyTxBlocked = 2
    status = collect({"carState": cs, "pandaStates": [panda]})
    self.assertEqual(Severity.BAD, row(status, "CAN and panda", "CAN bus 0").severity)
    self.assertEqual("Bus off (2x)", row(status, "CAN and panda", "CAN bus 0").value)
    self.assertEqual("Error passive (rx 4, tx 0)", row(status, "CAN and panda", "CAN bus 1").value)
    self.assertEqual(Severity.WARN, row(status, "CAN and panda", "CAN bus 2").severity)
    self.assertEqual("Error warning (rx 0, tx 7)", row(status, "CAN and panda", "CAN bus 2").value)
    self.assertEqual(Severity.BAD, status.tiles[0].severity)
    self.assertEqual("Bus off", status.tiles[0].value)
    self.assertEqual("Tesla Legacy (param 4)", row(status, "CAN and panda", "Safety model").value)
    self.assertEqual("12.3 V, 0.45 A", row(status, "CAN and panda", "Panda power").value)
    self.assertEqual("TX blocked 2", row(status, "CAN and panda", "Safety errors").value)
    self.assertEqual(Severity.WARN, row(status, "CAN and panda", "Safety errors").severity)
    self.assertEqual("Yes", row(status, "CAN and panda", "Controls allowed").value)
    self.assertEqual("Line", row(status, "CAN and panda", "Ignition").value)

  def test_car_can_invalid(self):
    cs = car_structs.CarState.new_message()
    cs.canValid = False
    status = collect({"carState": cs})
    self.assertEqual("Invalid", row(status, "CAN and panda", "Car CAN").value)
    self.assertEqual(Severity.BAD, status.tiles[0].severity)
    cs = car_structs.CarState.new_message()
    cs.canTimeout = True
    status = collect({"carState": cs})
    self.assertEqual("Bus timeout", row(status, "CAN and panda", "Car CAN").value)

  def test_panda_faults_and_harness(self):
    panda = log.PandaState.new_message()
    panda.harnessStatus = "notConnected"
    status = collect({"pandaStates": [panda]})
    self.assertEqual("Not Connected", row(status, "CAN and panda", "Harness").value)
    self.assertEqual(Severity.WARN, row(status, "CAN and panda", "Harness").severity)
    panda.faults = ["relayMalfunction"]
    panda.faultStatus = "faultPerm"
    status = collect({"pandaStates": [panda]})
    self.assertEqual(Severity.BAD, status.tiles[1].severity)
    self.assertEqual("Fault Perm, Relay Malfunction", row(status, "CAN and panda", "Panda faults").value)
    panda = log.PandaState.new_message()
    panda.heartbeatLost = True
    status = collect({"pandaStates": [panda]})
    self.assertEqual(Severity.BAD, status.tiles[1].severity)
    self.assertEqual("Heartbeat lost", row(status, "CAN and panda", "Panda faults").value)
    self.assertEqual(Severity.BAD, row(status, "CAN and panda", "Panda faults").severity)

  def test_radar(self):
    cp = car_params(radarUnavailable=True)
    status = collect({}, CP=cp)
    self.assertEqual(("Radar", "Unavailable", Severity.WARN), (status.tiles[2].label, status.tiles[2].value, status.tiles[2].severity))
    self.assertEqual("Unavailable", row(status, "Radar", "Radar config").value)

    tracks = car_structs.RadarData.new_message()
    tracks.points = [{"trackId": 1, "dRel": 20., "yRel": 0., "vRel": 0.}]
    rs = log.RadarState.new_message()
    rs.radarErrors.canError = True
    rs.leadOne.present = True
    rs.leadOne.radar = True
    rs.leadOne.dRel = 25.
    rs.leadOne.vRel = -1.5
    status = collect({"radarTracks": tracks, "radarState": rs})
    self.assertEqual("1 object", row(status, "Radar", "Radar data").value)
    self.assertEqual("CAN error", row(status, "Radar", "Radar errors").value)
    self.assertEqual("Radar, 25.0 m, -1.5 m/s", row(status, "Radar", "Lead vehicle").value)
    self.assertEqual(Severity.BAD, status.tiles[2].severity)
    status = collect({"radarTracks": tracks}, invalid=("radarTracks",))
    self.assertEqual("1 object (invalid)", row(status, "Radar", "Radar data").value)
    self.assertEqual(Severity.WARN, row(status, "Radar", "Radar data").severity)
    rs = log.RadarState.new_message()
    rs.leadOne.present = True
    rs.leadOne.radar = False
    status = collect({"radarState": rs})
    self.assertEqual("Vision, 0.0 m, +0.0 m/s", row(status, "Radar", "Lead vehicle").value)

  def test_radar_errors_combined(self):
    rs = log.RadarState.new_message()
    rs.radarErrors.canError = True
    rs.radarErrors.radarUnavailableTemporary = True
    status = collect({"radarState": rs})
    self.assertEqual("CAN error, temporarily unavailable", row(status, "Radar", "Radar errors").value)
    self.assertEqual(Severity.BAD, row(status, "Radar", "Radar errors").severity)
    self.assertEqual(Severity.BAD, status.tiles[2].severity)
    rs = log.RadarState.new_message()
    rs.radarErrors.radarUnavailableTemporary = True
    status = collect({"radarState": rs})
    self.assertEqual(Severity.WARN, status.tiles[2].severity)

  def test_radar_no_lead_and_no_tracks(self):
    status = collect({})
    self.assertEqual("None", row(status, "Radar", "Lead vehicle").value)
    self.assertEqual("0 objects", row(status, "Radar", "Radar data").value)
    self.assertEqual("None", row(status, "Radar", "Radar errors").value)

  def test_blind_spot_and_parking(self):
    cs = car_structs.CarState.new_message()
    cs.leftBlindspot = True
    cs_sp = custom.CarStateSP.new_message()
    cs_sp.dasBlindSpotRearLeft = 2
    cs_sp.dasBlindSpotRearRight = 1
    cs_sp.body.valid = True
    cs_sp.body.parkSensorsFront = [100, 500, 511, 250, 60, 200]
    cs_sp.body.parkSensorsRear = [500, 500, 500, 500, 500, 500]
    status = collect({"carState": cs, "carStateSP": cs_sp})
    self.assertEqual((True, False), (status.blind.left, status.blind.right))
    self.assertTrue(status.blind.das_available)
    self.assertEqual((2, 1), (status.blind.das_left, status.blind.das_right))
    self.assertEqual("Detected", row(status, "Blind spot", "Left").value)
    self.assertEqual("Clear", row(status, "Blind spot", "Right").value)
    self.assertEqual("level 2", row(status, "Blind spot", "DAS left").value)
    self.assertEqual(Severity.BAD, row(status, "Blind spot", "DAS left").severity)
    self.assertEqual("level 1", row(status, "Blind spot", "DAS right").value)
    self.assertEqual(Severity.BAD, row(status, "Blind spot", "DAS right").severity)
    self.assertEqual([100, 500, 511, 250, 60, 200], list(status.park.front))
    self.assertEqual([500] * 6, list(status.park.rear))
    self.assertTrue(status.park.available)

  def test_blind_spot_no_fresh_das(self):
    cs_sp = custom.CarStateSP.new_message()
    status = collect({"carStateSP": cs_sp})
    self.assertFalse(status.blind.das_available)
    self.assertEqual((255, 255), (status.blind.das_left, status.blind.das_right))
    self.assertEqual("n/a", row(status, "Blind spot", "DAS left").value)
    self.assertEqual(Severity.DIM, row(status, "Blind spot", "DAS left").severity)
    self.assertEqual("Clear", row(status, "Blind spot", "Left").value)
    self.assertTrue(section(status, "Unreliable").dimmed)

  def test_empty_parking_lists(self):
    cs_sp = custom.CarStateSP.new_message()
    cs_sp.body.valid = True
    status = collect({"carStateSP": cs_sp})
    self.assertFalse(status.park.available)
    self.assertTrue(section(status, "Body (Tesla HW1)").rows)

  def test_body(self):
    cs_sp = custom.CarStateSP.new_message()
    status = collect({"carStateSP": cs_sp})
    self.assertEqual("No data", row(status, "Body (Tesla HW1)", "Body").value)
    self.assertFalse(status.park.available)

    cs_sp = custom.CarStateSP.new_message()
    cs_sp.body.valid = True
    cs_sp.body.cabinTemp = 23.
    cs_sp.body.motorTorque = -20.5
    cs_sp.body.accelPedal = 0.4
    cs_sp.body.configValid = True
    cs_sp.body.dualMotor = True
    cs_sp.body.country = "CH"
    status = collect({"carStateSP": cs_sp})
    self.assertEqual("23.0 °C", row(status, "Body (Tesla HW1)", "Cabin temperature").value)
    self.assertEqual("-20 Nm", row(status, "Body (Tesla HW1)", "Motor torque").value)
    self.assertEqual("40 %", row(status, "Body (Tesla HW1)", "Accel pedal").value)
    self.assertEqual("AWD, CH", row(status, "Body (Tesla HW1)", "Config").value)

  def test_nan_body_values_are_no_data(self):
    cs_sp = custom.CarStateSP.new_message()
    cs_sp.body.valid = True
    cs_sp.body.cabinTemp = float("nan")
    status = collect({"carStateSP": cs_sp})
    self.assertEqual("No data", row(status, "Body (Tesla HW1)", "Cabin temperature").value)

  def test_openpilot_and_events(self):
    ss = log.SelfdriveState.new_message()
    ss.state = "enabled"
    ss.enabled = True
    ss.alertText1 = "Take control"
    ss_sp = custom.SelfdriveStateSP.new_message()
    ss_sp.mads.enabled = True
    ss_sp.mads.active = True
    cc = car_structs.CarControl.new_message()
    cc.latActive = True
    cc.longActive = False
    cc.cruiseControl.override = True
    cc.actuators.longControlState = "pid"
    cc.actuators.accel = 1.5
    cc.actuators.torque = 0.25
    events = [SimpleNamespace(name="canError"), SimpleNamespace(name="steerOverride")]
    status = collect({"selfdriveState": ss, "selfdriveStateSP": ss_sp, "carControl": cc, "onroadEvents": events})
    self.assertEqual("Enabled", row(status, "Openpilot", "State").value)
    self.assertEqual("Active", row(status, "Openpilot", "MADS").value)
    self.assertEqual("Active / Off", row(status, "Openpilot", "Lateral / Longitudinal").value)
    self.assertEqual("Yes", row(status, "Openpilot", "Cruise override").value)
    self.assertEqual("Pid", row(status, "Openpilot", "Long control").value)
    self.assertEqual("1.5 m/s², 25 %", row(status, "Openpilot", "Commanded").value)
    self.assertEqual("Take control", row(status, "Openpilot", "Alert").value)
    self.assertEqual("Can Error, Steer Override", row(status, "Openpilot", "Events").value)
    self.assertEqual("Enabled", status.tiles[4].value)

  def test_calibration(self):
    vp = log.VehicleParameters.new_message()
    vp.steerRatioValid = True
    vp.steerRatio = 15.5
    vp.angleOffsetValid = False
    ld = log.LateralDelay.new_message()
    ld.status = "estimated"
    ld.lateralDelay = 0.12
    ltp = log.LateralTorqueParameters.new_message()
    ltp.valid = True
    ltp.latAccelFactorFiltered = 1.234
    status = collect({"vehicleParameters": vp, "lateralDelay": ld, "lateralTorqueParameters": ltp})
    self.assertEqual("15.50", row(status, "Calibration", "Steer ratio").value)
    self.assertEqual("Calibrating", row(status, "Calibration", "Steering offset").value)
    self.assertEqual("120 ms", row(status, "Calibration", "Lateral delay").value)
    self.assertEqual("Valid, factor 1.234", row(status, "Calibration", "Torque calibration").value)
    ld.status = "unestimated"
    ld.calPerc = 40
    status = collect({"lateralDelay": ld})
    self.assertEqual("Calibrating 40 %", row(status, "Calibration", "Lateral delay").value)

  def test_gps(self):
    gps = log.GpsLocationData.new_message()
    gps.hasFix = True
    gps.satelliteCount = 11
    gps.horizontalAccuracy = 2.5
    status = collect({"gpsLocationExternal": gps})
    self.assertEqual("3D fix, 11 sats", row(status, "GPS", "Fix").value)
    self.assertEqual("2.5 m", row(status, "GPS", "Accuracy").value)
    self.assertEqual(("GPS", "Fix", Severity.OK), (status.tiles[3].label, status.tiles[3].value, status.tiles[3].severity))
    gps.hasFix = False
    status = collect({"gpsLocationExternal": gps})
    self.assertEqual("No fix", row(status, "GPS", "Fix").value)
    self.assertEqual(Severity.WARN, status.tiles[3].severity)

  def test_gps_invalid_external_falls_back_to_internal(self):
    external = log.GpsLocationData.new_message()
    external.hasFix = False
    internal = log.GpsLocationData.new_message()
    internal.hasFix = True
    internal.satelliteCount = 5
    status = collect({"gpsLocationExternal": external, "gpsLocation": internal}, invalid=("gpsLocationExternal",))
    self.assertEqual("3D fix, 5 sats", row(status, "GPS", "Fix").value)

  def test_device(self):
    device = log.DeviceState.new_message()
    device.thermalStatus = "ok"
    device.maxTempC = 45.6
    device.freeSpacePercent = 5.
    device.memoryUsagePercent = 42
    device.cpuUsagePercent = [10, 55, 20]
    device.powerDrawW = 3.2
    status = collect({"deviceState": device})
    self.assertEqual("46 °C", row(status, "Device", "Max temperature").value)
    self.assertEqual(Severity.WARN, row(status, "Device", "Free space").severity)
    self.assertEqual("55 %", row(status, "Device", "CPU").value)
    self.assertEqual("3.2 W", row(status, "Device", "Power draw").value)
    self.assertEqual(("Thermal", "OK", Severity.OK), (status.tiles[5].label, status.tiles[5].value, status.tiles[5].severity))
    device.thermalStatus = "critical"
    status = collect({"deviceState": device})
    self.assertEqual(Severity.BAD, status.tiles[5].severity)
    device.thermalStatus = "warmDEPRECATED"
    status = collect({"deviceState": device})
    self.assertEqual("Warm", row(status, "Device", "Thermal").value)
    self.assertEqual("Warm", status.tiles[5].value)

  def test_unreliable_section(self):
    cs = car_structs.CarState.new_message()
    cs.fuelGauge = 0.5
    cs.charging = True
    cs.parkingBrake = True
    cs.espDisabled = True
    cs.stockAeb = True
    cs.stockFcw = True
    cs.stockLkas = False
    status = collect({"carState": cs})
    self.assertEqual("50 %", row(status, "Unreliable", "Fuel gauge").value)
    self.assertEqual("Yes", row(status, "Unreliable", "Charging").value)
    self.assertEqual("Engaged", row(status, "Unreliable", "Parking brake").value)
    self.assertEqual("Yes", row(status, "Unreliable", "ESP disabled").value)
    self.assertEqual("On", row(status, "Unreliable", "Stock AEB").value)
    self.assertEqual("On", row(status, "Unreliable", "Stock FCW").value)
    self.assertEqual("Off", row(status, "Unreliable", "Stock LKAS").value)
    unreliable = section(status, "Unreliable")
    self.assertTrue(unreliable.note)
    self.assertTrue(unreliable.dimmed)
    self.assertTrue(all(r.severity == Severity.DIM for r in unreliable.rows))
    self.assertFalse(section(status, "Vehicle").dimmed)

  def test_disconnected_car_shows_no_data_instead_of_stale(self):
    status = collect_vehicle_status(FakeSM({}), None, None, True)
    self.assertEqual("No data", row(status, "Calibration", "Lateral delay").value)
    self.assertEqual("No data", row(status, "GPS", "Fix").value)
    self.assertEqual("No data", row(status, "Device", "Device").value)
    self.assertEqual("No data", row(status, "Unreliable", "Car state").value)
    self.assertEqual("No data", row(status, "Blind spot", "Left").value)


if __name__ == "__main__":
  unittest.main()
