import asyncio
import json
import ipaddress
import types
import unittest
from typing import Any, cast
from unittest import mock

from aiohttp import web

from openpilot.pitstop import extra_settings, handlers, hotspot
from openpilot.pitstop.handlers import HandlerMixin
from openpilot.pitstop.hotspot import check_gateway, get_hotspot, set_hotspot_gateway, set_hotspot_password

HOME = [ipaddress.IPv4Network("192.168.1.0/24")]


def fake_state(active=True, ip="192.168.43.1", **kw):
  state = {"hotspot": active, "ssid": "weedle-abcd", "hotspot_password": "pass:word\\1", "hotspot_ip": ip,
           "connected": True, "metered": 0}
  state.update(kw)
  return state


class TestGetHotspot(unittest.TestCase):
  def get(self, state=None):
    with mock.patch.object(hotspot, "networkd_state", return_value=fake_state() if state is None else state), \
         mock.patch.object(hotspot, "tethering_ssid", return_value="weedle-abcd"), \
         mock.patch.object(hotspot, "hotspot_clients", return_value=2):
      return get_hotspot()

  def test_active(self):
    hs = self.get()
    self.assertEqual((True, True, "weedle-abcd", "pass:word\\1"), (hs["exists"], hs["active"], hs["ssid"], hs["password"]))
    self.assertEqual(("192.168.43.1", "192.168.43.0/24", 2), (hs["gateway"], hs["subnet"], hs["clients"]))

  def test_inactive_has_no_clients(self):
    hs = self.get(fake_state(active=False, ssid="HomeWifi", ip="10.9.8.1"))
    self.assertFalse(hs["active"])
    self.assertEqual((0, "10.9.8.1", "weedle-abcd"), (hs["clients"], hs["gateway"], hs["ssid"]))

  def test_no_networkd(self):
    with mock.patch.object(hotspot, "networkd_state", return_value=None):
      with self.assertRaises(OSError):
        get_hotspot()

  def test_no_address_falls_back_to_the_default(self):
    state = fake_state(active=False)
    del state["hotspot_ip"]
    self.assertEqual("100.100.0.1", self.get(state)["gateway"])


class TestPassword(unittest.TestCase):
  def test_rejects_bad_passwords(self):
    for pw in ("short", "x" * 64, "pässwörd1", "tab\there1"):
      with self.assertRaises(ValueError, msg=pw):
        set_hotspot_password(pw)

  def test_sets_it_as_one_argument(self):
    calls = []
    with mock.patch.object(hotspot, "request_networkd", lambda *args: calls.append(args)), \
         mock.patch.object(hotspot, "tethering_ssid", return_value="weedle-abcd"):
      set_hotspot_password("a b;$(rm)c")
    self.assertEqual(("hotspot_password", "weedle-abcd", "a b;$(rm)c"), calls[-1])


class TestGateway(unittest.TestCase):
  def test_accepts_private_host_addresses(self):
    self.assertEqual("10.0.5.0/24", str(check_gateway("10.0.5.1", HOME).network))
    self.assertEqual("172.31.0.0/24", str(check_gateway("172.31.0.254", HOME).network))

  def test_default_is_valid(self):
    self.assertEqual("100.100.0.0/24", str(check_gateway(hotspot.DEFAULT_GATEWAY, HOME).network))
    self.assertEqual("100.100.0.1", hotspot.HOTSPOT_IP)

  def test_accepts_public_addresses(self):
    for ip in ("8.8.8.8", "100.64.0.1", "172.32.0.1", "44.10.20.1"):
      self.assertEqual(ip, str(check_gateway(ip, HOME).ip))

  def test_rejects(self):
    for ip in ("127.0.0.1", "169.254.1.1", "224.0.0.1", "240.0.0.1", "0.1.2.3", "192.168.43.0", "192.168.43.255", "192.168.1.200",
               "junk", "", "192.168.43.1/24"):
      with self.assertRaises(ValueError, msg=ip):
        check_gateway(ip, HOME)

  def test_sets_the_address(self):
    calls = []
    with mock.patch.object(hotspot, "request_networkd", lambda *args: calls.append(args)), \
         mock.patch.object(hotspot, "hotspot_address", return_value=("100.100.0.1", "100.100.0.0/24")), \
         mock.patch.object(hotspot, "tethering_ssid", return_value="weedle-abcd"), \
         mock.patch.object(hotspot, "other_networks", return_value=HOME):
      iface = set_hotspot_gateway("192.168.44.1")
    self.assertEqual("192.168.44.0/24", str(iface.network))
    self.assertEqual(("hotspot_gateway", "192.168.44.1", "weedle-abcd"), calls[-1])

  def test_other_networks_skips_lo_and_its_own(self):
    out = "\n".join((
      "1: lo    inet 127.0.0.1/8 scope host lo",
      "12: wlan0    inet 192.168.43.1/24 brd 192.168.43.255 scope global wlan0",
      "14: wwan0    inet 10.64.1.7/30 scope global wwan0",
    ))
    with mock.patch.object(hotspot.subprocess, "run", return_value=mock.Mock(stdout=out)):
      self.assertEqual([ipaddress.IPv4Network("10.64.1.4/30")], hotspot.other_networks("192.168.43.0/24"))


class TestMetered(unittest.TestCase):
  def test_get(self):
    with mock.patch.object(extra_settings, "networkd_state", return_value=fake_state(active=False, ssid="HomeWifi", metered=1)):
      self.assertEqual({"wifi": "HomeWifi", "metered": "yes"}, extra_settings.get_wifi_metered())

  def test_no_wifi(self):
    with mock.patch.object(extra_settings, "networkd_state", return_value=fake_state(ssid="weedle-abcd")):
      self.assertEqual({"wifi": None, "metered": None}, extra_settings.get_wifi_metered())

  def test_disconnected(self):
    with mock.patch.object(extra_settings, "networkd_state", return_value=fake_state(active=False, ssid="HomeWifi", connected=False)):
      self.assertEqual({"wifi": None, "metered": None}, extra_settings.get_wifi_metered())

  def test_set(self):
    calls = []
    with mock.patch.object(extra_settings, "networkd_state", return_value=fake_state(active=False, ssid="HomeWifi")), \
         mock.patch.object(extra_settings, "request_networkd", lambda *args: calls.append(args)):
      self.assertEqual({"wifi": "HomeWifi", "metered": "no"}, extra_settings.set_wifi_metered("no"))
    self.assertEqual(("metered", "HomeWifi", 2), calls[-1])


class FakeParams:
  def __init__(self, offroad=True):
    self.values = {"IsOffroad": offroad}

  def get(self, key):
    return self.values.get(key)

  def get_bool(self, key):
    return bool(self.values.get(key))

  def put(self, key, value):
    self.values[key] = value

  def put_bool(self, key, value):
    self.values[key] = bool(value)

  def get_default_value(self, key):
    return True


class Server(HandlerMixin):
  def __init__(self, offroad=True):
    self.params = cast(Any, FakeParams(offroad))
    self._setting_gates = {}
    self._is_engaged = False


STATE = {"exists": True, "active": False, "ssid": "weedle-abcd", "password": "swagswagcomma", "gateway": "192.168.43.1"}


class TestHandler(unittest.TestCase):
  def setUp(self):
    self.mocks = {name: mock.patch.object(handlers, name).start() for name in (
      "get_hotspot", "hotspot_active", "in_background", "set_hotspot_password", "set_hotspot_gateway", "apply_hotspot_rules")}
    self.mocks["get_hotspot"].side_effect = lambda: dict(STATE)
    self.mocks["hotspot_active"].return_value = False
    self.mocks["set_hotspot_gateway"].return_value = ipaddress.IPv4Interface("192.168.44.1/24")
    self.addCleanup(mock.patch.stopall)

  def put(self, server, body):
    req = types.SimpleNamespace(method="PUT", json=mock.AsyncMock(return_value=body))
    res = asyncio.run(server.handle_hotspot(req))
    return json.loads(res.text)

  def test_turning_on_runs_after_the_reply(self):
    res = self.put(Server(), {"active": True})
    self.assertEqual("starting", res["pending"])
    self.mocks["in_background"].assert_called_once_with(handlers.set_hotspot_active, True)

  def test_not_onroad(self):
    with self.assertRaises(web.HTTPConflict):
      self.put(Server(offroad=False), {"active": True})
    self.mocks["in_background"].assert_not_called()
    self.put(Server(offroad=False), {"active": False})  # turning it off is fine

  def test_tesla_toggle_rebuilds_the_rules(self):
    server = Server()
    res = self.put(server, {"tesla_online": False})
    self.assertFalse(res["tesla_online"])
    self.assertIs(False, cast(Any, server.params).values["HotspotTeslaOnline"])
    self.mocks["apply_hotspot_rules"].assert_called_once_with(False)

  def test_gateway_change_rebuilds_the_rules_for_the_new_subnet(self):
    self.mocks["hotspot_active"].return_value = True
    self.server = Server()
    res = self.put(self.server, {"gateway": " 192.168.44.1 "})
    self.mocks["set_hotspot_gateway"].assert_called_once_with("192.168.44.1")
    self.mocks["apply_hotspot_rules"].assert_called_once_with(True, "192.168.44.1", "192.168.44.0/24")
    self.assertEqual("192.168.44.1", cast(Any, self.server.params).values["HotspotGateway"])
    self.assertEqual("restarting", res["pending"])
    # networkd restarts the running hotspot itself, no extra background restart
    self.mocks["in_background"].assert_not_called()

  def test_password_while_off_doesnt_restart(self):
    res = self.put(Server(), {"password": "longenough"})
    self.assertIsNone(res["pending"])
    self.mocks["in_background"].assert_not_called()

  def test_bad_input(self):
    for body in ({"active": "yes"}, {"password": 12345678}, {"gateway": None}, ["active"]):
      with self.assertRaises(web.HTTPBadRequest, msg=body):
        self.put(Server(), body)
    self.mocks["set_hotspot_password"].side_effect = ValueError("too short")
    with self.assertRaises(web.HTTPBadRequest):
      self.put(Server(), {"password": "x"})
    self.mocks["in_background"].assert_not_called()


class TestConnectionGateway(unittest.TestCase):
  def gateway_of(self, keyfiles):
    with mock.patch.object(hotspot.networkd, "read_keyfiles", return_value=keyfiles):
      return hotspot.connection_gateway()

  def test_reads_the_hotspot_keyfile(self):
    cp = hotspot.networkd.new_keyfile("weedle-abcd", "longenough", hotspot=True)
    cp["ipv4"]["address1"] = "192.168.43.1/24"
    self.assertEqual("192.168.43.1", self.gateway_of([("hotspot.nmconnection", cp)]))

  def test_no_hotspot_keyfile(self):
    cp = hotspot.networkd.new_keyfile("HomeWifi", "longenough")
    self.assertIsNone(self.gateway_of([("home.nmconnection", cp), ("hotspot.nmconnection", None)]))

  def test_unreadable_address(self):
    cp = hotspot.networkd.new_keyfile("weedle-abcd", "longenough", hotspot=True)
    cp["ipv4"]["address1"] = "garbage"
    self.assertIsNone(self.gateway_of([("hotspot.nmconnection", cp)]))


class TestRestoreGateway(unittest.TestCase):
  def restore(self, current, saved=None, fail=()):
    params = FakeParams()
    if saved is not None:
      params.values["HotspotGateway"] = saved
    calls = []

    def set_gateway(ip):
      calls.append(ip)
      if ip in fail:
        raise ValueError("overlaps the home Wi-Fi now")
      return ipaddress.IPv4Interface(f"{ip}/24")

    with mock.patch.object(hotspot, "connection_gateway", return_value=current), \
         mock.patch.object(hotspot, "set_hotspot_gateway", side_effect=set_gateway):
      hotspot.restore_hotspot_gateway(params)
    return calls, params.values.get("HotspotGateway")

  def test_old_install_leaves_the_factory_address(self):
    calls, saved = self.restore("192.168.43.1")
    self.assertEqual(["100.100.0.1"], calls)
    self.assertIsNone(saved)  # the default is not a choice to remember

  def test_goes_back_to_the_last_value_set(self):
    self.assertEqual(["10.0.5.1"], self.restore("192.168.43.1", saved="10.0.5.1")[0])
    self.assertEqual(["10.0.5.1"], self.restore("100.100.0.1", saved="10.0.5.1")[0])

  def test_keeps_a_gateway_chosen_before_it_was_saved(self):
    calls, saved = self.restore("172.20.0.1")
    self.assertEqual([], calls)
    self.assertEqual("172.20.0.1", saved)

  def test_nothing_to_do(self):
    self.assertEqual([], self.restore("100.100.0.1")[0])
    self.assertEqual([], self.restore("10.0.5.1", saved="10.0.5.1")[0])
    self.assertEqual([], self.restore(None)[0])  # no hotspot yet: the device UI makes it

  def test_no_hotspot_yet_keeps_a_saved_gateway(self):
    calls, saved = self.restore(None, saved="10.0.5.1")
    self.assertEqual(["10.0.5.1"], calls)  # written into a keyfile, so the hotspot the device UI makes starts there
    self.assertEqual("10.0.5.1", saved)

  def test_no_hotspot_yet_unusable_saved_value_is_only_logged(self):
    calls, saved = self.restore(None, saved="192.168.1.1", fail=("192.168.1.1",))
    self.assertEqual(["192.168.1.1"], calls)  # the device UI falls back to the default
    self.assertEqual("192.168.1.1", saved)

  def test_unusable_saved_value_falls_back_to_the_default(self):
    calls, saved = self.restore("192.168.43.1", saved="192.168.1.1", fail=("192.168.1.1",))
    self.assertEqual(["192.168.1.1", "100.100.0.1"], calls)
    self.assertEqual("192.168.1.1", saved)  # still remembered for when it fits again
    calls, saved = self.restore("100.100.0.1", saved="192.168.1.1", fail=("192.168.1.1",))
    self.assertEqual(["192.168.1.1"], calls)  # the saved one fails, the default is already in use
    self.assertEqual("192.168.1.1", saved)


class TestDeviceUiAddress(unittest.TestCase):
  def test_networkd_keyfile_keeps_the_saved_gateway(self):
    # the device UI's hotspot goes through networkd: the keyfile carries the gateway set from PitStop
    from openpilot.system import networkd
    cp = networkd.new_keyfile("weedle-abcd", "longenough", hotspot=True)
    self.assertEqual("100.100.0.1/24", cp["ipv4"]["address1"])
    cp["ipv4"]["address1"] = "10.0.5.1/24"  # what networkd.do_hotspot_gateway writes
    with mock.patch.object(networkd, "read_keyfiles", return_value=[("hotspot.nmconnection", cp)]):
      self.assertEqual("10.0.5.1", networkd.hotspot_ip())
    with mock.patch.object(networkd, "read_keyfiles", return_value=[]):
      self.assertEqual("100.100.0.1", networkd.hotspot_ip())


class TestRestartInPlace(unittest.TestCase):
  def test_execs_the_manager_launcher(self):
    # the real logging.shutdown() would close cloudlog's socket for the rest of the test process
    with mock.patch.object(handlers.os, "execv") as execv, mock.patch.object(handlers.time, "sleep"), \
         mock.patch.object(handlers.logging, "shutdown") as shutdown:
      handlers.restart_in_place()
    shutdown.assert_called_once_with()
    exe, args = execv.call_args[0]
    self.assertEqual(handlers.sys.executable, exe)
    self.assertIn("launcher('openpilot.pitstop.server', 'pitstop')", args[-1])

  def test_endpoint_replies_before_restarting(self):
    with mock.patch.object(handlers.threading, "Thread") as thread:
      res = asyncio.run(Server().handle_pitstop_restart(None))
    self.assertEqual("restarting", json.loads(res.text)["status"])
    thread.assert_called_once_with(target=handlers.restart_in_place, daemon=True)
    thread.return_value.start.assert_called_once()


if __name__ == "__main__":
  unittest.main()
