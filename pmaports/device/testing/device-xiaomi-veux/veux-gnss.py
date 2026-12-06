#!/usr/bin/python3
# SPDX-License-Identifier: MIT
"""
GNSS bridge for the veux modem: runs a QMI LOC session over QRTR and serves
NMEA on a unix socket that geoclue reads (network-nmea source).

ModemManager can't drive the modem's GPS here: without an IPA (data path)
driver it finds no net port and refuses to create the modem at all.

The modem asks for UTC time and XTRA predicted orbits after the session
starts; both are answered so the first fix doesn't need a full cold start.
"""
import datetime
import os
import socket
import sys
import threading
import time
import urllib.request

import gi
gi.require_version("GLib", "2.0")
gi.require_version("GLibUnix", "2.0")
gi.require_version("Qmi", "1.0")
gi.require_version("Qrtr", "1.0")
from gi.repository import GLib, GLibUnix, Qmi, Qrtr  # noqa: E402

SOCK_PATH = "/run/gps-share.sock"
XTRA_CACHE = "/var/cache/veux-gnss/xtra.bin"
XTRA_MAX_AGE = 3 * 24 * 3600
MODEM_NODE = 0
SESSION_ID = 1

EVENTS = (Qmi.LocEventRegistrationFlag.NMEA |
          Qmi.LocEventRegistrationFlag.POSITION_REPORT |
          Qmi.LocEventRegistrationFlag.ENGINE_STATE |
          Qmi.LocEventRegistrationFlag.INJECT_TIME_REQUEST |
          Qmi.LocEventRegistrationFlag.INJECT_PREDICTED_ORBITS_REQUEST)

loop = GLib.MainLoop()
clients = []
device = None
loc = None
last_modem_nmea = 0.0
xtra_busy = False


def log(msg):
    print(msg, flush=True)


def die(msg):
    log(msg)
    loop.quit()
    sys.exit(1)


def on_accept(server, _cond):
    conn, _ = server.accept()
    conn.setblocking(False)
    clients.append(conn)
    log(f"client connected ({len(clients)} total)")
    return True


def broadcast(line):
    data = (line.strip() + "\r\n").encode()
    for c in clients[:]:
        try:
            c.send(data)
        except OSError:
            clients.remove(c)
            c.close()
            log(f"client gone ({len(clients)} left)")


def nmea_sentence(body):
    csum = 0
    for ch in body:
        csum ^= ord(ch)
    return f"${body}*{csum:02X}"


def nmea_coord(value, is_lat):
    hemi = ("N" if value >= 0 else "S") if is_lat else ("E" if value >= 0 else "W")
    value = abs(value)
    deg = int(value)
    minutes = (value - deg) * 60
    return (f"{deg:02d}{minutes:07.4f}" if is_lat else f"{deg:03d}{minutes:07.4f}"), hemi


def get(out, name, default=None):
    try:
        v = getattr(out, "get_" + name)()
    except (GLib.Error, AttributeError):
        return default
    if isinstance(v, tuple):
        v = v[1] if len(v) == 2 else v[1:]
    return v


def on_position(_client, out):
    """Build GGA/RMC from position reports if the modem sends no NMEA."""
    if time.monotonic() - last_modem_nmea < 3:
        return
    if get(out, "session_status") != Qmi.LocSessionStatus.SUCCESS:
        return
    lat, lon = get(out, "latitude"), get(out, "longitude")
    if lat is None or lon is None:
        return
    ts = get(out, "utc_timestamp")
    t = (datetime.datetime.fromtimestamp(ts / 1000, datetime.timezone.utc)
         if ts else datetime.datetime.now(datetime.timezone.utc))
    hhmmss = t.strftime("%H%M%S.") + f"{t.microsecond // 10000:02d}"
    la, ns = nmea_coord(lat, True)
    lo, ew = nmea_coord(lon, False)
    sats = get(out, "satellites_used") or []
    nsats = len(sats) if isinstance(sats, (list, tuple)) else 0
    dop = get(out, "dop")
    hdop = f"{dop[1]:.1f}" if isinstance(dop, (list, tuple)) and len(dop) >= 2 else ""
    alt = get(out, "altitude_from_sealevel")
    alt_s = f"{alt:.1f}" if alt is not None else ""
    speed = get(out, "horizontal_speed")
    knots = f"{speed * 1.943844:.1f}" if speed is not None else ""
    heading = get(out, "heading")
    course = f"{heading:.1f}" if heading is not None else ""

    broadcast(nmea_sentence(
        f"GPGGA,{hhmmss},{la},{ns},{lo},{ew},1,{nsats:02d},{hdop},{alt_s},M,,M,,"))
    broadcast(nmea_sentence(
        f"GPRMC,{hhmmss},A,{la},{ns},{lo},{ew},{knots},{course},{t.strftime('%d%m%y')},,,A"))


def on_nmea(_client, out):
    global last_modem_nmea
    last_modem_nmea = time.monotonic()
    broadcast(out.get_nmea_string())


def on_engine_state(_client, out):
    log(f"engine state: {get(out, 'engine_state')}")


def on_time_request(client, _out):
    inp = Qmi.MessageLocInjectUtcTimeInput.new()
    inp.set_utc(int(time.time() * 1000))
    inp.set_uncertainty(100)

    def done(c, res):
        try:
            c.inject_utc_time_finish(res).get_result()
            log("UTC time injected")
        except GLib.Error as e:
            log(f"time injection failed: {e.message}")

    client.inject_utc_time(inp, 5, None, done)


def fetch_xtra(servers):
    try:
        if time.time() - os.path.getmtime(XTRA_CACHE) < XTRA_MAX_AGE:
            with open(XTRA_CACHE, "rb") as f:
                return f.read()
    except OSError:
        pass
    for url in servers:
        try:
            with urllib.request.urlopen(url, timeout=20) as r:
                data = r.read()
            os.makedirs(os.path.dirname(XTRA_CACHE), exist_ok=True)
            with open(XTRA_CACHE, "wb") as f:
                f.write(data)
            log(f"downloaded XTRA data from {url} ({len(data)} bytes)")
            return data
        except OSError as e:
            log(f"XTRA download from {url} failed: {e}")
    return None


def inject_xtra(client, data, part_size):
    parts = [data[i:i + part_size] for i in range(0, len(data), part_size)]

    def send(n):
        inp = Qmi.MessageLocInjectXtraDataInput.new()
        inp.set_total_size(len(data))
        inp.set_total_parts(len(parts))
        inp.set_part_number(n + 1)
        inp.set_part_data(list(parts[n]))
        client.inject_xtra_data(inp, 10, None, lambda c, r: sent(c, r, n))

    def sent(c, res, n):
        global xtra_busy
        try:
            c.inject_xtra_data_finish(res).get_result()
        except GLib.Error as e:
            log(f"XTRA part {n + 1}/{len(parts)} failed: {e.message}")
            xtra_busy = False
            return
        if n + 1 < len(parts):
            send(n + 1)
        else:
            log(f"XTRA data injected ({len(parts)} parts)")
            xtra_busy = False

    send(0)


def on_orbits_request(client, out):
    global xtra_busy
    if xtra_busy:
        return
    servers = get(out, "server_list") or []
    sizes = get(out, "allowed_sizes")
    part_size = sizes[0] if isinstance(sizes, (list, tuple)) and sizes else 1024
    if not servers:
        return
    xtra_busy = True

    def worker():
        global xtra_busy
        data = fetch_xtra(list(servers))
        if data:
            GLib.idle_add(lambda: inject_xtra(client, data, part_size) and False)
        else:
            xtra_busy = False

    threading.Thread(target=worker, daemon=True).start()


def on_started(client, res):
    try:
        client.start_finish(res).get_result()
    except GLib.Error as e:
        die(f"LOC start failed: {e.message}")
    log("LOC session started")


def start_session():
    inp = Qmi.MessageLocStartInput.new()
    inp.set_session_id(SESSION_ID)
    inp.set_fix_recurrence_type(Qmi.LocFixRecurrenceType.PERIODIC_FIXES)
    inp.set_intermediate_report_state(Qmi.LocIntermediateReportState.DISABLE)
    inp.set_minimum_interval_between_position_reports(1000)
    loc.start(inp, 10, None, on_started)


def on_registered(client, res):
    try:
        client.register_events_finish(res).get_result()
    except GLib.Error as e:
        die(f"LOC register events failed: {e.message}")
    client.connect("nmea", on_nmea)
    client.connect("position-report", on_position)
    client.connect("engine-state", on_engine_state)
    client.connect("inject-time-request", on_time_request)
    client.connect("inject-predicted-orbits-request", on_orbits_request)
    start_session()


def on_client(dev, res):
    global loc
    try:
        loc = dev.allocate_client_finish(res)
    except GLib.Error as e:
        die(f"allocating LOC client failed: {e.message}")
    inp = Qmi.MessageLocRegisterEventsInput.new()
    inp.set_event_registration_mask(EVENTS)
    loc.register_events(inp, 10, None, on_registered)


def on_open(dev, res):
    try:
        dev.open_finish(res)
    except GLib.Error as e:
        die(f"opening modem failed: {e.message}")
    dev.allocate_client(Qmi.Service.LOC, Qmi.CID_NONE, 10, None, on_client)


def on_device(_src, res):
    # Must stay referenced: clients don't keep the device alive
    global device
    try:
        device = Qmi.Device.new_from_node_finish(res)
    except GLib.Error as e:
        die(f"creating QMI device failed: {e.message}")
    device.open(Qmi.DeviceOpenFlags.AUTO | Qmi.DeviceOpenFlags.EXPECT_INDICATIONS,
                10, None, on_open)


def on_node(bus, res):
    try:
        node = bus.wait_for_node_finish(res)
    except GLib.Error as e:
        die(f"modem QRTR node not found: {e.message}")
    Qmi.Device.new_from_node(node, None, on_device)


def on_bus(_src, res):
    try:
        bus = Qrtr.Bus.new_finish(res)
    except GLib.Error as e:
        die(f"opening QRTR bus failed: {e.message}")
    bus.wait_for_node(MODEM_NODE, 30000, None, on_node)


def stop(*_):
    if loc:
        inp = Qmi.MessageLocStopInput.new()
        inp.set_session_id(SESSION_ID)
        loc.stop(inp, 5, None, lambda c, r: loop.quit())
        GLib.timeout_add_seconds(3, loop.quit)
    else:
        loop.quit()
    return GLib.SOURCE_REMOVE


def main():
    try:
        os.unlink(SOCK_PATH)
    except FileNotFoundError:
        pass
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(SOCK_PATH)
    os.chmod(SOCK_PATH, 0o666)
    server.listen(4)
    GLib.io_add_watch(server, GLib.IO_IN, on_accept)

    GLibUnix.signal_add(GLib.PRIORITY_DEFAULT, 15, stop)
    GLibUnix.signal_add(GLib.PRIORITY_DEFAULT, 2, stop)

    Qrtr.Bus.new(1000, None, on_bus)
    loop.run()


if __name__ == "__main__":
    main()
