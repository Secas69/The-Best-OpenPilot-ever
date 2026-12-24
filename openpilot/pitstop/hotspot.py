"""The device's own hotspot, networkd's hotspot, managed like the device UI does in wifi_manager.py.

wlan0 is a single radio: while the hotspot is on, the device is off its saved Wi-Fi, so a change that brings the
hotspot up or down runs after the response has left (in_background).
"""
import ipaddress
import json
import logging
import socket
import subprocess
import threading
import time

from openpilot.common.params import Params
from openpilot.system import networkd

from .constants import DEFAULT_GATEWAY, HOTSPOT_IP, HOTSPOT_SUBNET

logger = logging.getLogger("pitstop")

MIN_PASSWORD_LENGTH = 8  # WPA2's minimum, the device UI's MIN_PASSWORD_LENGTH
GATEWAY_KEY = "HotspotGateway"  # the last gateway set from PitStop
FACTORY_GATEWAY = "192.168.43.1"  # what comma's software gives the hotspot, still on older installs


def tethering_ssid() -> str:
  ssid = "weedle"
  dongle_id = Params().get("DongleId")
  if isinstance(dongle_id, bytes):
    dongle_id = dongle_id.decode("utf-8", "replace")
  if isinstance(dongle_id, str) and dongle_id:
    ssid += "-" + dongle_id[:4]
  return ssid


def request_networkd(*request, timeout: float = 2.) -> dict:
  """Send one request to networkd's socket and wait until it has been handled (the state's seen counter advanced)"""
  sock = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
  try:
    sock.settimeout(timeout)
    sock.connect(str(networkd.SOCKET))
    sock.send(json.dumps(request).encode())
    while True:
      try:
        data = sock.recv(1 << 20)
      except TimeoutError:
        raise OSError("networkd did not answer") from None
      if not data:
        raise OSError("networkd closed the connection")
      try:
        state = json.loads(data)
      except ValueError:
        continue
      if isinstance(state, dict) and state.get("seen", 0) >= 1:
        return state
  finally:
    sock.close()


def networkd_state(timeout: float = 2.) -> dict | None:
  """The latest state networkd sends on its socket, None when it isn't running"""
  if not networkd.SOCKET.exists():
    return None
  sock = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
  try:
    sock.settimeout(timeout)
    sock.connect(str(networkd.SOCKET))
    data = sock.recv(1 << 20)
    return json.loads(data) if data else None
  except (OSError, ValueError):
    return None
  finally:
    sock.close()


def _state() -> dict:
  state = networkd_state()
  if state is None:
    raise OSError("networkd is not running")
  return state


def hotspot_address() -> tuple[str, str]:
  """The hotspot's gateway IP and subnet from networkd, the constants when it can't say."""
  state = networkd_state()
  ip = state.get("hotspot_ip") if state else None
  if not isinstance(ip, str):
    ip = HOTSPOT_IP
  try:
    return ip, str(ipaddress.IPv4Interface(f"{ip}/24").network)
  except ValueError:
    return HOTSPOT_IP, HOTSPOT_SUBNET


def connection_gateway() -> str | None:
  """The gateway the hotspot keyfile asks for, None when there is no hotspot keyfile or no address."""
  for _, cp in networkd.read_keyfiles():
    if cp is not None and networkd.is_hotspot(cp):
      try:
        return str(ipaddress.IPv4Interface(cp["ipv4"]["address1"]).ip)
      except (KeyError, ValueError):
        return None
  return None


def hotspot_active() -> bool:
  return bool(_state().get("hotspot"))


def hotspot_clients() -> int:
  # the dnsmasq lease file is root only and there's no iw, so neighbors on wlan0 it has heard from
  try:
    out = subprocess.run(["ip", "neigh", "show", "dev", "wlan0"], capture_output=True, text=True, timeout=3).stdout
  except (OSError, subprocess.SubprocessError):
    return 0
  return sum(1 for line in out.splitlines() if line.split() and line.split()[-1] in ("REACHABLE", "STALE", "DELAY", "PROBE"))


def get_hotspot() -> dict:
  state = _state()
  active = bool(state.get("hotspot"))
  ssid = state.get("ssid") if active else None
  if not isinstance(ssid, str) or not ssid:
    ssid = tethering_ssid()
  ip = state.get("hotspot_ip", HOTSPOT_IP)
  if not isinstance(ip, str) or not ip:
    ip = HOTSPOT_IP
  try:
    subnet = str(ipaddress.IPv4Interface(f"{ip}/24").network)
  except ValueError:
    ip, subnet = HOTSPOT_IP, HOTSPOT_SUBNET
  password = state.get("hotspot_password") or networkd.DEFAULT_HOTSPOT_PASSWORD
  return {
    "exists": True,
    "active": active,
    "ssid": ssid,
    "password": password,
    "gateway": ip,
    "subnet": subnet,
    "default_gateway": DEFAULT_GATEWAY,
    "clients": hotspot_clients() if active else 0,
  }


def set_hotspot_active(active: bool) -> None:
  if active != hotspot_active():
    request_networkd("hotspot", active, tethering_ssid(), True)
    logger.info(f"[HOTSPOT] turned {'on' if active else 'off'}")


def set_hotspot_password(password: str) -> None:
  if len(password) < MIN_PASSWORD_LENGTH or len(password) > 63 or not password.isascii() or not password.isprintable():
    raise ValueError(f"password must be {MIN_PASSWORD_LENGTH} to 63 printable ASCII characters")
  request_networkd("hotspot_password", tethering_ssid(), password)
  logger.info("[HOTSPOT] password changed")


def other_networks(own_subnet: str) -> list[ipaddress.IPv4Network]:
  """Subnets on the device's other links (home Wi-Fi, LTE), which the hotspot's /24 must not overlap."""
  out = subprocess.run(["ip", "-4", "-o", "addr", "show"], capture_output=True, text=True, timeout=3).stdout
  nets = []
  for line in out.splitlines():
    parts = line.split()
    if len(parts) >= 4 and parts[2] == "inet" and parts[1] != "lo":
      net = ipaddress.IPv4Interface(parts[3]).network
      if str(net) != own_subnet:
        nets.append(net)
  return nets


def check_gateway(ip: str, taken: list[ipaddress.IPv4Network]) -> ipaddress.IPv4Interface:
  try:
    addr = ipaddress.IPv4Address(ip)
  except ValueError:
    raise ValueError("gateway must be an IPv4 address like 192.168.43.1") from None
  iface = ipaddress.IPv4Interface(f"{addr}/24")
  # any ordinary unicast address, public ones too: some setups want the hotspot on a routable range
  if addr.is_loopback or addr.is_multicast or addr.is_link_local or addr.is_reserved or addr.is_unspecified \
     or addr in ipaddress.IPv4Network("0.0.0.0/8"):
    raise ValueError("gateway must be an ordinary unicast address (not 0.x, 127.x, 169.254.x, multicast or 240.x and up)")
  if addr in (iface.network.network_address, iface.network.broadcast_address):
    raise ValueError("gateway can't end in .0 or .255")
  for net in taken:
    if iface.network.overlaps(net):
      raise ValueError(f"{iface.network} overlaps {net}, which the device already uses")
  return iface


def set_hotspot_gateway(ip: str) -> ipaddress.IPv4Interface:
  _, subnet = hotspot_address()
  iface = check_gateway(ip, other_networks(subnet))
  # networkd writes the gateway into the hotspot keyfile and restarts a running hotspot on the new address
  request_networkd("hotspot_gateway", str(iface.ip), tethering_ssid())
  logger.info(f"[HOTSPOT] gateway set to {iface.ip}")
  return iface


def wanted_gateway(params, current: str | None) -> str:
  """The last gateway set from PitStop; else the keyfile's own if someone chose it; else the default."""
  saved = params.get(GATEWAY_KEY)
  if saved:
    return saved
  if current is not None and current != FACTORY_GATEWAY:
    params.put(GATEWAY_KEY, current)  # set before PitStop kept a record of it: keep it
    return current
  return DEFAULT_GATEWAY


def restore_hotspot_gateway(params) -> None:
  """At startup: put the hotspot on the last gateway set, or the default, so an old install loses comma's factory one."""
  current = connection_gateway()
  if current is None:
    # no hotspot keyfile yet: the device UI creates it, so write a gateway saved from PitStop (or restored from a
    # backup) into a keyfile now instead of leaving it to the default
    saved = params.get(GATEWAY_KEY)
    if saved:
      try:
        set_hotspot_gateway(saved)
      except (OSError, subprocess.SubprocessError, ValueError) as e:
        logger.warning(f"[HOTSPOT] couldn't set the saved gateway {saved}: {e}")
    return
  for want in dict.fromkeys((wanted_gateway(params, current), DEFAULT_GATEWAY)):  # the default if the saved one can't be used now
    if want == current:
      return
    try:
      set_hotspot_gateway(want)
      break
    except (OSError, subprocess.SubprocessError, ValueError) as e:
      logger.warning(f"[HOTSPOT] couldn't move the gateway from {current} to {want}: {e}")
  else:
    return
  logger.info(f"[HOTSPOT] gateway moved from {current} to {want} at startup")


def in_background(fn, *args) -> None:
  """Run a change that drops the Wi-Fi after the response has left, so the page still gets its answer."""
  def run():
    time.sleep(0.5)
    try:
      fn(*args)
    except (OSError, subprocess.SubprocessError, ValueError) as e:
      logger.warning(f"[HOTSPOT] {fn.__name__} failed: {e}")
  threading.Thread(target=run, daemon=True).start()
