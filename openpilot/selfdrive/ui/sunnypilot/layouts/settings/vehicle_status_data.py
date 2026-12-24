"""
Copyright (c) 2021-, Haibin Wen, sunnypilot, and a number of other contributors.

This file is part of sunnypilot and is licensed under the MIT License.
See the LICENSE.md file in the root directory for more details.

Pure data collection and formatting for the Developer > Vehicle Status screen. No UI imports, so it can
be unit tested without a window.
"""
import math
import re
from dataclasses import dataclass, field
from enum import StrEnum

MPS_TO_KPH = 3.6
MPS_TO_MPH = 2.2369362920544

PARK_NO_OBJECT = 500
PARK_SENSOR_OFF = 511
DAS_BLIND_SPOT_SNA = 255

PARK_NEAR_CM = 60    # red
PARK_MID_CM = 150    # yellow, above is green

# car diagram geometry, shared by the widget and the bounds test
DIAGRAM_HEIGHT = 560
DIAGRAM_TOP_MARGIN = 16
CAR_BODY_HEIGHT = 330
SENSOR_BOX_HEIGHT = 52
SENSOR_GAP = 26
DIAGRAM_CAPTION_HEIGHT = 34
DIAGRAM_CAPTION_MARGIN = 8


class Severity(StrEnum):
  INFO = "info"
  OK = "ok"
  WARN = "warn"
  BAD = "bad"
  DIM = "dim"


@dataclass(frozen=True)
class Row:
  label: str
  value: str
  severity: Severity = Severity.INFO


@dataclass(frozen=True)
class Section:
  title: str
  rows: list[Row]
  note: str = ""
  dimmed: bool = False


@dataclass(frozen=True)
class Tile:
  label: str
  value: str
  severity: Severity = Severity.INFO


@dataclass(frozen=True)
class ParkSensors:
  front: tuple[int, ...] = field(default_factory=tuple)
  rear: tuple[int, ...] = field(default_factory=tuple)

  @property
  def available(self) -> bool:
    return bool(self.front or self.rear)


@dataclass(frozen=True)
class BlindSpot:
  openpilot_available: bool = False
  left: bool = False
  right: bool = False
  das_available: bool = False
  das_left: int = DAS_BLIND_SPOT_SNA
  das_right: int = DAS_BLIND_SPOT_SNA


@dataclass(frozen=True)
class VehicleStatus:
  tiles: list[Tile]
  sections: list[Section]
  park: ParkSensors
  blind: BlindSpot


def humanize_enum(value) -> str:
  text = str(value)
  text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", text).replace("_", " ").strip()
  return f"{text[0].upper()}{text[1:]}" if text else ""


def park_sensor_text(cm: int) -> str:
  if cm == PARK_NO_OBJECT:
    return "-"
  if cm == PARK_SENSOR_OFF:
    return "off"
  return str(cm) if 0 < cm < PARK_NO_OBJECT else "?"


def park_sensor_severity(cm: int) -> Severity:
  if cm == PARK_SENSOR_OFF:
    return Severity.DIM
  if cm == PARK_NO_OBJECT:
    return Severity.DIM
  if 0 < cm <= PARK_NEAR_CM:
    return Severity.BAD
  if 0 < cm <= PARK_MID_CM:
    return Severity.WARN
  return Severity.OK if 0 < cm < PARK_NO_OBJECT else Severity.DIM


def distribute(count: int, start: float, end: float) -> tuple[float, ...]:
  if count <= 0:
    return ()
  if count == 1:
    return ((start + end) / 2,)
  step = (end - start) / (count - 1)
  return tuple(start + i * step for i in range(count))


def das_blind_spot_text(level: int) -> str:
  if level == DAS_BLIND_SPOT_SNA:
    return "n/a"
  if level == 0:
    return "none"
  if level == 1:
    return "level 1"
  if level == 2:
    return "level 2"
  if level == 3:
    return "SNA"
  return "n/a"


def das_blind_spot_severity(level: int) -> Severity:
  if level in (1, 2):
    return Severity.BAD
  if level == 0:
    return Severity.OK
  return Severity.DIM


@dataclass(frozen=True)
class DiagramBounds:
  front_y: float
  body_y: float
  rear_y: float
  caption_y: float


def diagram_layout(height: float = DIAGRAM_HEIGHT) -> DiagramBounds:
  front_y = DIAGRAM_TOP_MARGIN
  body_y = front_y + SENSOR_BOX_HEIGHT + SENSOR_GAP
  rear_y = body_y + CAR_BODY_HEIGHT + SENSOR_GAP
  caption_y = height - DIAGRAM_CAPTION_MARGIN - DIAGRAM_CAPTION_HEIGHT
  return DiagramBounds(front_y, body_y, rear_y, caption_y)


class _Sources:
  def __init__(self, sm, CP, CP_SP, is_metric: bool):
    self.sm = sm
    self.CP = CP
    self.CP_SP = CP_SP
    self.is_metric = is_metric

  def alive(self, service: str) -> bool:
    alive = getattr(self.sm, "alive", None)
    return self.sm is not None and alive is not None and bool(alive.get(service, False))

  def valid(self, service: str) -> bool:
    valid = getattr(self.sm, "valid", None)
    return self.alive(service) and valid is not None and bool(valid.get(service, False))

  def msg(self, service: str):
    if not self.alive(service):
      return None
    try:
      return self.sm[service]
    except Exception:
      return None


def _speed_value(v_ego: float, is_metric: bool) -> str:
  return f"{v_ego * (MPS_TO_KPH if is_metric else MPS_TO_MPH):.0f} {'km/h' if is_metric else 'mph'}"


def _float_text(value, fmt: str, unit: str = "") -> str:
  try:
    number = float(value)
  except (TypeError, ValueError):
    return "No data"
  if math.isnan(number) or math.isinf(number):
    return "No data"
  return f"{fmt.format(number)}{f' {unit}' if unit else ''}"


def _yes_no(value: bool, yes: str = "Yes", no: str = "No") -> str:
  return yes if value else no


def _bus_status(state) -> tuple[str, Severity]:
  rx = int(getattr(state, "receiveErrorCnt", 0))
  tx = int(getattr(state, "transmitErrorCnt", 0))
  lost_tx = int(getattr(state, "totalTxLostCnt", 0))
  lost_rx = int(getattr(state, "totalRxLostCnt", 0))
  if state.busOff:
    return f"Bus off ({int(state.busOffCnt)}x)", Severity.BAD
  if state.errorPassive:
    return f"Error passive (rx {rx}, tx {tx})", Severity.BAD
  if state.errorWarning:
    return f"Error warning (rx {rx}, tx {tx})", Severity.WARN
  if lost_tx or lost_rx:
    return f"OK (lost tx {lost_tx}, rx {lost_rx})", Severity.INFO
  return "OK", Severity.OK


def _can_tile(cs, panda) -> Tile:
  if cs is None and panda is None:
    return Tile("CAN", "No data", Severity.DIM)
  if cs is not None and (not cs.canValid or cs.canTimeout):
    return Tile("CAN", "Timeout" if cs.canTimeout else "Invalid", Severity.BAD)
  if panda is not None:
    states = (panda.canState0, panda.canState1, panda.canState2)
    if any(s.busOff for s in states):
      return Tile("CAN", "Bus off", Severity.BAD)
    if any(s.errorPassive for s in states):
      return Tile("CAN", "Error passive", Severity.BAD)
    if any(s.errorWarning for s in states):
      return Tile("CAN", "Warning", Severity.WARN)
  return Tile("CAN", "OK", Severity.OK)


def _panda_tile(panda) -> Tile:
  if panda is None:
    return Tile("Panda", "No data", Severity.DIM)
  if panda.faultStatus != "none" or len(panda.faults) > 0 or panda.heartbeatLost:
    return Tile("Panda", "Fault", Severity.BAD)
  if str(panda.harnessStatus) not in ("normal", "Normal"):
    return Tile("Panda", "Harness", Severity.WARN)
  return Tile("Panda", "OK", Severity.OK)


def _radar_errors(radar_state) -> tuple[str, Severity]:
  if radar_state is None:
    return "No data", Severity.DIM
  errors = radar_state.radarErrors
  names = []
  severity = Severity.OK
  for attr, label in (("canError", "CAN error"), ("radarFault", "radar fault"),
                      ("wrongConfig", "wrong config"), ("radarUnavailableTemporary", "temporarily unavailable")):
    if getattr(errors, attr, False):
      names.append(label)
      if attr == "radarUnavailableTemporary":
        if severity != Severity.BAD:
          severity = Severity.WARN
      else:
        severity = Severity.BAD
  if not names:
    return "None", Severity.OK
  return ", ".join(names), severity


def _radar_tile(CP, radar_state) -> Tile:
  if CP is None:
    return Tile("Radar", "No data", Severity.DIM)
  if CP.radarUnavailable:
    return Tile("Radar", "Unavailable", Severity.WARN)
  _, severity = _radar_errors(radar_state)
  if radar_state is None:
    return Tile("Radar", "No data", Severity.DIM)
  if severity == Severity.BAD:
    return Tile("Radar", "Error", Severity.BAD)
  if severity == Severity.WARN:
    return Tile("Radar", "Warning", Severity.WARN)
  return Tile("Radar", "OK", Severity.OK)


def _select_gps(src: _Sources):
  for service in ("gpsLocationExternal", "gpsLocation"):
    if src.valid(service):
      gps = src.msg(service)
      if gps is not None:
        return gps
  return None


def _gps_tile(gps) -> Tile:
  if gps is None:
    return Tile("GPS", "No data", Severity.DIM)
  if gps.hasFix:
    return Tile("GPS", "Fix", Severity.OK)
  return Tile("GPS", "No fix", Severity.WARN)


def _openpilot_tile(ss) -> Tile:
  if ss is None:
    return Tile("openpilot", "No data", Severity.DIM)
  state = str(ss.state)
  if state == "enabled":
    return Tile("openpilot", "Enabled", Severity.OK)
  if state == "softDisabling":
    return Tile("openpilot", "Soft disable", Severity.WARN)
  if state == "overriding":
    return Tile("openpilot", "Override", Severity.WARN)
  if state == "preEnabled":
    return Tile("openpilot", humanize_enum(state), Severity.WARN)
  return Tile("openpilot", humanize_enum(state), Severity.INFO)


def _thermal_text(status: str) -> str:
  if status == "ok":
    return "OK"
  if status == "warmDEPRECATED":
    return "Warm"
  return humanize_enum(status)


def _thermal_severity(status: str) -> Severity:
  if status == "ok":
    return Severity.OK
  if status in ("overheated", "critical"):
    return Severity.BAD
  return Severity.WARN


def _thermal_tile(device_state) -> Tile:
  if device_state is None:
    return Tile("Thermal", "No data", Severity.DIM)
  status = str(device_state.thermalStatus)
  return Tile("Thermal", _thermal_text(status), _thermal_severity(status))


def _vehicle_rows(src: _Sources) -> list[Row]:
  CP, CP_SP = src.CP, src.CP_SP
  rows: list[Row] = []
  if CP is None:
    rows.append(Row("Vehicle", "No data", Severity.DIM))
  else:
    platform = f"{CP.carFingerprint}{' (fuzzy)' if CP.fuzzyFingerprint else ''}"
    rows.append(Row("Platform", platform))
    rows.append(Row("Brand", CP.brand))
    if CP.notCar:
      mode = "Not a car"
    elif CP.passive:
      mode = "Passive"
    elif CP.dashcamOnly:
      mode = "Dashcam only"
    else:
      mode = "Openpilot control"
    rows.append(Row("Mode", mode))
    longitudinal = "openpilot" if CP.openpilotLongitudinalControl else "Stock"
    if CP.alphaLongitudinalAvailable:
      longitudinal += " (alpha available)"
    rows.append(Row("Longitudinal", longitudinal))
    rows.append(Row("Steering type", humanize_enum(CP.steerControlType)))

  if CP_SP is None:
    rows.append(Row("Lateral model", "No data", Severity.DIM))
  else:
    nnlc = CP_SP.neuralNetworkLateralControl
    name = nnlc.model.name
    if name and name.upper() != "MOCK":
      rows.append(Row("Lateral model", f"{name}{' (fuzzy)' if nnlc.fuzzyFingerprint else ''}", Severity.OK))
    else:
      rows.append(Row("Lateral model", "None", Severity.DIM))

  cs = src.msg("carState")
  if cs is None:
    rows.append(Row("Car state", "No data", Severity.DIM))
    return rows

  rows.append(Row("Gear", humanize_enum(cs.gearShifter)))
  rows.append(Row("Speed", _speed_value(float(cs.vEgo), src.is_metric)))
  if cs.accFaulted:
    rows.append(Row("Cruise", "ACC fault", Severity.BAD))
  else:
    cruise = cs.cruiseState
    state = "Active" if cruise.enabled else ("Ready" if cruise.available else "Off")
    if cruise.enabled or cruise.speed > 0:
      state += f", set {_speed_value(float(cruise.speed), src.is_metric)}"
    if cruise.nonAdaptive:
      state += " (non-adaptive)"
    rows.append(Row("Cruise", state, Severity.OK if cruise.enabled else Severity.INFO))
  steer = f"{float(cs.steeringAngleDeg):+.1f}°"
  if cs.steeringPressed:
    steer += " (pressed)"
  rows.append(Row("Steering", steer))
  if cs.steerFaultPermanent:
    rows.append(Row("Steering fault", "Permanent", Severity.BAD))
  elif cs.steerFaultTemporary:
    rows.append(Row("Steering fault", "Temporary", Severity.WARN))
  else:
    rows.append(Row("Steering fault", "None", Severity.OK))

  if cs.gasPressed:
    pedals = "Gas"
  elif cs.brakePressed:
    pedals = "Brake"
  else:
    pedals = "None"
  rows.append(Row("Pedals", pedals))
  rows.append(Row("Standstill", _yes_no(cs.standstill)))
  rows.append(Row("Doors", "Open" if cs.doorOpen else "Closed", Severity.WARN if cs.doorOpen else Severity.OK))
  rows.append(Row("Seatbelt", "Unlatched" if cs.seatbeltUnlatched else "Latched", Severity.WARN if cs.seatbeltUnlatched else Severity.OK))
  if cs.leftBlinker:
    blinker = "Left"
  elif cs.rightBlinker:
    blinker = "Right"
  else:
    blinker = "Off"
  rows.append(Row("Blinkers", blinker))
  return rows


def _can_panda_rows(src: _Sources) -> list[Row]:
  rows: list[Row] = []
  cs = src.msg("carState")
  if cs is None:
    rows.append(Row("Car CAN", "No data", Severity.DIM))
  else:
    if cs.canTimeout:
      rows.append(Row("Car CAN", "Bus timeout", Severity.BAD))
    elif not cs.canValid:
      rows.append(Row("Car CAN", "Invalid", Severity.BAD))
    else:
      rows.append(Row("Car CAN", "OK", Severity.OK))
    cycles = int(cs.canErrorCounter)
    rows.append(Row("No-frame cycles", str(cycles), Severity.OK if cycles == 0 else Severity.WARN))

  panda_states = src.msg("pandaStates")
  panda = panda_states[0] if panda_states else None
  if panda is None:
    rows.append(Row("Panda", "No data", Severity.DIM))
    return rows

  for index, state in enumerate((panda.canState0, panda.canState1, panda.canState2)):
    value, severity = _bus_status(state)
    rows.append(Row(f"CAN bus {index}", value, severity))
  safety = humanize_enum(panda.safetyModel)
  if int(panda.safetyParam) != 0:
    safety += f" (param {int(panda.safetyParam)})"
  rows.append(Row("Safety model", safety))
  rows.append(Row("Controls allowed", _yes_no(panda.controlsAllowed), Severity.OK if panda.controlsAllowed else Severity.DIM))
  harness = humanize_enum(panda.harnessStatus)
  harness_ok = str(panda.harnessStatus) in ("normal", "Normal")
  rows.append(Row("Harness", harness, Severity.OK if harness_ok else Severity.WARN))
  ignition = [name for name, on in (("Line", panda.ignitionLine), ("CAN", panda.ignitionCan)) if on]
  rows.append(Row("Ignition", ", ".join(ignition) if ignition else "Off", Severity.OK if ignition else Severity.DIM))
  voltage_v = float(panda.voltage) / 1000.
  current_a = float(panda.current) / 1000.
  rows.append(Row("Panda power", f"{voltage_v:.1f} V, {current_a:.2f} A", Severity.WARN if voltage_v < 11. else Severity.INFO))
  faults = [humanize_enum(fault) for fault in panda.faults]
  if panda.heartbeatLost:
    faults.insert(0, "Heartbeat lost")
  if panda.faultStatus != "none":
    faults.insert(0, humanize_enum(panda.faultStatus))
  rows.append(Row("Panda faults", ", ".join(faults) if faults else "None", Severity.BAD if faults else Severity.OK))
  safety_problems = []
  if int(panda.safetyRxInvalid) > 0:
    safety_problems.append(f"RX invalid {int(panda.safetyRxInvalid)}")
  if int(panda.safetyTxBlocked) > 0:
    safety_problems.append(f"TX blocked {int(panda.safetyTxBlocked)}")
  if panda.safetyRxChecksInvalid:
    safety_problems.append("RX checks invalid")
  rows.append(Row("Safety errors", ", ".join(safety_problems) if safety_problems else "None",
                  Severity.WARN if safety_problems else Severity.OK))
  return rows


def _radar_rows(src: _Sources, radar_state) -> list[Row]:
  rows: list[Row] = []
  if src.CP is None:
    rows.append(Row("Radar config", "No data", Severity.DIM))
  else:
    configured = not src.CP.radarUnavailable
    rows.append(Row("Radar config", "Configured" if configured else "Unavailable",
                    Severity.OK if configured else Severity.WARN))

  tracks = src.msg("radarTracks")
  if tracks is None:
    rows.append(Row("Radar data", "No data", Severity.DIM))
  else:
    points = len(tracks.points)
    plural = "s" if points != 1 else ""
    if src.valid("radarTracks"):
      rows.append(Row("Radar data", f"{points} object{plural}", Severity.OK if points else Severity.INFO))
    else:
      rows.append(Row("Radar data", f"{points} object{plural} (invalid)", Severity.WARN))

  errors_text, errors_severity = _radar_errors(radar_state)
  rows.append(Row("Radar errors", errors_text, errors_severity))

  lead = radar_state.leadOne if radar_state is not None else None
  if lead is not None and lead.present:
    source = "Radar" if lead.radar else "Vision"
    rows.append(Row("Lead vehicle", f"{source}, {lead.dRel:.1f} m, {lead.vRel:+.1f} m/s", Severity.INFO))
  else:
    rows.append(Row("Lead vehicle", "None", Severity.INFO))
  return rows


def _openpilot_rows(src: _Sources) -> list[Row]:
  rows: list[Row] = []
  ss = src.msg("selfdriveState")
  if ss is None:
    rows.append(Row("State", "No data", Severity.DIM))
  else:
    state = str(ss.state)
    if state == "enabled":
      severity = Severity.OK
    elif state in ("softDisabling", "overriding", "preEnabled"):
      severity = Severity.WARN
    else:
      severity = Severity.INFO
    value = humanize_enum(state)
    if not ss.enabled and ss.engageable:
      value += " (ready)"
    rows.append(Row("State", value, severity))

  ss_sp = src.msg("selfdriveStateSP")
  if ss_sp is None:
    rows.append(Row("MADS", "No data", Severity.DIM))
  else:
    mads = ss_sp.mads
    if mads.active:
      rows.append(Row("MADS", "Active", Severity.OK))
    elif mads.enabled:
      rows.append(Row("MADS", "Enabled", Severity.INFO))
    else:
      rows.append(Row("MADS", humanize_enum(mads.state), Severity.DIM))

  cc = src.msg("carControl")
  if cc is None:
    rows.append(Row("Lateral / Longitudinal", "No data", Severity.DIM))
  else:
    rows.append(Row("Lateral / Longitudinal", f"{_yes_no(cc.latActive, 'Active', 'Off')} / {_yes_no(cc.longActive, 'Active', 'Off')}"))
    rows.append(Row("Cruise override", _yes_no(cc.cruiseControl.override)))
    rows.append(Row("Long control", humanize_enum(cc.actuators.longControlState)))
    torque_pct = float(cc.actuators.torque) * 100.
    rows.append(Row("Commanded", f"{float(cc.actuators.accel):.1f} m/s², {torque_pct:.0f} %"))

  if ss is None:
    rows.append(Row("Alert", "No data", Severity.DIM))
  else:
    alert = ss.alertText1
    if ss.alertText2:
      alert = f"{alert} {ss.alertText2}" if alert else ss.alertText2
    if alert:
      rows.append(Row("Alert", alert.strip(), Severity.WARN))
    else:
      rows.append(Row("Alert", "None", Severity.OK))

  events = src.msg("onroadEvents")
  if events is None:
    rows.append(Row("Events", "No data", Severity.DIM))
  else:
    names = [humanize_enum(event.name) for event in events]
    rows.append(Row("Events", ", ".join(names) if names else "None", Severity.WARN if names else Severity.OK))
  return rows


def _blind_spot_rows(cs, cs_sp) -> list[Row]:
  if cs is None:
    rows = [Row("Left", "No data", Severity.DIM), Row("Right", "No data", Severity.DIM)]
  else:
    rows = [Row("Left", "Detected" if cs.leftBlindspot else "Clear", Severity.BAD if cs.leftBlindspot else Severity.OK),
            Row("Right", "Detected" if cs.rightBlindspot else "Clear", Severity.BAD if cs.rightBlindspot else Severity.OK)]
  if cs_sp is None:
    rows += [Row("DAS left", "n/a", Severity.DIM), Row("DAS right", "n/a", Severity.DIM)]
  else:
    for side, attr in (("left", "dasBlindSpotRearLeft"), ("right", "dasBlindSpotRearRight")):
      level = int(getattr(cs_sp, attr))
      rows.append(Row(f"DAS {side}", das_blind_spot_text(level), das_blind_spot_severity(level)))
  return rows


def _calibration_rows(src: _Sources) -> list[Row]:
  rows: list[Row] = []
  params = src.msg("vehicleParameters")
  if params is None:
    rows.append(Row("Steer ratio", "No data", Severity.DIM))
    rows.append(Row("Steering offset", "No data", Severity.DIM))
  else:
    if params.steerRatioValid:
      rows.append(Row("Steer ratio", f"{float(params.steerRatio):.2f}", Severity.OK))
    else:
      rows.append(Row("Steer ratio", "Calibrating", Severity.WARN))
    if params.angleOffsetValid:
      rows.append(Row("Steering offset", f"{float(params.angleOffsetDeg):+.2f}°", Severity.OK))
    else:
      rows.append(Row("Steering offset", "Calibrating", Severity.WARN))

  delay = src.msg("lateralDelay")
  if delay is None:
    rows.append(Row("Lateral delay", "No data", Severity.DIM))
  elif str(delay.status) == "estimated":
    rows.append(Row("Lateral delay", f"{float(delay.lateralDelay) * 1000.:.0f} ms", Severity.OK))
  elif str(delay.status) == "invalid":
    rows.append(Row("Lateral delay", "Invalid", Severity.WARN))
  else:
    rows.append(Row("Lateral delay", f"Calibrating {int(delay.calPerc)} %", Severity.WARN))

  torque = src.msg("lateralTorqueParameters")
  if torque is None:
    rows.append(Row("Torque calibration", "No data", Severity.DIM))
  elif torque.valid:
    rows.append(Row("Torque calibration", f"Valid, factor {float(torque.latAccelFactorFiltered):.3f}", Severity.OK))
  else:
    rows.append(Row("Torque calibration", f"Calibrating {int(torque.calPerc)} %", Severity.WARN))
  return rows


def _gps_rows(src: _Sources, gps) -> list[Row]:
  if gps is None:
    return [Row("Fix", "No data", Severity.DIM), Row("Accuracy", "No data", Severity.DIM)]
  if gps.hasFix:
    sats = int(gps.satelliteCount)
    fix = f"3D fix, {sats} sats" if sats > 0 else "3D fix"
    accuracy = _float_text(gps.horizontalAccuracy, "{:.1f}", "m")
    return [Row("Fix", fix, Severity.OK), Row("Accuracy", accuracy)]
  return [Row("Fix", "No fix", Severity.WARN), Row("Accuracy", "-")]


def _device_rows(device_state) -> list[Row]:
  if device_state is None:
    return [Row("Device", "No data", Severity.DIM)]
  thermal = str(device_state.thermalStatus)
  free = float(device_state.freeSpacePercent)
  cpu = list(device_state.cpuUsagePercent)
  cpu_text = f"{max(cpu)} %" if cpu else "No data"
  return [
    Row("Thermal", _thermal_text(thermal), _thermal_severity(thermal)),
    Row("Max temperature", _float_text(device_state.maxTempC, "{:.0f}", "°C")),
    Row("Free space", f"{free:.0f} %", Severity.WARN if free < 10. else Severity.INFO),
    Row("Memory", f"{int(device_state.memoryUsagePercent)} %"),
    Row("CPU", cpu_text),
    Row("Power draw", _float_text(device_state.powerDrawW, "{:.1f}", "W")),
  ]


def _body_rows(src: _Sources) -> list[Row]:
  cs_sp = src.msg("carStateSP")
  body = cs_sp.body if cs_sp is not None else None
  if body is None or not body.valid:
    return [Row("Body", "No data", Severity.DIM)]
  rows = [
    Row("Cabin temperature", _float_text(body.cabinTemp, "{:.1f}", "°C")),
    Row("Outside temperature", _float_text(body.outsideTemp, "{:.1f}", "°C")),
    Row("Accel pedal", _float_text(body.accelPedal * 100., "{:.0f}", "%")),
    Row("Brake stroke", _float_text(body.brakeStroke, "{:.0f}", "mm")),
    Row("Motor torque", _float_text(body.motorTorque, "{:.0f}", "Nm")),
    Row("Motor rpm", _float_text(body.motorRpm, "{:.0f}", "")),
  ]
  if body.configValid:
    config = ["AWD" if body.dualMotor else "RWD"]
    if body.airSuspension:
      config.append("Air suspension")
    if body.rightHandDrive:
      config.append("RHD")
    if body.country:
      config.append(body.country)
    rows.append(Row("Config", ", ".join(config), Severity.OK))
  else:
    rows.append(Row("Config", "No data", Severity.DIM))
  return rows


def _unreliable_rows(src: _Sources) -> list[Row]:
  cs = src.msg("carState")
  if cs is None:
    return [Row("Car state", "No data", Severity.DIM)]
  factor = MPS_TO_KPH if src.is_metric else MPS_TO_MPH
  unit = "km/h" if src.is_metric else "mph"
  ws = cs.wheelSpeeds
  wheels_text = (f"FL {ws.fl * factor:.1f}, FR {ws.fr * factor:.1f}, RL {ws.rl * factor:.1f}, RR {ws.rr * factor:.1f} {unit}")
  return [
    Row("Wheel speeds", wheels_text, Severity.DIM),
    Row("Fuel gauge", _float_text(cs.fuelGauge * 100., "{:.0f}", "%"), Severity.DIM),
    Row("Charging", _yes_no(cs.charging), Severity.DIM),
    Row("Parking brake", _yes_no(cs.parkingBrake, "Engaged", "Off"), Severity.DIM),
    Row("ESP disabled", _yes_no(cs.espDisabled), Severity.DIM),
    Row("Stock AEB", _yes_no(cs.stockAeb, "On", "Off"), Severity.DIM),
    Row("Stock FCW", _yes_no(cs.stockFcw, "On", "Off"), Severity.DIM),
    Row("Stock LKAS", _yes_no(cs.stockLkas, "On", "Off"), Severity.DIM),
  ]


def collect_vehicle_status(sm, CP, CP_SP, is_metric: bool) -> VehicleStatus:
  src = _Sources(sm, CP, CP_SP, is_metric)
  cs = src.msg("carState")
  cs_sp = src.msg("carStateSP")
  ss = src.msg("selfdriveState")
  radar_state = src.msg("radarState")
  device_state = src.msg("deviceState")
  gps = _select_gps(src)
  panda_states = src.msg("pandaStates")
  panda = panda_states[0] if panda_states else None

  tiles = [
    _can_tile(cs, panda),
    _panda_tile(panda),
    _radar_tile(CP, radar_state),
    _gps_tile(gps),
    _openpilot_tile(ss),
    _thermal_tile(device_state),
  ]

  body = cs_sp.body if cs_sp is not None else None
  park = ParkSensors()
  if body is not None and body.valid:
    park = ParkSensors(tuple(int(cm) for cm in body.parkSensorsFront), tuple(int(cm) for cm in body.parkSensorsRear))

  blind = BlindSpot(openpilot_available=cs is not None,
                    left=bool(cs.leftBlindspot) if cs is not None else False,
                    right=bool(cs.rightBlindspot) if cs is not None else False)
  if cs_sp is not None:
    das_left = int(cs_sp.dasBlindSpotRearLeft)
    das_right = int(cs_sp.dasBlindSpotRearRight)
    if das_left != DAS_BLIND_SPOT_SNA or das_right != DAS_BLIND_SPOT_SNA:
      blind = BlindSpot(blind.openpilot_available, blind.left, blind.right, True, das_left, das_right)

  sections = [
    Section("Vehicle", _vehicle_rows(src)),
    Section("CAN and panda", _can_panda_rows(src)),
    Section("Radar", _radar_rows(src, radar_state)),
    Section("Openpilot", _openpilot_rows(src)),
    Section("Blind spot", _blind_spot_rows(cs, cs_sp)),
    Section("Calibration", _calibration_rows(src)),
    Section("GPS", _gps_rows(src, gps)),
    Section("Device", _device_rows(device_state)),
    Section("Body (Tesla HW1)", _body_rows(src)),
    Section("Unreliable", _unreliable_rows(src),
            note="The car may not report these values; false or 0 can also mean not supported.", dimmed=True),
  ]
  return VehicleStatus(tiles, sections, park, blind)
