// Launcher: a small app picker with categories that opens next to the panel button.
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import Meta from 'gi://Meta';
import Pango from 'gi://Pango';
import Shell from 'gi://Shell';
import St from 'gi://St';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

const SUTUN = 4, SATIR = 2, HUCRE_EN = 92, HUCRE_BOY = 98, SIMGE = 48;
const EN = SUTUN * HUCRE_EN, BOY = SATIR * HUCRE_BOY;
const M = Clutter.AnimationMode;

// Apps you want to place by hand: 'id.desktop': 'oyun' (games) | 'sohbet' (chat) | 'medya' (media) | 'ofis' (office) | 'sistem' (system)
const ELLE = {
    'steam.desktop': 'oyun',
    'com.github.th-ch.youtube-music.desktop': 'medya',
};
// Order matters: the first matching category wins.
const KATEGORI = [
    ['oyun', 'Games', ['Game']],
    ['sohbet', 'Chat', ['InstantMessaging', 'Chat', 'VideoConference', 'IRCClient', 'Telephony', 'Email']],
    ['medya', 'Media', ['AudioVideo', 'Audio', 'Video', 'Player', 'WebBrowser', 'Graphics', 'Photography']],
    ['ofis', 'Office', ['Office', 'Education', 'Development', 'TextEditor', 'Calendar']],
    ['sistem', 'System', []],
];

// Shorter names for the grid
const KISA = [[/^LibreOffice (?=.)/, ''], [/ (Browser|Launcher)$/, '']];
const kisa = ad => KISA.reduce((a, [r, y]) => a.replace(r, y), ad);

const duz = s => (s ?? '').toLocaleLowerCase('tr').normalize('NFKD').replace(/[\u0300-\u036f]/g, '').replace(/ı/g, 'i');

function kategori(app) {
    if (ELLE[app.get_id()])
        return ELLE[app.get_id()];
    const c = (app.get_app_info()?.get_categories() ?? '').split(';');
    // Apps that are both office and graphics, like LibreOffice Draw, go to office
    if (c.includes('Office') && !c.includes('Game'))
        return 'ofis';
    return KATEGORI.find(([, , l]) => l.some(x => c.includes(x)))?.[0] ?? 'sistem';
}

function uygulamalar() {
    const s = Shell.AppSystem.get_default();
    return s.get_installed().filter(i => i.should_show()).map(i => s.lookup_app(i.get_id())).filter(Boolean)
        .sort((a, b) => a.get_name().localeCompare(b.get_name(), 'tr'));
}

class Pencere {
    constructor(dugme, bitince) {
        this._dugme = dugme;
        this._bitince = bitince;
        this._hepsi = uygulamalar();
        this._sayfa = null;
        this._kapaniyor = false;

        this._kap = new St.Widget({reactive: true, layout_manager: new Clutter.FixedLayout()});
        this._kap.add_constraint(new Clutter.BindConstraint({source: global.stage, coordinate: Clutter.BindCoordinate.ALL}));
        Main.layoutManager.uiGroup.add_child(this._kap);
        // Outside clicks: must be a sibling of the box, not its parent, or it swallows the buttons' clicks
        const dis = new Clutter.Actor({reactive: true});
        dis.add_constraint(new Clutter.BindConstraint({source: this._kap, coordinate: Clutter.BindCoordinate.SIZE}));
        dis.connect('button-press-event', () => { this.kapat(); return Clutter.EVENT_STOP; });
        dis.connect('touch-event', (_, e) => { if (e.type() === Clutter.EventType.TOUCH_BEGIN) this.kapat(); return Clutter.EVENT_STOP; });
        this._kap.add_child(dis);

        this._kutu = new St.BoxLayout({style_class: 'secki', orientation: Clutter.Orientation.VERTICAL, reactive: true});
        this._kap.add_child(this._kutu);

        this._sekmeleriKur();
        this._sahne = new St.Widget({layout_manager: new Clutter.FixedLayout(), clip_to_allocation: true, width: EN, height: BOY, style_class: 'secki-sahne'});
        this._kutu.add_child(this._sahne);
        this._ara = new St.Entry({style_class: 'secki-ara', hint_text: 'Type to search', can_focus: true, x_expand: true,
            primary_icon: new St.Icon({icon_name: 'edit-find-symbolic', style_class: 'secki-buyutec'})});
        this._kutu.add_child(this._ara);
        this._ara.clutter_text.connect('text-changed', () => this._aramaDegisti());
        // Catch keys before the box does; stay out of the way while Japanese is being converted
        this._kap.connect('captured-event', (_, e) => e.type() === Clutter.EventType.KEY_PRESS && !Main.inputMethod._preeditVisible
            ? this._tus(e) : Clutter.EVENT_PROPAGATE);

        this._tutma = Main.pushModal(this._kap, {actionMode: Shell.ActionMode.POPUP});
        this._ara.grab_key_focus();
        this._konumla();
        this._sekmeleriDiz();
        this._sec(0, 0);
        this._ac();
    }

    // ---- tabs
    _sekmeleriKur() {
        const sayi = {};
        for (const a of this._hepsi)
            (sayi[kategori(a)] ??= []).push(a);
        this._kume = [['sik', 'Top', this._siklar()], ...KATEGORI.filter(([k]) => sayi[k]).map(([k, ad]) => [k, ad, sayi[k]])];
        this._serit = new St.Widget({layout_manager: new Clutter.FixedLayout(), width: EN, height: 34, reactive: true, style_class: 'secki-serit'});
        this._serit.connect('scroll-event', (_, e) => {
            const y = e.get_scroll_direction();
            if (y === Clutter.ScrollDirection.DOWN || y === Clutter.ScrollDirection.RIGHT) this._kaydir(1);
            else if (y === Clutter.ScrollDirection.UP || y === Clutter.ScrollDirection.LEFT) this._kaydir(-1);
            return Clutter.EVENT_STOP;
        });
        this._sekme = this._kume.map(([, ad], i) => {
            const b = new St.Button({label: ad, style_class: 'secki-sekme', track_hover: true, can_focus: false});
            b.connect('clicked', () => { this._ara.set_text(''); this._sec(i); this._ara.grab_key_focus(); });
            this._serit.add_child(b);
            return b;
        });
        this._cizgi = new St.Widget({style_class: 'secki-cizgi', height: 2});
        this._serit.add_child(this._cizgi);
        this._kutu.add_child(this._serit);
    }

    _siklar() {
        const n = SUTUN * SATIR, gorunen = new Set(this._hepsi.map(a => a.get_id()));
        const s = Shell.AppUsage.get_default().get_most_used().filter(a => gorunen.has(a.get_id()));
        return s.slice(0, n).length ? s.slice(0, n) : this._hepsi.slice(0, n);
    }

    _sekmeleriDiz() {
        const en = this._sekme.map(b => b.get_preferred_width(-1)[1]);
        const bosluk = (EN - en.reduce((a, b) => a + b, 0)) / Math.max(1, en.length - 1);
        let x = 0;
        this._yer = en.map((w, i) => {
            this._sekme[i].set_position(Math.round(x), 0);
            const y = {x: Math.round(x) + 8, en: w - 16};
            x += w + Math.min(bosluk, 24);
            return y;
        });
        this._cizgi.set_position(this._yer[0].x, 28);
        this._cizgi.width = this._yer[0].en;
    }

    _kaydir(d) {
        if (this._ara.get_text())
            this._ara.set_text('');
        this._sec((this._etkin + d + this._kume.length) % this._kume.length, d);
    }

    _sec(i, yon = Math.sign(i - this._etkin)) {
        if (i === this._etkin && !this._arama)
            return;
        this._arama = false;
        this._etkin = i;
        this._sekme.forEach((b, j) => j === i ? b.add_style_pseudo_class('checked') : b.remove_style_pseudo_class('checked'));
        this._cizgi.ease({x: this._yer[i].x, width: this._yer[i].en, opacity: 255, duration: 320, mode: M.EASE_OUT_QUINT});
        this._goster(this._kume[i][2], yon);
    }

    // ---- app page
    _goster(liste, yon) {
        const eski = this._sayfa;
        if (eski) {
            eski.reactive = false;
            eski.ease({translation_x: -yon * 60, opacity: 0, duration: yon ? 160 : 90, mode: M.EASE_OUT_QUAD, onStopped: () => eski.destroy()});
        }
        const izgara = new St.Widget({layout_manager: new Clutter.FixedLayout(), width: EN, height: Math.max(BOY, Math.ceil(liste.length / SUTUN) * HUCRE_BOY)});
        this._hucre = liste.map((a, i) => {
            const h = this._hucreYap(a);
            h.set_position((i % SUTUN) * HUCRE_EN, Math.floor(i / SUTUN) * HUCRE_BOY);
            izgara.add_child(h);
            h.opacity = 0;
            if (yon)
                h.translation_x = yon * 44;
            else
                h.translation_y = this._arama ? 0 : 14;
            const sutun = yon < 0 ? SUTUN - 1 - i % SUTUN : i % SUTUN;
            h.ease({opacity: 255, translation_x: 0, translation_y: 0, duration: this._arama ? 120 : 340,
                delay: this._arama ? 0 : (yon ? 0 : 70) + sutun * 22 + Math.min(Math.floor(i / SUTUN), SATIR) * 30, mode: M.EASE_OUT_QUINT});
            return h;
        });
        if (!liste.length)
            izgara.add_child(new St.Label({text: 'No app with that name', style_class: 'secki-bos', width: EN, y: BOY / 2 - 12}));
        this._sayfa = new St.ScrollView({width: EN, height: BOY, hscrollbar_policy: St.PolicyType.NEVER,
            vscrollbar_policy: St.PolicyType.EXTERNAL, child: new St.BoxLayout({orientation: Clutter.Orientation.VERTICAL})});
        this._sayfa.child.add_child(izgara);
        this._sahne.add_child(this._sayfa);
        this._isaret(this._arama && liste.length ? 0 : -1);
    }

    _hucreYap(app) {
        const h = new St.Button({style_class: 'secki-hucre', width: HUCRE_EN, height: HUCRE_BOY, track_hover: true, can_focus: false,
            button_mask: St.ButtonMask.PRIMARY | St.ButtonMask.MIDDLE});
        const k = new St.BoxLayout({orientation: Clutter.Orientation.VERTICAL, x_align: Clutter.ActorAlign.CENTER, y_align: Clutter.ActorAlign.CENTER});
        h._simge = app.create_icon_texture(SIMGE);
        h._simge.set({x_align: Clutter.ActorAlign.CENTER});
        h._simge.set_pivot_point(0.5, 0.6);
        const ad = new St.Label({text: kisa(app.get_name()), style_class: 'secki-ad', x_align: Clutter.ActorAlign.CENTER});
        ad.clutter_text.ellipsize = Pango.EllipsizeMode.END;
        k.add_child(h._simge);
        k.add_child(ad);
        k.add_child(new St.Widget({style_class: 'secki-nokta', x_align: Clutter.ActorAlign.CENTER,
            opacity: app.get_state() === Shell.AppState.STOPPED ? 0 : 255}));
        h.set_child(k);
        h._app = app;
        h.connect('notify::hover', () => { if (h.hover) this._isaret(this._hucre.indexOf(h)); else if (this._hucre[this._imlec] === h) this._isaret(-1); });
        h.connect('clicked', (_, d) => this._baslat(h, d === Clutter.BUTTON_MIDDLE || !!(global.get_pointer()[2] & Clutter.ModifierType.CONTROL_MASK)));
        return h;
    }

    _isaret(i) {
        this._imlec = i;
        this._hucre.forEach((h, j) => {
            const s = j === i;
            if (s === !!h._secili)
                return;
            h._secili = s;
            s ? h.add_style_pseudo_class('selected') : h.remove_style_pseudo_class('selected');
            h._simge.ease({scale_x: s ? 1.12 : 1, scale_y: s ? 1.12 : 1, duration: s ? 220 : 160, mode: s ? M.EASE_OUT_BACK : M.EASE_OUT_QUAD});
        });
        if (i >= 0) {
            const a = this._sayfa.vadjustment, y = Math.floor(i / SUTUN) * HUCRE_BOY;
            const hedef = Math.min(y, Math.max(a.value, y + HUCRE_BOY - BOY));
            if (hedef !== a.value)
                a.ease(hedef, {duration: 200, mode: M.EASE_OUT_QUAD});
        }
    }

    _baslat(h, yeni) {
        if (this._kapaniyor || !h)
            return;
        h._simge.ease({scale_x: 1.35, scale_y: 1.35, opacity: 0, duration: 200, mode: M.EASE_OUT_QUAD});
        this.kapat(90);
        if (yeni && h._app.can_open_new_window())
            h._app.open_new_window(-1);
        else
            h._app.activate();
    }

    // ---- search and keyboard
    _aramaDegisti() {
        const k = duz(this._ara.get_text()).split(/\s+/).filter(Boolean);
        if (!k.length) {
            if (this._arama) {
                const i = this._etkin;
                this._sec(i, 0);
            }
            return;
        }
        this._arama = true;
        this._sekme.forEach(b => b.remove_style_pseudo_class('checked'));
        this._cizgi.ease({opacity: 0, duration: 150, mode: M.EASE_OUT_QUAD});
        const puan = a => {
            const ad = duz(a.get_name()), i = a.get_app_info(), ek = duz([a.get_id(), i?.get_generic_name(), ...(i?.get_keywords() ?? [])].join(' '));
            if (!k.every(w => ad.includes(w) || ek.includes(w)))
                return 0;
            return ad.startsWith(k[0]) ? 4 : ad.split(/[\s:.-]+/).some(p => p.startsWith(k[0])) ? 3 : ad.includes(k[0]) ? 2 : 1;
        };
        this._goster(this._hepsi.map(a => [puan(a), a]).filter(([p]) => p).sort((a, b) => b[0] - a[0]).slice(0, SUTUN * SATIR).map(([, a]) => a), 0);
    }

    _tus(e) {
        const t = e.get_key_symbol(), n = this._hucre.length, i = this._imlec;
        const git = j => { if (n) this._isaret(Math.max(0, Math.min(n - 1, j))); return Clutter.EVENT_STOP; };
        switch (t) {
        case Clutter.KEY_Escape:
            if (this._ara.get_text()) this._ara.set_text(''); else this.kapat();
            return Clutter.EVENT_STOP;
        case Clutter.KEY_Tab: this._kaydir(1); return Clutter.EVENT_STOP;
        case Clutter.KEY_ISO_Left_Tab: this._kaydir(-1); return Clutter.EVENT_STOP;
        case Clutter.KEY_Right: return git(i + 1);
        case Clutter.KEY_Left: return git(i < 0 ? 0 : i - 1);
        case Clutter.KEY_Down: return git(i < 0 ? 0 : i + SUTUN < n ? i + SUTUN : i);
        case Clutter.KEY_Up: return git(i - SUTUN >= 0 ? i - SUTUN : i);
        case Clutter.KEY_Return: case Clutter.KEY_KP_Enter:
            this._baslat(this._hucre[i], !!(e.get_state() & Clutter.ModifierType.CONTROL_MASK));
            return Clutter.EVENT_STOP;
        }
        return Clutter.EVENT_PROPAGATE;
    }

    // ---- opening and closing
    _konumla() {
        const [, , w, h] = this._kutu.get_preferred_size(), bosluk = 10;
        const mon = this._dugme ? Main.layoutManager.findIndexForActor(this._dugme) : Main.layoutManager.primaryIndex;
        const a = Main.layoutManager.getWorkAreaForMonitor(mon);
        let x = a.x + bosluk, y = a.y + (a.height - h) / 2, px = 0, py = 0.5;
        if (this._dugme) {
            const [dx, dy] = this._dugme.get_transformed_position(), [dw, dh] = this._dugme.get_transformed_size();
            const ox = dx + dw / 2, oy = dy + dh / 2;
            x = dx + dw <= a.x + 2 ? a.x + bosluk : dx >= a.x + a.width - 2 ? a.x + a.width - w - bosluk : ox - w / 2;
            y = dy + dh <= a.y + 2 ? a.y + bosluk : dy >= a.y + a.height - 2 ? a.y + a.height - h - bosluk : oy - h / 2;
            x = Math.max(a.x + bosluk, Math.min(a.x + a.width - w - bosluk, x));
            y = Math.max(a.y + bosluk, Math.min(a.y + a.height - h - bosluk, y));
            px = Math.max(0, Math.min(1, (ox - x) / w));
            py = Math.max(0, Math.min(1, (oy - y) / h));
        }
        this._kutu.set_position(Math.round(x), Math.round(y));
        this._kutu.set_pivot_point(px, py);
    }

    _ac() {
        this._kutu.set({opacity: 0, scale_x: 0.88, scale_y: 0.88});
        this._kutu.ease({opacity: 255, duration: 160, mode: M.EASE_OUT_QUAD});
        this._kutu.ease({scale_x: 1, scale_y: 1, duration: 340, mode: M.EASE_OUT_EXPO});
    }

    kapat(gecikme = 0) {
        if (this._kapaniyor)
            return;
        this._kapaniyor = true;
        this._birak();
        this._kap.reactive = false;
        this._bitince();
        this._kutu.ease({opacity: 0, scale_x: 0.94, scale_y: 0.94, delay: gecikme, duration: 150, mode: M.EASE_IN_QUAD, onStopped: () => this.yokEt()});
    }

    _birak() {
        if (this._tutma)
            Main.popModal(this._tutma);
        this._tutma = null;
    }

    yokEt() {
        this._birak();
        this._kap?.destroy();
        this._kap = null;
    }
}

export default class Secki extends Extension {
    enable() {
        this._dugmeler = [];
        this._ayar = new Gio.Settings({schema_id: 'org.gnome.shell.keybindings'});
        Main.wm.removeKeybinding('toggle-application-view');
        Main.wm.addKeybinding('toggle-application-view', this._ayar, Meta.KeyBindingFlags.IGNORE_AUTOREPEAT,
            Shell.ActionMode.NORMAL | Shell.ActionMode.OVERVIEW | Shell.ActionMode.POPUP, () => this._degistir());
        // Super+C: bring the Claude window forward, or hide it if it is in front
        this._kisayol = this.getSettings();
        Main.wm.addKeybinding('claude-window', this._kisayol, Meta.KeyBindingFlags.IGNORE_AUTOREPEAT,
            Shell.ActionMode.NORMAL | Shell.ActionMode.OVERVIEW, () => {
                const app = Shell.AppSystem.get_default().lookup_app('local.rei.claude.desktop');
                const w = global.display.focus_window;
                if (w && app?.get_windows().includes(w) && !Main.overview.visible)
                    w.minimize();
                else
                    app?.activate();
            });
        this._eklentiId = Main.extensionManager.connect('extension-state-changed', () => this._panelBagla());
        this._panelBagla();
    }

    // dash-to-panel button: reconnects if the panel is rebuilt
    _panelBagla() {
        const p = global.dashToPanel ?? null;
        if (p !== this._panel) {
            this._panel = p;
            this._panelId = p?.connect('panels-created', () => this._dugmeBagla());
        }
        this._dugmeBagla();
    }

    _dugmeBagla() {
        for (const panel of this._panel?.panels ?? []) {
            const s = panel.showAppsIconWrapper?.realShowAppsIcon, b = s?.toggleButton;
            if (!b || this._dugmeler.some(d => d.b === b))
                continue;
            b.checked = false;
            b.toggle_mode = false;      // keep the panel's own full-screen list from opening
            const d = {b, simge: s.icon, tik: b.connect('clicked', (_, dugme) => { if (dugme !== Clutter.BUTTON_SECONDARY) this._degistir(b, s.icon); })};
            d.yok = b.connect('destroy', () => { this._dugmeler = this._dugmeler.filter(x => x !== d); });
            this._dugmeler.push(d);
        }
    }

    _degistir(b, simge) {
        if (this._pencere) {
            this._pencere.kapat();
            return;
        }
        if (Main.overview.visible) {      // close the overview first, otherwise it takes keyboard focus back
            if (!this._bekleyen) {
                this._bekleyen = Main.overview.connect('hidden', () => {
                    Main.overview.disconnect(this._bekleyen);
                    this._bekleyen = 0;
                    this._degistir(b, simge);
                });
            }
            Main.overview.hide();
            return;
        }
        const d = this._dugmeler.find(x => b ? x.b === b : x.b.mapped);
        simge = d?.simge;
        const cevir = aci => {
            if (!this._dugmeler.some(x => x === d))
                return;
            simge.set_pivot_point(0.5, 0.5);
            simge.ease({rotation_angle_z: aci, duration: 320, mode: M.EASE_OUT_BACK});
        };
        this._pencere = new Pencere(d?.b ?? null, () => { this._son = this._pencere; this._pencere = null; cevir(0); });
        cevir(45);
    }

    disable() {
        if (this._bekleyen)
            Main.overview.disconnect(this._bekleyen);
        this._bekleyen = 0;
        this._pencere?.kapat();
        this._son?.yokEt();
        this._pencere = this._son = null;
        Main.extensionManager.disconnect(this._eklentiId);
        if (this._panel && global.dashToPanel === this._panel)
            this._panel.disconnect(this._panelId);
        for (const {b, simge, tik, yok} of this._dugmeler) {
            b.disconnect(tik);
            b.disconnect(yok);
            b.toggle_mode = true;
            simge.remove_all_transitions();
            simge.rotation_angle_z = 0;
        }
        this._dugmeler = [];
        this._panel = null;
        Main.wm.removeKeybinding('toggle-application-view');
        const k = Main.overview._overview.controls;
        Main.wm.addKeybinding('toggle-application-view', this._ayar, Meta.KeyBindingFlags.IGNORE_AUTOREPEAT,
            Shell.ActionMode.NORMAL | Shell.ActionMode.OVERVIEW, k._toggleAppsPage.bind(k));
        this._ayar = null;
        Main.wm.removeKeybinding('claude-window');
        this._kisayol = null;
    }
}
