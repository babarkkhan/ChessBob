"""Native touchscreen profile picker and parent-only profile management."""

import time

from gi.repository import Gtk

from household import MAX_PROFILES, PIN_LENGTH


def touch_button(label, callback, height=48):
    button = Gtk.Button(label=label, height_request=height)
    button.connect("clicked", lambda _: callback())
    return button


class ProfilePicker:
    def __init__(self, choose, parents, wifi, end, offline):
        self.choose = choose
        self.view = None
        self.window = Gtk.Window(title="ChessBob — Choose a player", decorated=False)
        self.window.set_default_size(720, 420)
        self.window.connect("delete-event", self.hide_on_close)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16, halign=Gtk.Align.CENTER,
                       valign=Gtk.Align.CENTER, margin_start=24, margin_end=24)
        body.set_size_request(530, -1)
        self.window.add(body)
        heading = Gtk.Label()
        heading.set_markup('<span size="xx-large" weight="bold">Choose a player</span>')
        body.pack_start(heading, False, False, 0)
        self.status = Gtk.Label(label="Chess.com", wrap=True)
        body.pack_start(self.status, False, False, 0)
        self.grid = Gtk.Grid(column_homogeneous=True, row_homogeneous=True, column_spacing=12, row_spacing=12)
        body.pack_start(self.grid, False, False, 0)
        actions = Gtk.Box(spacing=10, halign=Gtk.Align.CENTER)
        body.pack_start(actions, False, False, 0)
        self.parents = touch_button("Parent controls", parents)
        self.offline = touch_button("Play Offline", offline)
        self.end = touch_button("End session", end)
        self.end.set_no_show_all(True)
        self.wifi = touch_button("Wi-Fi", wifi)
        for button in (self.offline, self.parents, self.wifi, self.end):
            actions.pack_start(button, False, False, 0)

    def hide_on_close(self, *_):
        self.window.hide()
        return True

    def show(self):
        self.window.fullscreen()
        self.window.show_all()
        self.window.present()

    def render(self, profiles, protected, active, failed, busy, has_pin, note):
        view = (tuple(profiles), protected, active, failed, busy, has_pin, note)
        if self.view == view:
            return
        self.view = view
        for child in self.grid.get_children():
            self.grid.remove(child)
        for index, profile in enumerate(p for p in profiles if p.enabled):
            label = profile.name
            if profile.id == active:
                label += "\nResume Chess.com"
            elif profile.id == failed:
                label += "\nReopen Chess.com"
            if profile.id in protected:
                label += "\nPIN required"
            button = touch_button(label, lambda identity=profile.id: self.choose(identity), height=86)
            button.set_sensitive(not busy)
            self.grid.attach(button, index % 2, index // 2, 1, 1)
        self.grid.show_all()
        self.status.set_text(note)
        self.parents.set_label("Parent controls" if has_pin else "Set parent PIN")
        self.parents.set_sensitive(not busy)
        self.offline.set_sensitive(not busy)
        self.wifi.set_sensitive(not busy)
        self.end.set_visible(active is not None)
        self.end.set_sensitive(not busy)


def message(parent, text):
    dialog = Gtk.MessageDialog(transient_for=parent, modal=True, message_type=Gtk.MessageType.INFO,
                               buttons=Gtk.ButtonsType.CLOSE, text=text)
    dialog.run()
    dialog.destroy()


def ask_pin(parent, title, length=PIN_LENGTH):
    dialog = Gtk.Dialog(title=title, transient_for=parent, modal=True)
    dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
    confirm = dialog.add_button("Continue", Gtk.ResponseType.OK)
    confirm.set_size_request(-1, 44)
    confirm.set_sensitive(False)
    body = dialog.get_content_area()
    body.set_spacing(8)
    body.set_border_width(12)
    prompt = Gtk.Label(label=f"Enter a {length}-digit PIN")
    body.pack_start(prompt, False, False, 0)
    progress = Gtk.Label(label=" ".join(["○"] * length), height_request=36)
    body.pack_start(progress, False, False, 0)
    grid = Gtk.Grid(column_spacing=6, row_spacing=6, column_homogeneous=True)
    body.pack_start(grid, False, False, 0)
    digits = []

    def press(key):
        if key == "Clear":
            digits.clear()
        elif key == "Back":
            if digits:
                digits.pop()
        elif len(digits) < length:
            digits.append(key)
        progress.set_text(" ".join(["●"] * len(digits) + ["○"] * (length - len(digits))))
        confirm.set_sensitive(len(digits) == length)

    for index, label in enumerate(("1", "2", "3", "4", "5", "6", "7", "8", "9", "Clear", "0", "Back")):
        button = touch_button(label, lambda key=label: press(key), height=48)
        button.set_size_request(70, -1)
        grid.attach(button, index % 3, index // 3, 1, 1)
    dialog.show_all()
    result = "".join(digits) if dialog.run() == Gtk.ResponseType.OK and len(digits) == length else None
    dialog.destroy()
    return result


def choose_pin(parent, label):
    pin = ask_pin(parent, f"Choose a new {label} PIN")
    if pin is None:
        return None
    confirmation = ask_pin(parent, f"Confirm the new {label} PIN")
    if confirmation is None:
        return None
    if pin != confirmation:
        message(parent, "The PINs did not match. Try again.")
        return None
    return pin


def authorize_pin(parent, household, title, identity=None):
    delay = household.pin_retry_seconds(identity)
    if delay:
        message(parent, f"Too many attempts. Try again in {delay} seconds.")
        return False
    length = household.parent_pin_length if identity is None else PIN_LENGTH
    pin = ask_pin(parent, title, length)
    if pin is None:
        return False
    if not household.verify_pin(pin, identity):
        message(parent, "That PIN did not match.")
        return False
    return True


def edit_profile(parent, profile, running):
    dialog = Gtk.Dialog(title="Edit profile" if profile else "Add player", transient_for=parent, modal=True)
    dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
    dialog.add_button("Save", Gtk.ResponseType.OK)
    body = dialog.get_content_area()
    body.set_spacing(8)
    body.set_border_width(14)
    name = Gtk.Entry(max_length=24, placeholder_text="Profile name", height_request=46)
    if profile:
        name.set_text(profile.name)
    enabled = Gtk.CheckButton(label="Show this profile on the picker", height_request=44)
    enabled.set_active(profile.enabled if profile else True)
    enabled.set_sensitive(not (profile and profile.id == running))
    body.pack_start(name, False, False, 0)
    body.pack_start(enabled, False, False, 0)
    dialog.show_all()
    values = (name.get_text(), enabled.get_active()) if dialog.run() == Gtk.ResponseType.OK else None
    dialog.destroy()
    return values


def manage_profiles(parent, household, active_id, on_change):
    if household.has_pin and not authorize_pin(parent, household, "Parent controls"):
        return
    if not household.has_pin or household.parent_pin_length != PIN_LENGTH:
        pin = choose_pin(parent, "parent")
        if pin is None:
            return
        try:
            household.set_pin(pin)
        except ValueError as exc:
            message(parent, str(exc))
            return
    on_change()

    dialog = Gtk.Dialog(title="Parent controls", transient_for=parent, modal=True)
    dialog.add_button("Done", Gtk.ResponseType.CLOSE)
    body = dialog.get_content_area()
    body.set_border_width(14)
    body.set_spacing(8)
    rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    body.pack_start(rows, False, False, 0)
    actions = Gtk.Box(spacing=8)
    body.pack_start(actions, False, False, 0)
    unlock_until = time.monotonic() + 120

    def authorized():
        if time.monotonic() < unlock_until:
            return True
        message(dialog, "Parent controls locked. Open them again with your PIN.")
        dialog.response(Gtk.ResponseType.CLOSE)
        return False

    def save(profile=None):
        if not authorized():
            return
        # Allow the on-screen keyboard above the name editor after parent authorization.
        parent.unfullscreen()
        parent.maximize()
        try:
            values = edit_profile(dialog, profile, active_id())
        finally:
            parent.fullscreen()
        if values is None or not authorized():
            return
        try:
            household.save_profile(values[0], profile.id if profile else None, values[1])
        except ValueError as exc:
            message(dialog, str(exc))
            return
        render()
        on_change()

    def change_pin():
        pin = choose_pin(dialog, "parent") if authorized() else None
        if pin is None or not authorized():
            return
        try:
            household.set_pin(pin)
        except ValueError as exc:
            message(dialog, str(exc))
            return
        dialog.response(Gtk.ResponseType.CLOSE)

    def change_player_pin(profile):
        pin = choose_pin(dialog, f"player ({profile.name})") if authorized() else None
        if pin is None or not authorized():
            return
        try:
            household.set_player_pin(profile.id, pin)
        except ValueError as exc:
            message(dialog, str(exc))
            return
        render()
        on_change()

    def remove_player_pin(profile):
        if not authorized():
            return
        confirm = Gtk.MessageDialog(transient_for=dialog, modal=True,
                                    message_type=Gtk.MessageType.QUESTION,
                                    text=f"Remove the PIN for {profile.name}?",
                                    secondary_text="Anyone using ChessBob can then open this profile.")
        confirm.add_button("Cancel", Gtk.ResponseType.CANCEL)
        confirm.add_button("Remove PIN", Gtk.ResponseType.OK)
        remove = confirm.run() == Gtk.ResponseType.OK
        confirm.destroy()
        if remove and authorized():
            household.set_player_pin(profile.id, None)
            render()
            on_change()

    add = touch_button("Add player", save)
    actions.pack_start(add, True, True, 0)
    actions.pack_start(touch_button("Change parent PIN", change_pin), True, True, 0)

    def render():
        for child in rows.get_children():
            rows.remove(child)
        profiles = household.profiles
        for profile in profiles:
            row = Gtk.Box(spacing=15)
            label = Gtk.Label(label=profile.name + (" (disabled)" if not profile.enabled else ""), xalign=0)
            row.pack_start(label, True, True, 0)
            row.pack_end(touch_button("Edit", lambda item=profile: save(item)), False, False, 0)
            protected = household.player_has_pin(profile.id)
            if protected:
                row.pack_end(touch_button("Remove PIN", lambda item=profile: remove_player_pin(item)),
                             False, False, 0)
            row.pack_end(touch_button("Reset PIN" if protected else "Set PIN",
                                      lambda item=profile: change_player_pin(item)), False, False, 0)
            rows.pack_start(row, False, False, 0)
        add.set_sensitive(len(profiles) < MAX_PROFILES)
        rows.show_all()

    render()
    dialog.show_all()
    dialog.run()
    dialog.destroy()
