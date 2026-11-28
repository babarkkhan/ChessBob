# Chess.com kiosk on Raspberry Pi OS

The online prototype opens a profile picker at desktop login. Choose a profile to
open Chess.com fullscreen. Sign in directly on Chess.com using that player's
existing account. Player 1 uses the browser folder from the single-account kiosk.
Every additional profile has its own browser folder and keeps its own session
across reboots while that session remains valid.

The right-edge button minimizes the browser and opens the picker. Select the
current player to resume that window. Switching to another player asks before
ending the current session and waits for the previous browser to exit. It cannot
tell whether Chess.com has a live game in progress.

### Offline play

Tap **Play Offline** on the picker. The setup opens with **Two players** and
**Landscape** selected, and **Start game** opens the board. Use **Exit** in the
game or **Back to picker** in setup to return. If Chess.com is open, the picker
asks before closing it. The offline board uses a temporary browser profile and
loopback-only networking. Only one play browser can run at a time.

### Parent controls

Tap **Set parent PIN** on first use and choose a four-digit PIN on the touchscreen.
After that, **Parent controls** asks for the PIN. You can add players, rename them,
hide or re-enable them, or change the parent PIN. If you already set a six-digit
parent PIN, enter it once and choose a four-digit replacement. Hiding a profile
preserves its browser session and data. End that player's session before hiding
an active profile.
There can be up to four profiles. The controls lock again when closed or after
the two-minute authorization window.

Use **Set PIN**, **Reset PIN**, or **Remove PIN** next to a player in Parent
controls. Each player with a PIN must enter it to open Chess.com, resume from the
picker or side button, or reopen after a crash. ChessBob requires a different
PIN for the parent and each protected player. After five wrong entries, that PIN
locks for one minute. The PINs protect
access through the kiosk. The Raspberry Pi desktop account owns all browser
directories. Chess.com handles account recovery, eligibility, and its in-site
parental controls. ChessKid is deferred.

## Install

Use the 64-bit Raspberry Pi OS desktop with labwc. From a terminal as the account
that will own the appliance, run the following from the ChessBob checkout.

```sh
sudo apt-get update
sudo apt-get install bubblewrap chromium nodejs python3-gi gir1.2-gtk-3.0 gir1.2-gtklayershell-0.1 swayidle wlopm wlrctl
python3 scripts/install-kiosk.py --desktop-autologin
```

The optional `--desktop-autologin` flag enables desktop autologin for this account.
It boots to the profile picker without a desktop password. Omit it when
using normal desktop login. Reboot after enabling autologin. For immediate testing
from the current desktop terminal, add `--start`. Keep Raspberry Pi OS's separate
Screen Blanking toggle off so the ChessBob idle service is the only timer. The
installer preserves the previous labwc autostart file in `autostart.before-chessbob`
when a user-level file already exists.

After 60 seconds of inactivity, the default puts `HDMI-A-1` in standby and turns
off the panel backlight. Touch or keyboard input wakes the display. Set **Function →
Blue Screen → Off** in the monitor's physical menu to suppress its blue no-signal
screen. Use `--output HDMI-A-2` for the second Pi HDMI connector. If the monitor
still shows a flash, `--idle-mode black` keeps HDMI active under a black overlay.
In black mode, the LCD backlight can remain on. Chromium and the network remain
active in either mode, so any live chess clock keeps running. Inactivity returns
a PIN-protected player to the picker. A tap wakes the screen, and the player's
PIN restores the same browser session.

## Verify on the panel

1. Boot and confirm the picker appears. Select a player and confirm Chess.com
   opens fullscreen with the side button visible. Minimize and resume the same
   profile to restore the same window. Sign in with touch
   and the desktop on-screen keyboard. Complete any second factor privately.
2. Play a manual game at 1024×600. Check the board, clocks, dialogs, move controls,
   and the position of the on-screen keyboard. Reboot, select the same profile,
   and check the signed-in session. Verify a second profile opens with its own session.
3. Leave the screen untouched for 60 seconds. In standby mode, check that the
   backlight goes off without a blue flash. Tap once. An unprotected profile
   returns to the browser. A protected profile returns to the picker and can
   resume the same browser with its PIN.
4. Close the browser and reopen it from the bar. Verify Restart and Shut down each
   ask for confirmation. During a bench test, stop the Chromium process unexpectedly
   and choose the affected player marked **Reopen Chess.com** on the picker. The
   existing browser profile is reused when someone taps.
5. With no live game running, disconnect Wi-Fi. Tap **Wi-Fi** on the side, and select
   the saved network in Raspberry Pi OS's Wi-Fi menu. Tap the side restore button to
   return to the same browser window. The **Wi-Fi** button is also always available
   on the ChessBob bar when the browser is minimized.

From the desktop user's SSH session, `systemctl --user stop chessbob-idle.service chessbob-blank.service`
disables idle standby and wakes the display or removes the overlay. Inspect service errors with
`journalctl --user -u chessbob-kiosk -u chessbob-idle -u chessbob-blank -b`.
To disable startup for development, remove the marked ChessBob block from
`~/.config/labwc/autostart` and stop both user services. The browser profile is
for Player 1 is under `~/.local/share/chessbob-kiosk/profile`. Other profiles live
under `~/.local/share/chessbob-kiosk/profiles/`.

The installed Chromium allowlist is a starting point. Confirm the website's current
login, recovery, and gameplay flow on the device, and verify that off-site navigation
is blocked. These controls apply to Chromium on the test image.
