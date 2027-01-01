#!/usr/bin/python3 -I
"""Claude window: a terminal that always joins the same chat and keeps running when closed."""
import json, os, shutil, signal, sys
import gi
gi.require_version("Gdk", "3.0"); gi.require_version("Gtk", "3.0"); gi.require_version("Vte", "2.91")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango, Vte

KIMLIK = "local.rei.claude"
EV = os.path.expanduser("~")
YER = os.path.dirname(os.path.realpath(__file__))
BOYUT = os.path.join(YER, "size.json")
CWD = os.environ.get("REI_CLAUDE_DIR") or EV
ZEMIN = "#1a1a1c"
RENK = ["#2a2a2d", "#f0504c", "#9bbf7a", "#f2a05a", "#8aa4d6", "#e0709a", "#7dbdb8", "#d6d3d0",
        "#6b6b70", "#ff7a6b", "#b4d492", "#ffc07a", "#a9bfe8", "#f58fb4", "#9ad6d0", "#ffffff"]
STIL = f"""
window.claude, window.claude decoration {{ border-radius: 18px; }}
window.claude, window.claude vte-terminal, window.claude .govde {{ background-color: {ZEMIN}; }}
window.claude headerbar, window.claude headerbar:backdrop {{ background: {ZEMIN}; border: none; box-shadow: none; min-height: 36px; padding: 0 8px; border-radius: 18px 18px 0 0; }}
window.claude headerbar .title {{ font-size: 12px; font-weight: 500; color: rgba(255,255,255,.55); }}
window.claude .govde {{ padding: 4px 18px 16px 18px; border-radius: 0 0 18px 18px; }}
""".encode()


def rgba(s):
    r = Gdk.RGBA(); r.parse(s); return r


def baska_claude(benim):
    """True if the same chat is still open in another terminal: two windows must not write to one chat."""
    for p in filter(str.isdigit, os.listdir("/proc")):
        try:
            if int(p) == benim or open(f"/proc/{p}/comm").read().strip() != "claude" or os.readlink(f"/proc/{p}/cwd") != CWD:
                continue
            if open(f"/proc/{p}/stat").read().rsplit(")", 1)[1].split()[4] != "0":     # attached to a terminal
                return True
        except (OSError, IndexError):
            pass
    return False


class Uygulama(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=KIMLIK, flags=Gio.ApplicationFlags.FLAGS_NONE)
        self.w = None
        self.pid = -1
        self.bekliyor = False

    def do_activate(self):
        if self.w is None:
            self.kur()
        self.w.show_all()
        self.w.present()
        self.t.grab_focus()

    def kur(self):
        Gtk.Settings.get_default().set_property("gtk-application-prefer-dark-theme", True)
        css = Gtk.CssProvider(); css.load_from_data(STIL)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        try:
            en, boy = json.load(open(BOYUT))
        except (OSError, ValueError):
            en, boy = 1000, 720
        self.w = Gtk.ApplicationWindow(application=self, title="Claude", default_width=en, default_height=boy)
        self.w.get_style_context().add_class("claude")
        baslik = Gtk.HeaderBar(show_close_button=True, title="Claude")
        ekle = Gtk.Button.new_from_icon_name("list-add-symbolic", Gtk.IconSize.MENU)
        ekle.set_relief(Gtk.ReliefStyle.NONE)
        ekle.set_focus_on_click(False)
        ekle.set_tooltip_text("Add a picture")
        ekle.connect("clicked", self.gorsel_sec)
        baslik.pack_start(ekle)
        self.w.set_titlebar(baslik)
        self.w.connect("delete-event", self.gizle)
        t = self.t = Vte.Terminal()
        t.set_font(Pango.FontDescription("JetBrainsMono Nerd Font 11"))
        t.set_colors(rgba("#e8e4e1"), rgba(ZEMIN), [rgba(c) for c in RENK])
        t.set_color_cursor(rgba("#f0504c"))
        t.set_color_highlight(rgba("#4a2b33"))
        t.set_cursor_shape(Vte.CursorShape.IBEAM)
        t.set_cell_height_scale(1.12)
        t.set_scrollback_lines(20000)
        t.set_mouse_autohide(True)
        t.set_allow_hyperlink(True)
        t.set_audible_bell(False)
        t.match_add_regex(Vte.Regex.new_for_match(r"https?://[^\s\"'<>)\]]+", -1, 0x00000400), 0)     # PCRE2_MULTILINE
        t.connect("child-exited", self.bitti)
        t.connect("key-press-event", self.tus)
        t.connect("button-press-event", self.tikla)
        t.drag_dest_set(Gtk.DestDefaults.ALL, [], Gdk.DragAction.COPY)
        t.drag_dest_add_uri_targets()
        t.connect("drag-data-received", lambda _t, _c, _x, _y, veri, _i, _z: self.dosya_ekle(veri.get_uris()))
        kutu = Gtk.Box(); kutu.get_style_context().add_class("govde")
        kutu.pack_start(t, True, True, 0)
        self.w.add(kutu)
        self.basla()

    def basla(self):
        if baska_claude(self.pid):
            if not self.bekliyor:
                self.bekliyor = True
                self.t.feed("\r\n  \x1b[1;33mThis chat is open in another terminal.\x1b[0m\r\n\r\n"
                            "  Close Claude there (/exit) and it will continue here by itself.\r\n".encode())
                self.t.set_property("cursor-blink-mode", Vte.CursorBlinkMode.OFF)
                GLib.timeout_add(1000, self.basla)
            return True
        self.bekliyor = False
        self.t.reset(True, True)
        yol = shutil.which("claude", path=f"{EV}/.local/bin:{os.environ.get('PATH', '/usr/bin')}") or "claude"
        try:
            no = open(os.path.join(YER, "session")).read().strip()
        except OSError:
            no = ""
        kayit = f"{EV}/.claude/projects/{CWD.replace('/', '-')}/{no}.jsonl"
        komut = [yol, "--settings", json.dumps({"theme": "custom:rei"})]
        if no and os.path.exists(kayit):
            komut += ["--resume", no]
        elif CWD == EV:
            komut += ["--continue"]
        cevre = {**os.environ, "PATH": f"{EV}/.local/bin:{os.environ.get('PATH', '/usr/bin')}", "COLORTERM": "truecolor"}
        self.t.spawn_async(Vte.PtyFlags.DEFAULT, CWD, komut, [f"{k}={v}" for k, v in cevre.items()],
                           GLib.SpawnFlags.DEFAULT, None, None, -1, None, self.dogdu)
        return False

    def dogdu(self, _t, pid, hata, *_):
        self.pid = pid
        if hata:
            self.t.feed(f"\r\n  Could not start Claude: {hata.message}\r\n".encode())

    def bitti(self, _t, durum):
        if durum == 0:
            self.quit()          # /exit: the chat is saved and continues from here next time
        else:
            self.t.feed("\r\n  Claude closed unexpectedly. Press Enter to continue.\r\n".encode())
            self.pid = -1

    def gizle(self, *_):
        en, boy = self.w.get_size()
        if not self.w.is_maximized():
            json.dump([en, boy], open(BOYUT, "w"))
        if self.pid <= 0:
            return False
        self.w.hide()
        return True

    def tus(self, t, e):
        k, c = Gdk.keyval_to_lower(e.keyval), e.state & Gtk.accelerator_get_default_mod_mask()
        CTRL, SHIFT = Gdk.ModifierType.CONTROL_MASK, Gdk.ModifierType.SHIFT_MASK
        if k == Gdk.KEY_Return and self.pid <= 0 and not self.bekliyor:
            self.basla()
        elif k in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and c == SHIFT:
            t.feed_child(b"\x1b\r")          # new line
        elif c == CTRL | SHIFT and k == Gdk.KEY_c:
            t.copy_clipboard_format(Vte.Format.TEXT)
        elif c == CTRL | SHIFT and k == Gdk.KEY_v:
            if Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).wait_is_image_available():
                t.feed_child(b"\x16")        # Ctrl+V: Claude takes the picture
            else:
                t.paste_clipboard()
        elif c & CTRL and k in (Gdk.KEY_plus, Gdk.KEY_equal, Gdk.KEY_KP_Add):
            t.set_font_scale(min(2.5, t.get_font_scale() * 1.1))
        elif c & CTRL and k in (Gdk.KEY_minus, Gdk.KEY_KP_Subtract):
            t.set_font_scale(max(0.5, t.get_font_scale() / 1.1))
        elif c == CTRL and k == Gdk.KEY_0:
            t.set_font_scale(1)
        else:
            return False
        return True

    def dosya_ekle(self, adresler):
        """Pastes the file path into the input; Claude turns an image path into a picture by itself."""
        for a in adresler or []:
            yol = Gio.File.new_for_uri(a).get_path()
            if yol and self.pid > 0:
                self.t.paste_text(yol.replace("\\", "\\\\").replace(" ", "\\ ") + " ")
        self.w.present()
        self.t.grab_focus()

    def gorsel_sec(self, _d):
        s = Gtk.FileChooserNative(title="Choose a picture", transient_for=self.w, action=Gtk.FileChooserAction.OPEN,
                                  select_multiple=True)
        f = Gtk.FileFilter(); f.set_name("Pictures")
        for m in ("image/png", "image/jpeg", "image/webp", "image/gif"):
            f.add_mime_type(m)
        s.add_filter(f)
        ekran = os.path.join(GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES) or EV, "Screenshots")
        if os.path.isdir(ekran):
            s.set_current_folder(ekran)
        if s.run() == Gtk.ResponseType.ACCEPT:
            self.dosya_ekle(s.get_uris())
        s.destroy()

    def tikla(self, t, e):
        if e.button == 1 and e.state & Gdk.ModifierType.CONTROL_MASK:
            a = t.hyperlink_check_event(e) or t.match_check_event(e)[0]
            if a and a.startswith(("http://", "https://")):
                Gtk.show_uri_on_window(self.w, a, e.time)
                return True
        return False


GLib.set_prgname(KIMLIK)
GLib.set_application_name("Claude")
signal.signal(signal.SIGINT, signal.SIG_DFL)
sys.exit(Uygulama().run([]))
