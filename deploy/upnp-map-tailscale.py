#!/usr/bin/env python3
"""Keep the router's UDP/41641 -> this-host port mapping alive (Tailscale).

Why: the home router's UPnP is quirky and Tailscale's own portmap does not
reliably hold a mapping. Without an inbound UDP path the phone falls back to
a DERP relay (~1-4 Mbps) and clip streaming buffers. With the mapping, the
phone connects DIRECT (measured 29ms vs 70ms+, full home-upload bandwidth).

Design (2026-12-09, "make it bulletproof"):
- pure stdlib (SSDP M-SEARCH -> device XML -> SOAP). No deps, no sudo.
- IDEMPOTENT: reads the existing mapping first; only calls AddPortMapping
  when missing or pointing at the wrong host. Quiet on the happy path —
  cron-safe (runs every 30 min via the user's crontab, also covers reboots).
- self-healing IP: the internal target is auto-detected from the default
  route, so a DHCP change to this host does not strand the mapping.
- 7-day lease requested; the 30-min cron cycle renews far inside any lease
  the router honours.

Usage:
  upnp-map-tailscale.py            # ensure mapping (quiet unless changed)
  upnp-map-tailscale.py --check    # exit 0 if mapped correctly, 1 otherwise
  upnp-map-tailscale.py --remove   # delete the mapping
  upnp-map-tailscale.py -v         # verbose (print every step)
"""

import re
import socket
import subprocess
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from urllib.parse import urljoin

EXT_PORT = "41641"
INT_PORT = "41641"
LEASE = "604800"  # 7 days; cron renews every 30 min anyway
DESC = "tailscale-wg"
VERBOSE = "-v" in sys.argv


def log(msg):
    if VERBOSE:
        print(msg)


def internal_ip():
    """The LAN address packets to this host actually leave from."""
    try:
        out = subprocess.run(
            ["ip", "route", "get", "1.1.1.1"],
            capture_output=True, text=True, timeout=5).stdout
        m = re.search(r"src (\d+\.\d+\.\d+\.\d+)", out)
        if m:
            return m.group(1)
    except Exception:
        pass
    return "192.168.2.114"  # last-resort fallback (static home layout)


def discover():
    msearch = "\r\n".join([
        "M-SEARCH * HTTP/1.1",
        "HOST: 239.255.255.250:1900",
        'MAN: "ssdp:discover"',
        "MX: 2",
        "ST: urn:schemas-upnp-org:device:InternetGatewayDevice:1",
        "", "",
    ]).encode()
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    s.settimeout(3)
    s.sendto(msearch, ("239.255.255.250", 1900))
    locs = []
    try:
        while True:
            data, _ = s.recvfrom(65535)
            m = re.search(rb"LOCATION:\s*(\S+)", data, re.IGNORECASE)
            if m:
                loc = m.group(1).decode("latin1").strip()
                if loc not in locs:
                    locs.append(loc)
    except socket.timeout:
        pass
    finally:
        s.close()
    return locs


def find_wan_control(location):
    xml = urllib.request.urlopen(location, timeout=5).read()
    for el in ET.fromstring(xml).iter():
        if not el.tag.endswith("}service") and el.tag != "service":
            continue
        stype = ctrl = None
        for child in el:
            tag = child.tag.split("}")[-1]
            if tag == "serviceType" and child.text:
                stype = child.text.strip()
            elif tag == "controlURL" and child.text:
                ctrl = child.text.strip()
        if stype and ctrl and ("WANIPConnection" in stype or "WANPPPConnection" in stype):
            return urljoin(location, ctrl), stype
    return None


def soap(ctrl_url, urn, action, args):
    body = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
        's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
        f'<s:Body><u:{action} xmlns:u="{urn}">'
    )
    body += "".join(f"<{k}>{v}</{k}>" for k, v in args.items())
    body += f"</u:{action}></s:Body></s:Envelope>"
    req = urllib.request.Request(
        ctrl_url, data=body.encode(), method="POST",
        headers={"Content-Type": 'text/xml; charset="utf-8"',
                 "SOAPACTION": f'"{urn}#{action}"'})
    return urllib.request.urlopen(req, timeout=5).read().decode()


def current_mapping(ctrl, urn):
    """Return the mapped internal client for UDP/EXT_PORT, or None."""
    try:
        got = soap(ctrl, urn, "GetSpecificPortMappingEntry", {
            "NewRemoteHost": "", "NewExternalPort": EXT_PORT,
            "NewProtocol": "UDP"})
        m = re.search(r"<NewInternalClient>([^<]*)<", got)
        return m.group(1) if m else None
    except urllib.error.HTTPError:
        return None  # 718 "NoSuchEntry" etc. -> not mapped


def main():
    mode = "remove" if "--remove" in sys.argv else (
        "check" if "--check" in sys.argv else "ensure")
    host = internal_ip()
    log(f"internal target: {host}")
    locs = discover()
    log(f"SSDP: {len(locs)} IGD location(s)")
    if not locs:
        print("upnp-map: NO IGD FOUND (router not answering SSDP)", file=sys.stderr)
        return 1
    for loc in locs:
        found = find_wan_control(loc)
        if not found:
            log(f"  {loc}: no WAN service")
            continue
        ctrl, urn = found
        have = current_mapping(ctrl, urn)
        log(f"  service: {urn} | current mapping: {have}")
        if mode == "check":
            if have == host:
                print(f"OK: UDP/{EXT_PORT} -> {host}")
                return 0
            print(f"MISSING: mapping is {have!r}, want {host!r}", file=sys.stderr)
            return 1
        if mode == "remove":
            if have is None:
                print("already unmapped")
                return 0
            soap(ctrl, urn, "DeletePortMapping",
                 {"NewExternalPort": EXT_PORT, "NewProtocol": "UDP"})
            print(f"removed mapping for UDP/{EXT_PORT}")
            return 0
        # ensure
        if have == host:
            log("  already mapped correctly — nothing to do")
            return 0
        out = soap(ctrl, urn, "AddPortMapping", {
            "NewRemoteHost": "", "NewExternalPort": EXT_PORT,
            "NewProtocol": "UDP", "NewInternalPort": INT_PORT,
            "NewInternalClient": host, "NewEnabled": "1",
            "NewPortMappingDescription": DESC, "NewLeaseDuration": LEASE})
        if "AddPortMappingResponse" not in out:
            print(f"upnp-map: AddPortMapping rejected: {out[:200]}", file=sys.stderr)
            return 1
        print(f"upnp-map: MAPPED UDP/{EXT_PORT} -> {host} (lease {LEASE}s)")
        return 0
    print("upnp-map: no WAN service on any discovered device", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
