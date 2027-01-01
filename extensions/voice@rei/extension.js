import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Clutter from 'gi://Clutter';
import GObject from 'gi://GObject';
import Shell from 'gi://Shell';
import St from 'gi://St';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';

const ARAYUZ = `<node><interface name="local.rei.Rei">
<method name="Yap"><arg type="s" direction="in"/><arg type="s" direction="out"/></method>
</interface></node>`;
const bekle = ms => new Promise(r => GLib.timeout_add(GLib.PRIORITY_DEFAULT, ms, () => { r(); return GLib.SOURCE_REMOVE; }));
const TUS = {ctrl: Clutter.KEY_Control_L, shift: Clutter.KEY_Shift_L, alt: Clutter.KEY_Alt_L, super: Clutter.KEY_Super_L,
    enter: Clutter.KEY_Return, esc: Clutter.KEY_Escape, tab: Clutter.KEY_Tab, space: Clutter.KEY_space, backspace: Clutter.KEY_BackSpace,
    delete: Clutter.KEY_Delete, up: Clutter.KEY_Up, down: Clutter.KEY_Down, left: Clutter.KEY_Left, right: Clutter.KEY_Right,
    home: Clutter.KEY_Home, end: Clutter.KEY_End, pageup: Clutter.KEY_Page_Up, pagedown: Clutter.KEY_Page_Down};
for (let i = 1; i <= 12; i++) TUS[`f${i}`] = Clutter[`KEY_F${i}`];

const SERVIS = '/org/freedesktop/systemd1/unit/rei_2eservice', SD = 'org.freedesktop.systemd1';

// On/off button in the panel: coloured wave is on, grey dots are off, blinking is starting
const Dugme = GObject.registerClass(class ReiDugme extends PanelMenu.Button {
    _init(klasor) {
        super._init(0.5, 'Rei', true);
        this._simgeler = Object.fromEntries([['acik', 'on'], ['kapali', 'off']].map(([a, f]) =>
            [a, Gio.icon_new_for_string(`${klasor}/${f}.svg`)]));
        this._simge = new St.Icon({gicon: this._simgeler.kapali, style_class: 'system-status-icon'});
        this._simge.set_pivot_point(0.5, 0.5);
        this.add_child(this._simge);
        this._simge.connect('notify::mapped', () => this._duzelt());      // the animation stops halfway if the panel moves
        this._iptal = new Gio.Cancellable();
        const yol = Gio.DBus.session;
        yol.call(SD, '/org/freedesktop/systemd1', `${SD}.Manager`, 'Subscribe', null, null, 0, -1, this._iptal,
            (o, c) => { try { o.call_finish(c); } catch {} });
        this._izle = yol.signal_subscribe(SD, 'org.freedesktop.DBus.Properties', 'PropertiesChanged', SERVIS, null, 0,
            (...a) => {
                const d = a[5].deepUnpack()[1].ActiveState;
                if (d)
                    this._goster(d.deepUnpack());
            });
        yol.call(SD, SERVIS, 'org.freedesktop.DBus.Properties', 'Get', new GLib.Variant('(ss)', [`${SD}.Unit`, 'ActiveState']),
            null, 0, -1, this._iptal, (o, c) => { try { this._goster(o.call_finish(c).recursiveUnpack()[0]); } catch {} });
        this.connect('destroy', () => {
            this._iptal.cancel();
            yol.signal_unsubscribe(this._izle);
        });
    }

    _duzelt() {
        this._simge.remove_all_transitions();
        this._simge.set_scale(1, 1);
        this._simge.opacity = 255;
    }

    _goster(durum) {
        if (durum === this._durum)
            return;
        const ilk = this._durum === undefined;
        this._durum = durum;
        const s = this._simge, acik = durum === 'active' || durum === 'activating', M = Clutter.AnimationMode;
        this.accessible_name = acik ? 'Rei is on' : 'Rei is off';
        this._duzelt();
        s.gicon = this._simgeler[acik ? 'acik' : 'kapali'];
        if (ilk || !s.mapped)
            return;
        s.set_scale(1, acik ? 0.2 : 1.6);
        s.ease({scale_y: 1, duration: 380, mode: M.EASE_OUT_BACK, onComplete: () => {
            if (this._durum === 'activating')
                s.ease({opacity: 80, duration: 500, mode: M.EASE_IN_OUT_SINE, repeatCount: -1, autoReverse: true});
        }});
    }

    vfunc_event(olay) {
        const t = olay.type();
        if ((t === Clutter.EventType.BUTTON_PRESS && olay.get_button() === 1) || t === Clutter.EventType.TOUCH_BEGIN) {
            const ac = this._durum !== 'active' && this._durum !== 'activating';
            this._goster(ac ? 'activating' : 'inactive');
            Gio.Subprocess.new([`${GLib.get_home_dir()}/.local/bin/rei`, ac ? 'ac' : 'kapat'], Gio.SubprocessFlags.NONE);
            return Clutter.EVENT_STOP;
        }
        return Clutter.EVENT_PROPAGATE;
    }
});

export default class Rei extends Extension {
    enable() {
        const seat = global.stage.context.get_backend().get_default_seat();
        this._fare = seat.create_virtual_device(Clutter.InputDeviceType.POINTER_DEVICE);
        this._klavye = seat.create_virtual_device(Clutter.InputDeviceType.KEYBOARD_DEVICE);
        this._dbus = Gio.DBusExportedObject.wrapJSObject(ARAYUZ, this);
        this._dbus.export(Gio.DBus.session, '/local/rei/Rei');
        this._dugme = new Dugme(this.path);
        Main.panel.addToStatusArea('rei', this._dugme, 0, 'right');
    }

    disable() {
        this._dugme.destroy();
        this._dugme = null;
        this._dbus.unexport();
        this._dbus = this._fare = this._klavye = null;
    }

    async YapAsync([girdi], cagri) {
        let c;
        try { c = await this._yap(JSON.parse(girdi)); } catch (e) { c = {hata: `${e}`}; }
        cagri.return_value(new GLib.Variant('(s)', [JSON.stringify(c ?? {tamam: true})]));
    }

    _pencereler() {
        const izle = Shell.WindowTracker.get_default();
        return global.display.list_all_windows().filter(w => !w.skip_taskbar)
            .sort((a, b) => b.get_user_time() - a.get_user_time()).map(w => {
                const u = izle.get_window_app(w), r = w.get_frame_rect();
                return {id: w.get_id(), baslik: w.title ?? '', uygulama: u?.get_name() ?? w.wm_class ?? '', kimlik: (u?.get_id() ?? '').replace(/\.desktop$/, ''),
                    sinif: w.wm_class ?? '', pid: w.get_pid(), odak: w.has_focus(), kucuk: w.minimized, x: r.x, y: r.y, en: r.width, boy: r.height};
            });
    }

    _tus(ad, bas) {
        const k = TUS[ad] ?? Clutter.unicode_to_keysym(ad.codePointAt(0));
        this._klavye.notify_keyval(GLib.get_monotonic_time(), k, bas ? Clutter.KeyState.PRESSED : Clutter.KeyState.RELEASED);
    }

    async _kombin(s) {
        const t = s.toLowerCase().split('+').filter(Boolean);
        for (const k of t) { this._tus(k, true); await bekle(12); }
        for (const k of t.reverse()) { this._tus(k, false); await bekle(12); }
    }

    async _yap(m) {
        const w = m.id ? global.display.list_all_windows().find(x => x.get_id() === m.id) : global.display.focus_window;
        const an = () => GLib.get_monotonic_time();
        switch (m.is) {
        case 'pencereler': return {pencereler: this._pencereler(), en: global.stage.width, boy: global.stage.height, kilitli: Main.sessionMode.isLocked};
        case 'kapat': if (!w) return {hata: 'pencere yok'}; w.delete(global.get_current_time()); return;
        case 'odakla': if (!w) return {hata: 'pencere yok'}; Main.activateWindow(w); return;
        case 'kucult': if (!w) return {hata: 'pencere yok'}; w.minimize(); return;
        case 'buyut': if (!w) return {hata: 'pencere yok'}; w.is_maximized() ? w.unmaximize() : w.maximize(); return;
        case 'ekran': {
            if (Main.sessionMode.isLocked) return {hata: 'ekran kilitli'};
            const d = Gio.File.new_for_path(m.yol), akis = d.replace(null, false, Gio.FileCreateFlags.PRIVATE | Gio.FileCreateFlags.REPLACE_DESTINATION, null);
            const cek = new Shell.Screenshot();
            await new Promise((ok, hata) => cek.screenshot(false, akis, (o, r) => { try { ok(o.screenshot_finish(r)); } catch (e) { hata(e); } }));
            akis.close(null);
            return;
        }
        case 'tikla': {
            // two separate moves: if the first is swallowed the click must not land on the old spot
            this._fare.notify_absolute_motion(an(), m.x + 2, m.y + 2); await bekle(this._isindi ? 40 : 400);      // on first use the app is just getting to know the mouse
            this._isindi = true;
            this._fare.notify_absolute_motion(an(), m.x, m.y); await bekle(80);
            const dugme = m.sag ? Clutter.BUTTON_SECONDARY : Clutter.BUTTON_PRIMARY;
            for (let i = 0; i < (m.kez ?? 1); i++) {
                this._fare.notify_button(an(), dugme, Clutter.ButtonState.PRESSED); await bekle(35);
                this._fare.notify_button(an(), dugme, Clutter.ButtonState.RELEASED); await bekle(60);
            }
            return;
        }
        case 'kaydir': {
            if (m.x !== undefined) { this._fare.notify_absolute_motion(an(), m.x, m.y); await bekle(40); }
            const yon = {asagi: Clutter.ScrollDirection.DOWN, yukari: Clutter.ScrollDirection.UP}[m.yon];
            for (let i = 0; i < (m.adim ?? 5); i++) { this._fare.notify_discrete_scroll(an(), yon, Clutter.ScrollSource.WHEEL); await bekle(25); }
            return;
        }
        case 'tus': await this._kombin(m.tus); return;
        case 'yaz': {
            const p = St.Clipboard.get_default(), T = St.ClipboardType.CLIPBOARD;
            const eski = await new Promise(r => p.get_text(T, (_, t) => r(t)));
            p.set_text(T, m.metin); await bekle(80);
            await this._kombin(/terminal|console|kitty|ptyxis/i.test(w?.wm_class ?? '') ? 'ctrl+shift+v' : 'ctrl+v');
            await bekle(250);
            if (eski) p.set_text(T, eski);
            if (m.enter) await this._kombin('enter');
            return;
        }
        }
        return {hata: 'unknown action'};
    }
}
