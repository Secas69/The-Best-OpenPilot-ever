"""Settings PitStop shows on top of the sunnylink schema: real params that no device screen offers.

Kept here instead of in the shared settings_ui yaml, so the fork's schema stays as upstream's.
"""
import copy

from openpilot.sunnypilot.sunnylink.tools.generate_settings_schema import generate_schema

from .hotspot import networkd_state, request_networkd

EXTRA_SECTIONS = {
  "device": [
    {
      "id": "pitstop_power",
      "title": "Power",
      "items": [
        {
          "key": "DisablePowerDown",
          "widget": "toggle",
          "title": "Never Power Down",
          "description": " ".join((
            "Keep the device on when the car's 12 V battery runs low or the offroad time limit is reached.",
            "Normally it shuts itself off to protect the battery; with this on it keeps drawing power while parked,",
            "which can leave the car unable to start.",
          )),
        },
      ],
    },
    {
      "id": "pitstop_hotspot",
      "title": "Hotspot",
      "items": [
        {
          "key": "HotspotTeslaOnline",
          "widget": "toggle",
          "title": "Keep a Tesla on the Hotspot",
          "description": " ".join((
            "Answer a Tesla's internet check when it joins this device's hotspot, so it stays on the hotspot",
            "instead of switching to its own LTE, even when this device has no data.",
          )),
        },
      ],
    },
  ],
}


def pitstop_schema() -> dict:
  schema = copy.deepcopy(generate_schema())
  for panel in schema.get("panels", []):
    for extra in EXTRA_SECTIONS.get(panel.get("id"), []):
      sections = panel.setdefault("sections", [])
      if not any(s.get("id") == extra["id"] for s in sections):
        sections.append(copy.deepcopy(extra))
  return schema


# Wi-Fi metered, like the device's "network usage" control: a property of the current Wi-Fi connection in networkd,
# not a param (NetworkMetered is the measured state, written by hardwared every second)
METERED_VALUES = ("unknown", "yes", "no")
METERED_NAMES = {0: "unknown", 1: "yes", 2: "no"}
METERED_VALUES_BY_NAME = {"unknown": 0, "yes": 1, "no": 2}


def active_wifi_connection(state: dict | None = None) -> str | None:
  state = networkd_state() if state is None else state
  if state is None:
    raise OSError("networkd is not running")
  if state.get("hotspot") or not state.get("connected"):
    return None
  ssid = state.get("ssid")
  return ssid if isinstance(ssid, str) and ssid else None


def get_wifi_metered() -> dict:
  state = networkd_state()
  if state is None:
    raise OSError("networkd is not running")
  name = active_wifi_connection(state)
  if name is None:
    return {"wifi": None, "metered": None}
  return {"wifi": name, "metered": METERED_NAMES.get(state.get("metered", 0), "unknown")}


def set_wifi_metered(value: str) -> dict:
  if value not in METERED_VALUES:
    raise ValueError(f"metered must be one of {', '.join(METERED_VALUES)}")
  state = networkd_state()
  if state is None:
    raise OSError("networkd is not running")
  name = active_wifi_connection(state)
  if name is None:
    raise LookupError("not connected to Wi-Fi")
  request_networkd("metered", name, METERED_VALUES_BY_NAME[value])
  return {"wifi": name, "metered": value}
