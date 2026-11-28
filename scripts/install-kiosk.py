#!/usr/bin/env python3
"""Install the ChessBob kiosk for the logged-in Raspberry Pi OS user."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory


REPO = Path(__file__).resolve().parents[1]
BEGIN = "# BEGIN ChessBob kiosk"
END = "# END ChessBob kiosk"
AUTOSTART = f"""{BEGIN}
systemctl --user daemon-reload
systemctl --user import-environment WAYLAND_DISPLAY
systemctl --user restart chessbob-kiosk.service chessbob-idle.service &
{END}
"""


def autostart_contents(original):
    before, start, remainder = original.partition(BEGIN + "\n")
    if start:
        _, end, after = remainder.partition(END + "\n")
        if not end:
            raise ValueError("Incomplete ChessBob block in labwc/autostart")
        original = before + after
    if any(not line.lstrip().startswith("#") and re.search(r"\bswayidle\b", line)
           for line in original.splitlines()):
        raise ValueError("Disable the existing Screen Blanking timer in Raspberry Pi Control Centre first")
    return original.rstrip() + "\n\n" + AUTOSTART if original.strip() else AUTOSTART


def kiosk_policy():
    templates = REPO / "packaging/chromium/policies"
    common = json.loads((templates / "common.json").read_text(encoding="utf-8"))
    destination = json.loads((templates / "chesscom.json").read_text(encoding="utf-8"))
    policy = {key: value for key, value in common.items() if not key.startswith("_")}
    policy["URLAllowlist"] = destination["URLAllowlist"]
    return policy


def install_offline(share):
    source = REPO / "offline"
    target = share / "offline"
    target.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source / "serve.mjs", target / "serve.mjs")
    for directory in ("ui", "engine", "vendor"):
        shutil.copytree(source / directory, target / directory, dirs_exist_ok=True)
    templates = REPO / "packaging/chromium/policies"
    policy = json.loads((templates / "offline.json").read_text(encoding="utf-8"))
    managed = share / "offline-policy"
    managed.mkdir(parents=True, exist_ok=True)
    (managed / "offline.json").write_text(
        json.dumps({key: value for key, value in policy.items() if not key.startswith("_")}, indent=2)
        + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--idle-seconds", type=int, default=60)
    parser.add_argument("--idle-mode", choices=("standby", "black"), default="standby")
    parser.add_argument("--output", choices=("HDMI-A-1", "HDMI-A-2"), default="HDMI-A-1")
    parser.add_argument("--desktop-autologin", action="store_true",
                        help="Start the current account's Raspberry Pi desktop at boot")
    parser.add_argument("--start", action="store_true", help="Start now from a labwc desktop terminal")
    args = parser.parse_args()
    if os.geteuid() == 0 or not 1 <= args.idle_seconds <= 86400:
        parser.error("Run as the desktop user and set an idle time from 1 to 86400 seconds")
    if args.start and not os.environ.get("WAYLAND_DISPLAY"):
        parser.error("--start needs a Wayland desktop terminal; omit it for installation over SSH")

    required = ["bwrap", "chromium", "labwc", "node", "swayidle", "sudo", "systemctl", "wfpanelctl"]
    if args.idle_mode == "standby":
        required.append("wlopm")
    if args.desktop_autologin:
        required.append("raspi-config")
    missing = [name for name in required if not shutil.which(name)]
    if not shutil.which("wlrctl") and not os.access(
            Path.home() / ".local/share/chessbob-kiosk/bin/wlrctl", os.X_OK):
        missing.append("wlrctl")
    if missing:
        parser.error("Missing packages for commands: " + ", ".join(missing))
    subprocess.run(["/usr/bin/python3", "-c",
                    "import gi; gi.require_version('GtkLayerShell', '0.1')"], check=True)

    home = Path.home()
    config = home / ".config"
    if Path(os.environ.get("XDG_CONFIG_HOME") or config) != config:
        parser.error("This installer expects the standard Raspberry Pi OS ~/.config location")
    autostart = config / "labwc/autostart"
    source = autostart
    if not source.exists():
        candidates = [Path(directory) / "labwc/autostart" for directory in
                      (os.environ.get("XDG_CONFIG_DIRS") or "/etc/xdg").split(":")]
        source = next((path for path in candidates if path.is_file()), source)
    original = source.read_text(encoding="utf-8") if source.exists() else ""
    try:
        updated = autostart_contents(original)
    except ValueError as exc:
        parser.error(str(exc))

    policy = kiosk_policy()
    managed = Path("/etc/chromium/policies/managed")
    policy_file = managed / "90-chessbob-kiosk.json"
    for existing in managed.glob("*.json"):
        if existing != policy_file:
            overlap = policy.keys() & json.loads(existing.read_text(encoding="utf-8")).keys()
            if overlap:
                parser.error(f"Resolve overlapping settings in {existing}: {', '.join(sorted(overlap))}")
    with TemporaryDirectory() as temp:
        prepared = Path(temp) / policy_file.name
        prepared.write_text(json.dumps(policy, indent=2) + "\n", encoding="utf-8")
        subprocess.run(["sudo", "install", "-D", "-m", "0644", str(prepared), str(policy_file)], check=True)

    share = home / ".local/share/chessbob-kiosk"
    share.mkdir(parents=True, exist_ok=True, mode=0o700)
    for filename in ("kiosk.py", "blank-screen.py", "household.py", "profile_picker.py"):
        shutil.copyfile(REPO / "launcher" / filename, share / filename)
    install_offline(share)
    if args.idle_mode == "standby":
        idle_command = f"/usr/bin/wlopm --off {args.output}"
        wake_command = f"/usr/bin/wlopm --on {args.output}"
    else:
        idle_command = "/usr/bin/systemctl --user start chessbob-blank.service"
        wake_command = "/usr/bin/systemctl --user --no-block stop chessbob-blank.service"
    (share / "idle.conf").write_text(
        f'IDLE_SECONDS={args.idle_seconds}\nIDLE_COMMAND="{idle_command}"\n'
        f'WAKE_COMMAND="{wake_command}"\n', encoding="utf-8")
    units = config / "systemd/user"
    units.mkdir(parents=True, exist_ok=True)
    names = ["chessbob-kiosk.service", "chessbob-idle.service"]
    for name in [*names, "chessbob-blank.service"]:
        shutil.copyfile(REPO / "packaging/systemd" / name, units / name)
    autostart.parent.mkdir(parents=True, exist_ok=True)
    backup = autostart.with_name("autostart.before-chessbob")
    if autostart.exists() and not backup.exists() and BEGIN not in original:
        shutil.copy2(autostart, backup)
    autostart.write_text(updated, encoding="utf-8")

    if args.desktop_autologin:
        subprocess.run(["sudo", "raspi-config", "nonint", "do_boot_behaviour", "B4"], check=True)
    if args.start:
        subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)
        subprocess.run(["systemctl", "--user", "import-environment", "WAYLAND_DISPLAY"], check=True)
        subprocess.run(["systemctl", "--user", "restart", *names], check=True)
    else:
        print("Installed. Open the next labwc desktop session to start ChessBob.")


if __name__ == "__main__":
    main()
