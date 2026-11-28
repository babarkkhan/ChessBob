# Build plan — family prototype

The Raspberry Pi bench prototype now supports household profiles, Chess.com, and
local play. [ADR 0007](adr/0007-build-stages.md) describes the original build stages.

Hardware bring-up steps live in [`getting-started.md`](getting-started.md). Test
procedures live in [`test-plan.md`](test-plan.md).

---

## Where things stand

| | Status |
|---|---|
| Repo, ADRs, fair-play CI | ✅ done |
| Display board identified | ✅ done — [findings](../hardware/display-A1-7inch-V13.md) |
| Power topology | Owner confirmed the official 27 W supply works at maximum brightness. Current margin and the instrumented soak remain unrecorded |
| Pi boots, panel + touch working | ✅ 1024×600 native, ILITEK touch detected, fan 2382 RPM |
| Offline engine and clock | ✅ 22 tests passed; [Pi engine timings](../offline/README.md#baseline-measurements) |
| Offline board UI | ✅ Tested fullscreen at 1024×600 on the Pi with automated touch events in both layouts |
| Touch-only use | Owner confirmed a single physical tap wakes the screen without a blue flash. Verify signed-in play and account recovery touch-only |
| Online kiosk and idle timer | Installed on the Pi. HDMI standby at 60 seconds, optional player PINs, and browser crash recovery checked |
| Offline picker flow | Installed and verified on the Pi. Starts with two players and landscape selected. Exit returns to the picker |

The next bench pass is an end-to-end session with two eligible Chess.com accounts,
including touch sign-in, reboot and session persistence, plus a clean install on a
spare image.

---

## Track A — hardware validation

Full procedure in [`getting-started.md`](getting-started.md). Two blocking gates:

**A1. Power measurement — record margin and soak.** The 2026-08-29 run was taken on an old
microUSB Pi supply via a passive adapter, not the official 27 W PSU, so it measured the
supply rather than the display and its conclusion was withdrawn. The owner now reports
that maximum brightness works with the official 27 W unit. Record current and the
soak result on that configuration.
[ADR 0006](adr/0006-power-topology-pi5.md).

**A2. On-screen keyboard.** Squeekboard renders below fullscreen Chromium on labwc. Five
approaches to work through; if all five fail, stop and re-plan input before spending
anything on an enclosure.

Then: display/touch validation, the `ddcutil` backlight test, a two-hour soak, and 20
boot cycles.

The offline engine was benchmarked on the Pi. See
[the measured timings](../offline/README.md#baseline-measurements).

---

## Track B — software (unblocked, do while waiting)

Ordered by value, and by how little each depends on hardware decisions.

### B1. Offline board UI ✅ done

Playable now: `node offline/serve.mjs`, then http://127.0.0.1:8137/offline/

Board at 1024×600, tap-to-select then tap-to-destination (not drag), legal-move dots
and capture rings, check and checkmate, promotion picker, take-back, two-player and
vs-computer with a level picker. Pieces drawn for this project, so no third-party asset
licence.

Verified end to end in a browser, not just unit-tested.

Two-player setup now offers 3, 5, or 10 minutes per player and untimed play. The Pi
bench checked time expiry, pause/resume, move and takeback clock transitions, and
landscape and portrait hit targets. The board stayed 584×584 pixels. The bench used
automated touch events and captures of the actual HDMI output. Finger reach and
viewing angle can be assessed during an in-person play session.

### B2. Browser handoff

The Python picker gates online and offline launches on browser process and
compositor state. The offline board uses a private loopback network and a
same-origin POST to close its browser. The Pi checks covered an existing
online window, cancellation, offline startup, exit, and crash recovery.

### B3. Launcher shell

The family picker supports up to four separately stored Chess.com sessions,
PIN-gated management, and optional player PINs. The touchscreen can open Wi-Fi
controls, recover after a crash, and launch the isolated offline board. See
[the kiosk guide](kiosk.md).

### B4. Provisioning

The [kiosk installer](kiosk.md#install) packages the picker, offline assets,
Chromium policy, and user services. Test it on a fresh Raspberry Pi OS image.

---

## Deliberately not doing yet

| Not doing | Why |
|---|---|
| ChessKid and per-player time limits | Later. The installed picker uses existing Chess.com accounts |
| Signed updates, A/B images, full hardening | Phase 3, and stage 2 for the strict parts |
| Enclosure | Blocked on A1. A **back panel** is worth doing sooner — the PCB is bare |
| NVMe | Only if Phase 3 boot measurements demand it |
| PubAPI client | No feature needs it |
| Partner application | [Draft](partner/application-draft.md) for review. Outreach is pending |

---

## Standing rules

These are not staged and do not get relaxed for convenience:

- **No chess engine binary on the device.** The offline engine is JavaScript in a page
  ([ADR 0009](adr/0009-offline-engine-design.md))
- **The supervisor never inspects page content** ([ADR 0003](adr/0003-supervisor-never-inspects-page-content.md))
- **No platform assets or marks** — no Chess.com or ChessKid palettes, pieces or sounds
- **No secrets in the repo**, and it is public
- **Licence recorded for every bundled dependency at the time it is added**
- `scripts/verify-fairplay.sh` passes, with no carve-outs added to make something fit
