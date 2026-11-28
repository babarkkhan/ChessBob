#!/usr/bin/env python3
"""Touch controls and exclusive browser sessions for ChessBob."""

import os
from pathlib import Path
import shutil
import signal
import subprocess
import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Gio, GLib, Gtk, GtkLayerShell

from household import Household
from profile_picker import ProfilePicker, authorize_pin, manage_profiles


PLAY_URL = "https://www.chess.com/play/online"
# Chromium derives this Wayland window ID from PLAY_URL and the Default profile.
PLAY_WINDOW = "app_id:chrome-www.chess.com__play_online-Default"
OFFLINE_WINDOW = "app_id:chrome-127.0.0.1__offline_-Default"


class Kiosk:
    def __init__(self, share=None):
        self.browser = None
        self.offline = None
        self.offline_start_deadline = 0
        self.offline_error = False
        self.restarting = False
        self.waiting_for_window = False
        self.active_profile = None
        self.failed_profile = None
        self.next_profile = None
        self.next_offline = False
        self.authenticating = False
        self.retired_group = None
        self.switch_deadline = 0
        installed = Path.home() / ".local/share/chessbob-kiosk"
        self.share = Path(share) if share is not None else installed
        self.household = Household(self.share)
        self.wlrctl = shutil.which("wlrctl") or str(installed / "bin/wlrctl")
        self.network = Gio.NetworkMonitor.get_default()
        self.window = Gtk.Window(title="ChessBob controls")
        GtkLayerShell.init_for_window(self.window)
        GtkLayerShell.set_layer(self.window, GtkLayerShell.Layer.TOP)
        for edge in (GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.LEFT, GtkLayerShell.Edge.RIGHT):
            GtkLayerShell.set_anchor(self.window, edge, True)
        GtkLayerShell.auto_exclusive_zone_enable(self.window)

        bar = Gtk.Box(spacing=8, margin_start=8, margin_end=8)
        self.window.add(bar)
        self.play = self.button(bar, "Profiles", self.show_picker)
        self.wifi = self.button(bar, "Wi-Fi", self.open_wifi)
        self.restart = self.button(bar, "Restart browser", self.confirm_restart)
        self.status = Gtk.Label(xalign=0, hexpand=True)
        bar.pack_start(self.status, True, True, 6)
        self.button(bar, "Shut down", self.confirm_shutdown)

        self.side_window = Gtk.Window(title="ChessBob browser control")
        GtkLayerShell.init_for_window(self.side_window)
        GtkLayerShell.set_namespace(self.side_window, "chessbob-browser-control")
        GtkLayerShell.set_layer(self.side_window, GtkLayerShell.Layer.OVERLAY)
        GtkLayerShell.set_anchor(self.side_window, GtkLayerShell.Edge.RIGHT, True)
        GtkLayerShell.set_margin(self.side_window, GtkLayerShell.Edge.RIGHT, 6)
        GtkLayerShell.set_exclusive_zone(self.side_window, -1)
        side_controls = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.side_window.add(side_controls)
        self.side_button = Gtk.Button(width_request=44, height_request=44, can_focus=False)
        self.side_button.connect("clicked", lambda _: self.toggle_browser())
        side_controls.pack_start(self.side_button, False, False, 0)
        self.side_wifi = self.button(side_controls, "Wi-Fi", self.open_wifi)
        self.side_wifi.set_size_request(44, 44)
        self.side_wifi.set_can_focus(False)
        self.side_wifi.set_no_show_all(True)
        self.set_side_button("window-restore-symbolic", "Choose a profile")
        self.picker = ProfilePicker(self.choose_profile, self.parent_controls, self.open_wifi,
                                    self.end_session, self.choose_offline)

        self.window.show_all()
        self.side_window.show_all()
        self.show_picker()
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, self.lock_for_standby)
        GLib.timeout_add(500, self.refresh)

    @staticmethod
    def button(bar, label, callback):
        button = Gtk.Button(label=label, height_request=44)
        button.connect("clicked", lambda _: callback())
        bar.pack_start(button, False, False, 0)
        return button

    def show_picker(self):
        self.render_picker()
        self.picker.show()

    def render_picker(self):
        if self.offline:
            note = "Starting offline play…"
        elif self.restarting:
            note = "Closing the current browser…"
        elif self.offline_error:
            note = "Offline play closed unexpectedly. Tap Play Offline to try again."
        elif self.failed_profile:
            note = "The browser closed unexpectedly. Select that player to reopen Chess.com."
        else:
            network, offline = self.network_status()
            note = network if offline else "Chess.com"
        profiles = self.household.profiles
        protected = frozenset(profile.id for profile in profiles if self.household.player_has_pin(profile.id))
        self.picker.render(profiles, protected, self.active_profile, self.failed_profile,
                           self.restarting or self.offline is not None, self.household.has_pin, note)

    def parent_controls(self):
        if self.authenticating or self.offline is not None or self.restarting:
            return
        self.authenticating = True
        try:
            manage_profiles(self.picker.window, self.household, lambda: self.active_profile, self.render_picker)
        finally:
            self.authenticating = False

    def authorize_player(self, identity):
        if self.authenticating:
            return False
        if not identity or not self.household.player_has_pin(identity):
            return True
        self.authenticating = True
        try:
            self.show_picker()
            profile = self.household.get(identity)
            return authorize_pin(self.picker.window, self.household, f"{profile.name} PIN", identity)
        finally:
            self.authenticating = False

    def choose_profile(self, identity):
        selection = self.household.get(identity)
        if (not selection or not selection.enabled or self.restarting or self.offline is not None
                or not self.authorize_player(identity)):
            return
        if self.browser is None:
            self.open_browser(identity)
        elif identity == self.active_profile:
            if self.window_control("focus"):
                self.window_control("fullscreen")
                self.picker.window.hide()
                self.set_side_button("window-minimize-symbolic", "Minimize Chess.com")
        else:
            current = self.household.get(self.active_profile)
            if self.confirm(f"Switch from {current.name} to {selection.name}?", "Switch player",
                            "This closes the current browser. Finish any live game first."):
                if self.browser is None:
                    self.open_browser(identity)
                else:
                    self.stop_browser(identity)

    def open_browser(self, identity):
        selection = self.household.get(identity)
        if (self.browser is not None or self.offline is not None or self.restarting
                or not selection or not selection.enabled):
            return
        if self.old_browser_present():
            self.show_error("The previous browser is still closing. Try again in a moment.")
            return
        profile = self.household.browser_directory(identity)
        self.offline_error = False
        self.failed_profile = None
        try:
            self.browser = subprocess.Popen([
                "chromium", "--ozone-platform=wayland", "--start-fullscreen",
                f"--user-data-dir={profile}", "--no-first-run",
                f"--app={PLAY_URL}",
            ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            self.active_profile = identity
            self.waiting_for_window = True
            self.picker.window.hide()
            self.set_side_button("window-minimize-symbolic", "Minimize Chess.com")
        except OSError as exc:
            self.failed_profile = identity
            self.show_picker()
            self.show_error(f"Chromium could not start: {exc.strerror}")

    def choose_offline(self):
        if self.restarting or self.offline is not None or self.authenticating:
            return
        if self.browser is not None:
            if not self.confirm("Start offline play?", "Play Offline",
                                "This closes Chess.com. Finish any live game first."):
                return
            if self.browser is not None:
                self.stop_browser(None, offline=True)
                return
        self.open_offline()

    def open_offline(self):
        if self.browser is not None or self.offline is not None or self.restarting:
            return
        if self.old_browser_present():
            self.show_error("The previous browser is still closing. Try again in a moment.")
            return
        self.offline_error = False
        assets = self.share / "offline"
        policy = self.share / "offline-policy"
        if not (assets / "serve.mjs").is_file() or not (policy / "offline.json").is_file():
            self.show_error("Offline play needs the ChessBob offline files installed.")
            return
        wayland = Path(os.environ["XDG_RUNTIME_DIR"]) / os.environ["WAYLAND_DISPLAY"]
        sandbox_assets = "/tmp/chessbob-offline"
        try:
            self.offline = subprocess.Popen([
                "bwrap", "--unshare-net", "--unshare-pid", "--die-with-parent",
                "--ro-bind", "/", "/", "--proc", "/proc", "--dev", "/dev",
                "--dev-bind-try", "/dev/dri", "/dev/dri", "--tmpfs", "/dev/shm",
                "--tmpfs", "/home", "--tmpfs", "/tmp", "--tmpfs", "/run",
                "--ro-bind", str(wayland), str(wayland),
                "--ro-bind", str(assets), sandbox_assets,
                "--ro-bind", str(policy), "/etc/chromium/policies/managed",
                "--setenv", "HOME", "/tmp", "--unsetenv", "DBUS_SESSION_BUS_ADDRESS",
                "--setenv", "CHESSBOB_OFFLINE_DEVICE", "1", "--setenv", "CHESSBOB_OFFLINE_PORT", "8137",
                "--chdir", sandbox_assets, "/usr/bin/node", f"{sandbox_assets}/serve.mjs",
            ], start_new_session=True)
            self.offline_start_deadline = time.monotonic() + 15
            self.side_window.hide()
            self.render_picker()
        except OSError as exc:
            self.show_error(f"Offline play could not start: {exc.strerror}")

    def old_browser_present(self):
        if self.retired_group is not None:
            for stat in Path("/proc").glob("[0-9]*/stat"):
                try:
                    fields = stat.read_text().rsplit(") ", 1)[1].split()
                    if fields[0] not in ("Z", "X") and int(fields[2]) == self.retired_group:
                        return True
                except (OSError, IndexError, ValueError):
                    continue  # The process may exit while its record is being read.
            self.retired_group = None
        return self.window_control("find") or self.window_control("find", window=OFFLINE_WINDOW)

    def open_wifi(self):
        # Reveal the desktop panel so its local Wi-Fi menu can receive touch input.
        if self.offline is not None or self.restarting or self.authenticating:
            return
        if self.picker.window.get_visible() and not self.authorize_player(self.active_profile):
            return
        if self.browser is not None and self.window_control("find", "state:unminimized"):
            if not self.window_control("minimize"):
                self.show_error("Could not show the desktop Wi-Fi controls.")
                return
            self.set_side_button("window-restore-symbolic", "Restore Chess.com")
        self.picker.window.hide()
        try:
            process = Gio.Subprocess.new(["wfpanelctl", "netman", "menu"],
                                         Gio.SubprocessFlags.NONE)
            process.wait_check_async(None, self.report_wifi_failure)
        except GLib.Error:
            self.show_error("Open the Wi-Fi icon in the desktop panel to reconnect.")

    def report_wifi_failure(self, process, result):
        try:
            process.wait_check_finish(result)
        except GLib.Error:
            self.show_error("Open the Wi-Fi icon in the desktop panel to reconnect.")

    def window_control(self, action, *match, window=PLAY_WINDOW):
        try:
            return subprocess.run([self.wlrctl, "toplevel", action, window, *match],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                  timeout=1, check=False).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            return False

    def set_side_button(self, icon, label):
        self.side_button.set_image(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON))
        self.side_button.set_tooltip_text(label)
        self.side_button.get_accessible().set_name(label)

    def toggle_browser(self):
        if self.restarting or self.authenticating or self.offline is not None:
            return
        if self.browser is None:
            self.show_picker()
        elif self.window_control("find", "state:minimized"):
            self.choose_profile(self.active_profile)
        elif self.window_control("find") and self.window_control("minimize"):
            self.set_side_button("window-restore-symbolic", "Restore Chess.com")
            self.show_picker()

    def lock_for_standby(self):
        for window in Gtk.Window.list_toplevels():
            if isinstance(window, Gtk.Dialog) and window.get_visible():
                window.response(Gtk.ResponseType.CANCEL)
        if self.active_profile and self.household.player_has_pin(self.active_profile):
            if self.window_control("minimize"):
                self.set_side_button("window-restore-symbolic", "Restore Chess.com")
            if not self.picker.window.get_visible():
                self.show_picker()
        return GLib.SOURCE_CONTINUE

    def refresh(self):
        if self.offline is not None:
            result = self.offline.poll()
            if result is None:
                if self.picker.window.get_visible():
                    if self.window_control("find", "state:fullscreen", window=OFFLINE_WINDOW):
                        self.picker.window.hide()
                        self.window.hide()
                    elif time.monotonic() >= self.offline_start_deadline:
                        self.signal_browser_group(self.offline.pid, signal.SIGKILL)
                return GLib.SOURCE_CONTINUE
            self.retired_group = self.offline.pid
            self.signal_browser_group(self.retired_group, signal.SIGTERM)
            self.offline = None
            self.offline_error = result != 0
            self.restarting = True
            self.switch_deadline = time.monotonic() + 12
            self.window.show_all()
            self.show_picker()
        exit_code = self.browser.poll() if self.browser is not None else None
        if exit_code is not None:
            self.retired_group = self.browser.pid
            self.signal_browser_group(self.retired_group, signal.SIGTERM)
            self.failed_profile = self.active_profile if exit_code != 0 and not self.restarting else None
            self.active_profile = None
            self.browser = None
            self.waiting_for_window = False
            self.set_side_button("window-restore-symbolic", "Choose a profile")
            if not self.restarting:
                self.show_picker()
        if self.restarting and self.browser is None:
            if not self.old_browser_present():
                self.restarting = False
                next_profile, self.next_profile = self.next_profile, None
                next_offline, self.next_offline = self.next_offline, False
                if next_offline:
                    self.open_offline()
                elif next_profile:
                    self.open_browser(next_profile)
                else:
                    self.show_picker()
            elif time.monotonic() >= self.switch_deadline:
                self.restarting = False
                self.next_profile = None
                self.next_offline = False
                self.show_picker()
                self.show_error("The previous browser did not close. ChessBob left the new profile closed.")
        if self.waiting_for_window and self.window_control("find"):
            if not self.window_control("find", "state:fullscreen"):
                self.window_control("fullscreen")
            self.waiting_for_window = False
        self.play.set_sensitive(not self.restarting)
        self.restart.set_sensitive(self.browser is not None and not self.restarting)
        self.side_button.set_sensitive(not self.restarting)
        self.side_window.set_visible(self.browser is not None or not self.picker.window.get_visible())
        network, show_wifi_help = self.network_status()
        self.side_wifi.set_visible(show_wifi_help)
        state = "Closing browser" if self.restarting else "Browser open" if self.browser else "Choose a profile"
        self.status.set_text(f"{state} · {network}")
        self.render_picker()
        return GLib.SOURCE_CONTINUE

    def network_status(self):
        if not self.network.get_network_available():
            return "Network offline", True
        connectivity = self.network.get_connectivity()
        if connectivity == Gio.NetworkConnectivity.PORTAL:
            return "Network sign-in needed", True
        if connectivity in (Gio.NetworkConnectivity.LOCAL, Gio.NetworkConnectivity.LIMITED):
            return "Limited network access", True
        return "Network connected", False

    def confirm(self, title, label, detail):
        dialog = Gtk.MessageDialog(
            transient_for=self.picker.window if self.picker.window.get_visible() else self.window,
            modal=True, message_type=Gtk.MessageType.QUESTION,
            text=title, secondary_text=detail,
        )
        dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dialog.add_button(label, Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        confirmed = dialog.run() == Gtk.ResponseType.OK
        dialog.destroy()
        return confirmed

    def confirm_restart(self):
        identity = self.active_profile
        if (identity and self.authorize_player(identity)
                and self.confirm("Restart the browser?", "Restart", "An online game may still be running.")):
            self.stop_browser(identity)

    def end_session(self):
        if (self.browser is not None and self.authorize_player(self.active_profile)
                and self.confirm("End this session?", "End session",
                                 "Finish any live game before closing the browser.")):
            self.stop_browser(None)

    def stop_browser(self, next_profile, *, offline=False):
        if self.browser is None or self.restarting:
            return
        self.next_profile = next_profile
        self.next_offline = offline
        self.restarting = True
        self.switch_deadline = time.monotonic() + 12
        self.browser.terminate()
        self.show_picker()
        GLib.timeout_add_seconds(6, self.finish_stop, self.browser)

    @staticmethod
    def signal_browser_group(pid, action):
        try:
            os.killpg(pid, action)
        except ProcessLookupError:
            pass

    def finish_stop(self, browser):
        if self.restarting and (self.browser is browser or self.retired_group == browser.pid):
            self.signal_browser_group(browser.pid, signal.SIGKILL)
        return GLib.SOURCE_REMOVE

    def confirm_shutdown(self):
        if self.confirm("Shut down ChessBob?", "Shut down", "Finish any online game before powering off."):
            process = Gio.Subprocess.new(["systemctl", "poweroff"], Gio.SubprocessFlags.NONE)
            process.wait_check_async(None, self.report_shutdown_failure)

    def report_shutdown_failure(self, process, result):
        try:
            process.wait_check_finish(result)
        except GLib.Error:
            self.show_error("The desktop session could not shut down the Pi.")

    def show_error(self, message):
        dialog = Gtk.MessageDialog(
            transient_for=self.picker.window if self.picker.window.get_visible() else self.window,
            modal=True, message_type=Gtk.MessageType.ERROR,
            buttons=Gtk.ButtonsType.CLOSE, text=message,
        )
        dialog.run()
        dialog.destroy()


if __name__ == "__main__":
    os.umask(0o077)
    if not GtkLayerShell.is_supported():
        raise SystemExit("ChessBob needs a Wayland desktop with layer-shell support.")
    kiosk = Kiosk()
    Gtk.main()
