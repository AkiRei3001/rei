#!/usr/bin/python3
"""Applies the look: left panel, dark theme, wallpaper. Backs up the settings it changes first."""
import json, os, shutil, subprocess
from gi.repository import Gio, GLib

YER = os.path.dirname(os.path.realpath(__file__))
VERI = os.path.expanduser("~/.local/share")
YEDEK = f"{VERI}/rei-backup/dconf.ini"
YOLLAR = ("/org/gnome/desktop/interface/", "/org/gnome/desktop/background/", "/org/gnome/shell/extensions/dash-to-panel/")


def dconf(*a, **k):
    return subprocess.run(["dconf", *a], capture_output=True, text=True, **k).stdout


def ekranlar():
    """dash-to-panel identifies screens as 'vendor-serial'."""
    try:
        r = Gio.bus_get_sync(Gio.BusType.SESSION).call_sync("org.gnome.Mutter.DisplayConfig", "/org/gnome/Mutter/DisplayConfig",
            "org.gnome.Mutter.DisplayConfig", "GetCurrentState", None, None, 0, 3000, None).unpack()
        return [f"{m[0][1]}-{m[0][3]}" for m in r[1]]
    except GLib.Error:
        return []


if not os.path.exists(YEDEK):
    os.makedirs(os.path.dirname(YEDEK), exist_ok=True)
    with open(YEDEK, "w") as f:
        for y in YOLLAR:
            for s in dconf("dump", y).splitlines():
                f.write((f"[{y.strip('/')}]" if s == "[/]" else f"[{y.strip('/')}/{s[1:]}" if s.startswith("[") else s) + "\n")
duvar = f"{VERI}/backgrounds/rei.png"
os.makedirs(os.path.dirname(duvar), exist_ok=True)
shutil.copy(f"{YER}/wallpaper.png", duvar)
ayar = open(f"{YER}/settings.ini").read().replace("@WALLPAPER@", f"file://{duvar}")
e = ekranlar() or ["0"]        # if the screen cannot be read its index also works
ayar += "".join(f"{k}='{json.dumps({x: d for x in e})}'\n" for k, d in (("panel-positions", "LEFT"), ("panel-sizes", 34), ("panel-anchors", "MIDDLE"), ("panel-lengths", -1)))
subprocess.run(["dconf", "load", "/"], input=ayar, text=True, check=True)
s = Gio.Settings.new("org.gnome.shell")
l = s.get_strv("enabled-extensions")
s.set_strv("enabled-extensions", l + [x for x in ("dash-to-panel@jderose9.github.com", "appindicatorsupport@rgcjonas.gmail.com") if x not in l])
Gio.Settings.sync()
print("  Look applied. Your old settings:", YEDEK)
