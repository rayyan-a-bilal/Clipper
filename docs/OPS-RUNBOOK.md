# Clipper Ops Runbook

Last updated: 2026-12-09 (written after the overnight incident — dashboard
drops, a scare with Tailscale "authentication", and a lost rerender that
turns out to have completed).

Everything the dashboard needs to be reachable from a phone lives on this
machine. This runbook explains each layer, how to manage it, and how to
triage when something is unreachable.

---

## 1. The stack (what serves the phone)

```
phone (Tailscale app, tailnet)
  │  HTTPS 443, tailnet-only
  ▼
tailscale serve        ← managed by tailscaled itself; survives reboots;
  │                      nothing to maintain. Config: `tailscale serve status`
  ▼  127.0.0.1:8000
clipper web (uvicorn)  ← THE dashboard process. This is the only fragile
  │                      layer; everything else is self-managing.
  ▼
in-process runq worker (runs jobs when you press RUN / rerender)
```

Auth (`web.auth: true` in `config.yaml`) happens **inside** the dashboard
(clipper accounts, `clipper user add/list/remove`). Tailscale authenticates
the **device**, clipper authenticates the **user**. They are independent.

## 2. Controlling the dashboard

| Command | What it does |
|---|---|
| `clipup` | start detached; **no-op if already running** |
| `cliprestart` | stop whatever is on :8000, start fresh, detached |
| `clipdown` | stop (SIGINT → 10 s grace → SIGTERM; works with auth ON) |
| `clipstat` | running? exit 0 = running, 1 = stopped |
| `cliplogs` | `tail -f` the dashboard log |

Long form: `clipper web --daemon | --stop | --status | --restart [--daemon]`.
Logs: `/mnt/rai-storage/clips/run/web.log` (daemon output), pidfile at
`/mnt/rai-storage/clips/run/web.pid`.

### The one rule

**Use `cliprestart` to restart — not bare `clipper web`.** Bare
`clipper web` means "serve in THIS process": if the port is taken it now
**refuses and tells you so** (it will never kill a running instance), and
if it does start, it dies with your terminal (Ctrl-C, ssh drop, laptop
lid). Forced restarts are explicit: `cliprestart` / `clipper web --restart --daemon`.
(The overnight drops trace to manual terminal experiments with the old
take-over behavior, which has since been removed — see §6.)

## 3. Autostart & self-healing (no sudo needed)

Two crontab lines keep the dashboard alive:

1. `@reboot .../clipper web --daemon` — starts it immediately at boot
   (log: `~/.clipper-boot.log`; a 15-line log tail is appended if the
   child dies at boot, e.g. storage not yet mounted).
2. `*/5 * * * *` watchdog — runs `clipper web --daemon` every 5 minutes.
   Normally a silent no-op ("Already running"); if the dashboard is DOWN
   it restarts it and appends a line to `~/.clipper-watchdog.log`.
   **Worst-case outage from an unexplained death: 5 minutes.** Check that
   log after any incident.

Optional (needs sudo, gives `Restart=always` supervision): install
`deploy/clipper-web.service` per the comments in that file.

Prod runs as that systemd unit (since 2026-12-08). Restart after a deploy:

```
echo '<pw>' | sudo -S -p '' systemctl restart clipper-web.service
```

> **RESTART-VERIFICATION TRAP (incident 2026-12-10).** After restarting,
> verify the restart actually happened: `systemctl show
> clipper-web.service -p MainPID -p ActiveEnterTimestamp` — the PID **must
> have changed**. That same day a botched restart (a mangled pipe ate the
> sudo failure silently) left prod as a Frankenstein: OLD Python process +
> Jinja auto-reloading NEW templates from disk → every authenticated page
> 500ed (`'shell' is undefined`). Static files and the unauthenticated 303
> on `/` do **NOT** prove the new code is live — they serve/redirect
> before any Python renders. Real verification: MainPID changed, journal
> clean (`journalctl -u clipper-web.service --since '-5 min' | grep -c
> Traceback` → 0), and one rendered page checked (in-process
> `TestClient` with `cfg.web.auth = False`, or a logged-in browser).

## 4. Triage: "the API / site is unavailable"

Work down the layers; the first failure tells you the culprit.

1. **On the phone**: is the Tailscale app connected (toggle ON, node
   `rai-server` visible)? If the browser showed a **Tailscale-branded
   login page**, the phone wasn't on the tailnet at that moment — that
   page is Tailscale's, not clipper's. Reopen the Tailscale app and retry.
   (Server-side health is checkable with `tailscale status` — see §5.)
2. **On the server**: `clipstat`.
   - Stopped → `clipup`. Then check `~/.clipper-watchdog.log` — did the
     watchdog already restart it? What did it log?
   - Running → `curl -s -o /dev/null -w '%{http_code}\n'
     http://127.0.0.1:8000/login` (expect 200).
3. **Local 200 but phone fails** → Tailscale layer:
   - `tailscale serve status` → should show `https://rai-server...  proxy
     http://127.0.0.1:8000`.
   - `tailscale status` → server BackendState `Running`; phone should be
     listed. If the phone shows "offline", it's a phone-side issue
     (app logged out / battery optimization killed the VPN).
   - If video is buffered/stuttering: `tailscale ping
     iphone-14-pro-max` should say `via <public-ip>` not `via DERP(...)`.
     If DERP: the UPnP lease lapsed — the `*/30` upnp-map cron fixes it
     within 30 min; or reboot the router.
4. **Login page but clipper rejects the password**: it's a clipper account
   issue, not Tailscale. `clipper user list`; reset with
   `clipper user add <name> -p '<new>'` (re-add is safe; password policy:
   8–1024 chars).

## 4b. "Why do I keep authenticating through the browser?"

Two different logins exist; tell them apart by the page you see:

| Page | Who asks | Frequency cause | Fix |
|---|---|---|---|
| **login.tailscale.com** (Google/GitHub buttons) | Tailscale | The phone's Tailscale VPN was off/suspended when the page loaded — iOS suspends background VPNs, so the first visit re-triggers sign-in | Keep the VPN always on: iOS **Settings → General → VPN & Device Management → Status Tailscale → (i) → Connect on Demand** (or keep the Tailscale app open/connected). Also: don't force-quit the app. |
| **clipper's own dark login page** | clipper | Session cookie expired (14-day TTL) or the browser cleared site data (private tabs, "clear cookies on close") | Normal — log in once per 14 days. Avoid private tabs; add the site to the home screen for app-like behavior. |

Measured 2026-12-09: the server has NEVER been asked to authenticate
(`RegisterReq: nodeKeyExpired=false, machineAuthorized=true, authURL=false`
in the tailscaled journal), and all node keys run to 2027 — so nothing on
this machine forces browser auth. Frequent prompts are client-side
tailnet state only, and they do NOT affect the dashboard, its sessions,
or running jobs — they only gate reaching the tunnel.

## 5. Server-side one-liners

```bash
tailscale status                 # nodes; phone should be "active; direct"
tailscale serve status           # the 443 -> :8000 forward
tailscale status --json | grep -i expiry   # node key expiry (ours: 2027-05)
journalctl -u tailscaled --since "-1 hour" --no-pager | tail
tail -50 /mnt/rai-storage/clips/run/web.log
cat ~/.clipper-watchdog.log ~/.clipper-boot.log
```

Interpreting tailscaled logs:
- `http: proxy error: dial tcp 127.0.0.1:8000: connect: connection
  refused` → the dashboard process was down (watchdog will fix ≤5 min).
- `http: proxy error: context canceled` → a client hung up mid-request
  (page navigation, polling). **Normal noise; ignore.**
- `portmapper: ...` / `magicsock: disco:` → UPnP/peer discovery noise.
  Ignore.

## 6. Incident 2026-12-09 (overnight) — what actually happened

Reconstructed from `web.log`, `audit.log`, tailscaled journal, and file
mtimes:

- **00:07–00:16** — dashboard started/restarted several times during
  manual experiments (`web.log` has 4 boot banners). At **00:16:43**
  tailscaled logged `connection refused` → first real outage window.
- **00:18–00:26** — job `ee921e39…` ran; force-selects at 00:22–00:24
  (the 00:22:48 **409 is correct behavior** — force-select is refused
  while a job is running); rerender of `clip03` POSTed 00:26:05.
- **clip03's rerender COMPLETED** — `final.mp4`, `final.v1.mp4`,
  `render.json`, thumbnail all written 00:26. Nothing was lost; the
  forced clip is ready to view.
- **~00:26–00:31** — the serving process died. No kernel OOM (journal
  kernel log clean), no Python traceback in any log → an external
  SIGINT/SIGTERM, consistent with a foreground `clipper web` in a
  terminal ending (§2 rule).
- **00:31** — a fresh daemon (`clipup`) came up; it is serving now.
- **Tailscale "authentication"** — server-side was healthy the whole
  time (BackendState `Running`, node key expiry 2027-05, phone
  `active; direct`, serve forward intact). A Tailscale-branded auth page
  in the browser means the *client* wasn't authenticated to the tailnet
  at that moment. Clipper's own login was verified working end-to-end
  (login 303 → / 200 → /api/status 200) the same night.

Actions taken after the incident:
- **Silent port takeover removed.** Bare `clipper web` on an occupied port
  now refuses with a pointer to `--restart`; it can never kill a healthy
  instance (a stray test run proved the takeover could kill the LIVE
  server — the same blast radius a fat-fingered terminal command has).
  Pinned by `tests/test_web_ctl.py::test_bare_web_refuses_occupied_port_without_killing`.
- Config loading no longer depends on the working directory (repo-root
  `config.yaml` fallback) — `clipup` from ANY directory previously would
  have served with wrong defaults. Pinned by `tests/test_config.py`.
- Pidfile now honors the `CLIPPER_DATA_DIR` override (it read the raw
  config field, bypassing the env). Two CLI tests were also leaking to
  the live data_dir and are now hermetic.
- 5-minute watchdog cron added (§3) — unexplained deaths now self-heal.
- This runbook.

## 7. Job/rerender recovery

If a rerender is interrupted (process died mid-stage), just press
**rerender** again — completed stages are cached and the render is
idempotent. Check truth on disk:
`/mnt/rai-storage/clips/jobs/<job>/clips/<clip>/` — a finished clip has
`final.mp4` + `final.v<N>.mp4` + `render.json` + `thumbnail.jpg`.
## 8. PCIe AER log flood (GPU2 root port) — fixed 2026-12-09

**Symptom**: `/var/log/kern.log` + `syslog` grew to 16G each (36G total,
4.2M lines / 3.5 days). Source: `pcieport 00:1b.4` — the root port
feeding GPU2 (Tesla P100, x4 link, used by strata) firing
`Correctable … RxErr` continuously. Correctable = hardware-caught and
replayed: no data risk, no measurable perf cost, zero uncorrectable/Xid
events ever recorded. The damage was disk only.

**Fix applied** (no strata/GPU disruption — nothing was stopped):
1. Reclaimed: removed `syslog.1`/`kern.log.1`, vacuumed journal,
   truncated active logs → 186G→147G used on the SSD.
2. Masked correctable AER reporting at the source:
   `sudo setpci -s 00:1b.4 0x114.L=0x000031c1` (AER Correctable Error
   Mask @ cap 0x100 + 0x14; bit 0 = Receiver Error). Uncorrectable
   reporting untouched on ALL ports. Verified: 0 AER lines in the
   following 2 minutes (was every few seconds).
3. Persistence: `/usr/local/sbin/mask-pcie-aer-correctable.sh` +
   `mask-pcie-aer.service` (systemd oneshot, enabled).

**Undo / restore**: `sudo setpci -s 00:1b.4 0x114.L=0x00002000`
(original mask) and `sudo systemctl disable --now mask-pcie-aer`.

**Real fix (still worth doing)**: power down, reseat GPU2, clean the
contacts, reseat/replace its riser — the x4 training and constant RxErr
suggest a marginal seat/cable. After reseating, re-check
`grep -c AER /var/log/kern.log` over a day; if it stays 0 with the
service disabled, leave the mask off.

**If bus numbers change** (hardware swap): `lspci -t` to re-find the
root port and update the script.

## 9. Unattended lane loop (scripts/loop/run-loop.sh)

The ordered work queue lives in `docs/spec/loop-plan-2026-12-12.md` (the ONLY
authority for "what's next"). The driver runs headless `pi -p` sessions — one
lane per session, each self-merging to `main` under the standing merge GO:

```bash
# start (detached; runtime state lives OUTSIDE the repo at ~/lane-loop/)
mkdir -p ~/lane-loop/logs
cd /home/rbilal/clipper
setsid nohup bash scripts/loop/run-loop.sh >> ~/lane-loop/logs/driver.log 2>&1 &

# watch
tail -30 ~/lane-loop/STATUS.md

# stop early (kills the driver, not a running session)
pkill -f run-loop.sh
```

Guards baked into the driver: never starts on a dirty tree or a `main` that is
behind origin; 3 h timeout per session; `DEADLINE` (default 23:59 UTC) stops
launching new sessions; stops on exact-line `LOOP-DONE` (queue exhausted) or
`LOOP-STOP` (guard tripped) — substring matching once false-positived and
ended a run early (2026-12-12, after B4). Model pin:
`strata/qwen4-35b-a3b-ud-q4_k_xl:high`. Overrides: `MAX_ITER`,
`PER_SESSION_TIMEOUT`, `DEADLINE`, `LOOP_STATE_DIR` (env).

Pins for all of this: `tests/test_loop_tooling.py` (driver exists/executable,
guards intact, loop-plan checkbox/ledger grammar parseable, README/runbook
accurate).

## 10. GPU-free window — manual checklist (added 2026-12-15, session 31)

Everything in §1–§9 runs with strata UP. These four items are the ONLY
work that needs the GPUs to themselves — and strata serves the coding
agent, so stopping it kills the agent too. Do them in ONE manual window,
top to bottom, ~30–45 min of commands. Restart strata at the end.

**Prep (any time, no GPU needed):**
```bash
cd /home/rbilal/clipper && source .venv/bin/activate
# pick a job WITH artifacts for the bench proofs (TED fixture job is gone):
ls /mnt/rai-storage/clips/jobs | head
```

**0. Free the GPUs (user action — stops the coding agent with them):**
stop the strata server (however you launch it), then verify:
```bash
nvidia-smi   # expect no strata processes; note free VRAM per GPU
```

**1. GPU bench proofs (BLOCKED.md item 1):**
```bash
source scripts/cuda_env.sh
python scripts/bench_m6.py <job_id>   # paste output into AGENTS.md M6e entry
python scripts/bench_m7.py <job_id>   # paste output into M7f entry
```
Expected in both: `peak_gpu0_util > 0`, `nvenc_session_seen: true`,
`encoder=h264_nvenc`.

**2. GPU NVENC proof of MANUAL crop (manual-crop card, session-28 handoff):**
after setting a manual window on a clip in the studio ReframeStage
(needs `clipwebrestart` first if not done):
```bash
clipper rerender <clip_id>
grep manual_crop data/jobs/*/clips/<clip_id>/render.json   # expect "manual_crop": true
```
then eyeball the crop in the studio player.

**3. S6a discovery eval (BLOCKED.md top entry; conditions: strata STOPPED
+ ≥12 GB free VRAM on one GPU — the runtime guard enforces it):**
```bash
python scripts/discovery_eval.py \
  --job-id dc8a9a9884c04480b4ac07d572f621dd \
  --out /tmp/discovery-eval.md --json-dir /tmp/discovery-json
```
Paste the report into `docs/spec/studio-discovery.md` §8 and flip the
D-S6a-5 verdict (GO → S6a BUILD + un-skip S6b; NO-GO → S6b skipped
permanently). `--dry-run` variant is CPU plumbing proof, NOT a verdict.

**4. UR-5 active-speaker verification (subject-track card §UR-5):**
torch is NOT installed in the venv — the sm_60 check itself needs your
explicit OK for `pip install torch` (new dependency, standing rule).
If approved:
```bash
pip install torch   # then:
python -c "import torch; x=torch.randn(8,8,device='cuda:2'); print((x@x).sum().item()); print('sm_60 OK' if torch.cuda.is_available() else 'NO CUDA')"
```
Record the result in the card either way: verified → ASD model on GPU2
(ASD model download = separate explicit approval); NOT verified → CPU ASD
or the VAD×presence fallback (D-UR-4).

**5. CF-6 detection-reliability live proof (D-CF-6-4, shipped 2026-12-18
session 71 — CPU code + CPU tests only, live proof OWED):**
re-run a layout on a job whose GPU detector can fail (the `8ee5`-class
`CUDNN_BACKEND_API_FAILED` scenario, or simply re-layout the current
review job) and verify the new degrade-loudly law:
```bash
source scripts/cuda_env.sh
python scripts/layout_job.py <job_id> --score-threshold 0.5
# then a WORKER-path layout (the resilient factory lives there, not the CLI):
#   run the job through the dashboard re-layout, or `clipper` worker rerun
# expect: layout.json records `detector` (identity that ran) and
#   `gpu_fallback` (false when GPU works); if a GPU failure occurs the
#   stage logs a LOUD WARNING, re-runs on CPU, and the JOB COMPLETES
#   (never a stage death) + the studio ReframeStage shows the
#   GPU-fallback note.
```
Record the outcome in the CF-6 OUTCOME section of
`docs/spec/cards/clip-flow-simplify-2026-12-18.md` and strike this item.

**6. Finish:** restart strata; `clipstat` (dashboard should still answer —
it's systemd, independent of strata); queue any new lanes into
`docs/spec/loop-plan-2026-12-12.md` and run `cliploop`.

UR-6 (eval + verdict for subject reframe) is NOT here — it needs your
human labels on the held-out clip set first (card §4); it's a labeling
session, not a GPU session.
