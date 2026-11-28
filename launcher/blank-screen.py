#!/usr/bin/env python3
"""Cover every active Wayland output with black while keeping HDMI active."""

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Gdk, Gtk, GtkLayerShell


def blank_monitor(monitor):
    window = Gtk.Window(title="ChessBob idle screen")
    window.get_style_context().add_class("chessbob-blank")
    GtkLayerShell.init_for_window(window)
    GtkLayerShell.set_namespace(window, "chessbob-blank")
    GtkLayerShell.set_layer(window, GtkLayerShell.Layer.OVERLAY)
    GtkLayerShell.set_monitor(window, monitor)
    for edge in (GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.BOTTOM,
                 GtkLayerShell.Edge.LEFT, GtkLayerShell.Edge.RIGHT):
        GtkLayerShell.set_anchor(window, edge, True)
    GtkLayerShell.set_exclusive_zone(window, -1)
    GtkLayerShell.set_keyboard_mode(window, GtkLayerShell.KeyboardMode.EXCLUSIVE)
    window.connect("realize", hide_pointer)
    window.show()
    return window


def hide_pointer(window):
    cursor = Gdk.Cursor.new_for_display(window.get_display(), Gdk.CursorType.BLANK_CURSOR)
    window.get_window().set_cursor(cursor)


if __name__ == "__main__":
    if not GtkLayerShell.is_supported():
        raise SystemExit("ChessBob blanking needs a Wayland desktop with layer-shell support.")

    display = Gdk.Display.get_default()
    if display.get_n_monitors() == 0:
        raise SystemExit("No display found for ChessBob blanking.")
    style = Gtk.CssProvider()
    style.load_from_data(b".chessbob-blank { background: #000; }")
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), style,
                                             Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    windows = [blank_monitor(display.get_monitor(index))
               for index in range(display.get_n_monitors())]
    Gtk.main()
