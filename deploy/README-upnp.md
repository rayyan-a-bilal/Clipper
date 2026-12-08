# deploy/upnp-map-tailscale.py

Keeps the home router's `UDP 41641 -> <this host>` mapping alive so the
phone (off-LAN) connects to this node DIRECTLY over Tailscale instead of
through a DERP relay (~1-4 Mbps -> full home-upload bandwidth; clip
streaming in the dashboard buffers on the relay path, 2026-12-09).

Pure stdlib (SSDP + SOAP/UPnP), no deps, no sudo. Idempotent, auto-detects
this host's LAN IP, requests a 7-day lease.

Installed on rai-server as a user cron job (renews every 30 min, covers
reboots and lease expiry):

    */30 * * * * /usr/bin/python3 /home/rbilal/bin/upnp-map-tailscale.py >> /home/rbilal/.upnp-map.log 2>&1

Modes: `--check` (exit-code health probe), `--remove`, default `ensure`.
Verify health any time: `tailscale ping <peer>` should say `via <public-ip>`
not `via DERP(...)`.
