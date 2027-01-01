// Vinyl: turns YouTube Music into a spinning record in the lower left corner of the desktop.
import Cairo from 'cairo';
import Clutter from 'gi://Clutter';
import Cogl from 'gi://Cogl';
import GdkPixbuf from 'gi://GdkPixbuf';
import Gio from 'gi://Gio';
import GioUnix from 'gi://GioUnix';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Pango from 'gi://Pango';
import PangoCairo from 'gi://PangoCairo';
import Soup from 'gi://Soup?version=3.0';
import St from 'gi://St';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';

const API = 'http://127.0.0.1:26538/api/v1';
const PROGRAM = 'youtube-music';
const ID = 'com.github.th-ch.youtube-music';
const M = Clutter.AnimationMode;
const EN = 560, BOY = 430;              // size of the whole piece (before scaling)
const OLCEK = 0.84;                     // size on screen: adjust it here
const R = 150, CX = 92, CY = 224;       // record: radius and centre (runs past the left edge)
const YAY = R + 26, ILK = -47, ARA = 22.5;   // song arc: radius, first angle, spacing (degrees)
const TUR = 14000;                      // one full turn (ms)
const KLASOR = `${GLib.get_user_cache_dir()}/rei/covers`;

const metin = o => (o?.runs ?? []).map(r => r.text).join('');
const simge = (ad, boy) => new St.Icon({icon_name: ad, icon_size: boy});

// Drawn with Cairo and placed as a smoothly filtered image. St's own text and pictures look jagged when tilted:
// GNOME switches them to nearest-pixel mode whenever any button animates.
const GECICI = `${GLib.get_user_runtime_dir()}/plak-${GLib.random_int()}.png`;      // two desktops must not write to the same file
function resimle(aktor, en, boy, ciz) {
    const kat = 2, yuz = new Cairo.ImageSurface(Cairo.Format.ARGB32, en * kat, boy * kat), c = new Cairo.Context(yuz);
    c.scale(kat, kat);
    ciz(c);
    c.$dispose();
    yuz.flush();
    yuz.writeToPNG(GECICI);
    const p = GdkPixbuf.Pixbuf.new_from_file(GECICI);
    const i = St.ImageContent.new_with_preferred_size(en * kat, boy * kat);
    i.set_bytes(global.stage.context.get_backend().get_cogl_context(), p.read_pixel_bytes(),
        Cogl.PixelFormat.RGBA_8888, p.width, p.height, p.rowstride);
    aktor.set_content(i);
    aktor.set_content_scaling_filters(Clutter.ScalingFilter.LINEAR, Clutter.ScalingFilter.LINEAR);
}

// Returns an image file (jpg, webp, png) as a Cairo surface cropped to a square
function yuzey(yol, boy) {
    let p = GdkPixbuf.Pixbuf.new_from_file(yol);
    const k = Math.min(p.width, p.height);
    p = p.new_subpixbuf((p.width - k) >> 1, (p.height - k) >> 1, k, k).scale_simple(boy, boy, GdkPixbuf.InterpType.BILINEAR);
    p.savev(GECICI, 'png', [], []);
    return Cairo.ImageSurface.createFromPNG(GECICI);
}

// Downloads covers and keeps them on disk
class Kapaklar {
    constructor(oturum, iptal) {
        this._oturum = oturum;
        this._iptal = iptal;
        GLib.mkdir_with_parents(KLASOR, 0o700);
        this._temizle();
    }

    _temizle() {        // keep the newest 300 covers
        const d = Gio.File.new_for_path(KLASOR), liste = [];
        const e = d.enumerate_children('standard::name,time::modified', 0, null);
        for (let b; (b = e.next_file(null));)
            liste.push([b.get_attribute_uint64('time::modified'), b.get_name()]);
        for (const [, ad] of liste.sort((a, b) => b[0] - a[0]).slice(300))
            d.get_child(ad).delete_async(0, null, null);
    }

    al(adres, boy, sonra) {
        if (!adres)
            return;
        const url = adres.replace(/=w\d+-h\d+/, `=w${boy}-h${boy}`);
        const yol = `${KLASOR}/${GLib.compute_checksum_for_string(GLib.ChecksumType.SHA1, url, -1)}`;
        const ver = () => sonra(`background-image: url("file://${yol}");`, yol);
        if (GLib.file_test(yol, GLib.FileTest.EXISTS)) {
            ver();
            return;
        }
        const ileti = Soup.Message.new('GET', url);
        if (!ileti)
            return;
        this._oturum.send_and_read_async(ileti, 0, this._iptal, (o, c) => {
            try {
                const b = o.send_and_read_finish(c);
                if (ileti.status_code !== 200)
                    return;
                Gio.File.new_for_path(yol).replace_contents(b.get_data(), null, false, 0, null);
                ver();
            } catch {}
        });
    }
}

// Talks to the app: live news over WebSocket, commands over HTTP
class Uygulama {
    constructor(haber) {
        this.iptal = new Gio.Cancellable();
        this.oturum = new Soup.Session({timeout: 0});
        this._haber = haber;
        this._baglan();
    }

    _baglan() {
        this._bekle = 0;
        this.oturum.websocket_connect_async(Soup.Message.new('GET', `${API}/ws`), null, [], 0, this.iptal, (o, c) => {
            let ws;
            try {
                ws = o.websocket_connect_finish(c);
            } catch {
                this._yeniden();
                return;
            }
            this._ws = ws;
            ws.max_incoming_payload_size = 0;
            ws.connect('message', (_w, _t, veri) => {
                try {
                    this._haber(JSON.parse(new TextDecoder().decode(veri.get_data())));
                } catch (e) {
                    logError(e, 'plak');
                }
            });
            ws.connect('closed', () => {
                this._ws = null;
                if (this.iptal.is_cancelled())
                    return;
                this._haber({type: 'KAPANDI'});
                this._yeniden();
            });
        });
    }

    _yeniden() {
        if (!this.iptal.is_cancelled() && !this._bekle)
            this._bekle = GLib.timeout_add_seconds(GLib.PRIORITY_LOW, 3, () => { this._baglan(); return GLib.SOURCE_REMOVE; });
    }

    iste(yontem, yol, govde, sonra) {
        const i = Soup.Message.new(yontem, `${API}${yol}`);
        if (govde)
            i.set_request_body_from_bytes('application/json', new GLib.Bytes(new TextEncoder().encode(JSON.stringify(govde))));
        this.oturum.send_and_read_async(i, 0, this.iptal, (o, c) => {
            try {
                const b = o.send_and_read_finish(c).get_data();
                if (sonra && i.status_code === 200)
                    sonra(JSON.parse(new TextDecoder().decode(b)));
            } catch (e) {
                if (!this.iptal.is_cancelled() && !(e instanceof GLib.Error))
                    logError(e, 'plak');
            }
        });
    }

    birak() {
        this.iptal.cancel();
        if (this._bekle)
            GLib.source_remove(this._bekle);
        this._ws?.close(1000, null);
        this.oturum.abort();
    }
}

const Parca = GObject.registerClass(class PlakParca extends St.Widget {
    _init(uyg, kapaklar) {
        super._init({style_class: 'plak-kok', width: EN, height: BOY, reactive: true, track_hover: true, clip_to_allocation: true});
        this.set_scale(OLCEK, OLCEK);
        this._uyg = uyg;
        this._kapaklar = kapaklar;
        this._sarkilar = [];
        this._hiz = this._hedef = 0;
        this._ilerleme = 0;

        // record
        this._halka = new St.DrawingArea({width: 2 * R + 24, height: 2 * R + 24, x: CX - R - 12, y: CY - R - 12});
        this._halka.connect('repaint', a => this._halkaCiz(a));
        this._disk = new St.Button({style_class: 'plak-disk', width: 2 * R, height: 2 * R, x: CX - R, y: CY - R,
            button_mask: St.ButtonMask.ONE | St.ButtonMask.THREE, accessible_name: 'Play / pause'});
        const ic = new St.Widget({width: 2 * R, height: 2 * R});
        this._disk.set_child(ic);
        this._donen = new St.Widget({x: 7, y: 7, width: 2 * R - 14, height: 2 * R - 14});
        this._donen.set_pivot_point(0.5, 0.5);
        const cizgi = new St.DrawingArea({width: 2 * R, height: 2 * R});
        cizgi.connect('repaint', a => this._cizgiCiz(a));
        ic.add_child(this._donen);
        ic.add_child(cizgi);
        this._disk.connect('clicked', (_b, d) => d === 3 ? this.pencereAc() : this._uyg.iste('POST', '/toggle-play'));
        this.add_child(this._halka);
        this._sol = new St.Widget({reactive: true, track_hover: true, width: CX + R, height: 2 * R, y: CY - R});
        this._sol.connect('notify::hover', () => {
            for (const x of [this._perde, this._tuslar])
                x.ease({opacity: this._sol.hover ? 255 : 0, duration: 220, mode: M.EASE_OUT_QUAD});
        });
        this.add_child(this._sol);
        this._disk.y = 0;
        this._sol.add_child(this._disk);

        // buttons on the record: appear when the mouse is over it
        this._perde = new St.Widget({style_class: 'plak-perde', width: 2 * R - 14, height: 2 * R - 14, x: CX - R + 7, y: 7, opacity: 0});
        this._sol.add_child(this._perde);
        this._tuslar = new St.BoxLayout({opacity: 0, style: 'spacing: 6px;'});
        const tus = (ad, boy, yol, ana) => {
            const b = new St.Button({style_class: ana ? 'plak-tus ana' : 'plak-tus', child: simge(ad, boy), y_align: Clutter.ActorAlign.CENTER});
            b.connect('clicked', () => this._uyg.iste('POST', yol));
            this._tuslar.add_child(b);
            return b;
        };
        tus('media-skip-backward-symbolic', 18, '/previous');
        this._oynat = tus('media-playback-start-symbolic', 24, '/toggle-play', true);
        tus('media-skip-forward-symbolic', 18, '/next');
        this._sol.add_child(this._tuslar);
        this._tuslar.set_position(22, R - 25);

        // small buttons in the corner
        this._ufak = new St.BoxLayout({opacity: 0, style: 'spacing: 6px;', x: EN - 126, y: BOY - 46});
        const ufak = (ad, isim, is) => {
            const b = new St.Button({style_class: 'plak-ufak', child: simge(ad, 14), accessible_name: isim});
            b.connect('clicked', is);
            this._ufak.add_child(b);
            return b;
        };
        this._kalp = ufak('emote-love-symbolic', 'Like', () => {
            this._kalp.checked = !this._kalp.checked;
            this._uyg.iste('POST', '/like');
        });
        ufak('view-fullscreen-symbolic', 'Open the app window', () => this.pencereAc());
        ufak('window-close-symbolic', 'Close the music', () => Gio.Subprocess.new(['pkill', '-TERM', '-o', '-x', PROGRAM], 0));
        this.add_child(this._ufak);

        // song arc
        this._yay = new St.Widget({width: EN, height: BOY});
        this.insert_child_below(this._yay, this._ufak);
        this._kayma = new St.Adjustment({actor: this, lower: -10, upper: 100000, page_size: 0, value: 0});
        this._kayma.connect('notify::value', () => this._diz());

        const teker = new Clutter.ScrollController({flags: Clutter.ScrollControllerFlags.SCROLL_VERTICAL | Clutter.ScrollControllerFlags.PHYSICAL_DIRECTION});
        teker.connect('scroll', (_c, _s, _k, _dx, dy) => this._teker(dy));
        this.add_action(teker);
        this.connect('notify::hover', () => this._uzerinde());
        this.connect('notify::mapped', () => {      // the timeline must be rebuilt when the layer changes
            this._donus.stop();
            if (this.mapped)
                this._donmeli();
        });
        this._donus = new Clutter.Timeline({actor: this, duration: TUR, repeat_count: -1});
        this._donus.connect('new-frame', () => this._don());
        this.connect('destroy', () => {
            this._yok = true;
            this._donus.stop();
            if (this._geri)
                GLib.source_remove(this._geri);
            this._geri = 0;
        });
    }

    _cizgiCiz(a) {
        const c = a.get_context();
        for (let r = 52; r < R - 8; r += 5) {
            c.setSourceRGBA(0, 0, 0, r % 3 ? 0.13 : 0.24);
            c.setLineWidth(1);
            c.arc(R, R, r, 0, 2 * Math.PI);
            c.stroke();
        }
        for (const y of [-0.95, Math.PI - 0.95]) {      // light reflection
            for (let i = 0; i < 8; i++) {
                const g = 0.05 + i * 0.045;
                c.setSourceRGBA(1, 1, 1, 0.014);
                c.moveTo(R, R);
                c.arc(R, R, R - 6, y - g, y + g);
                c.fill();
            }
        }
        c.setSourceRGBA(0.05, 0.05, 0.06, 0.9);
        c.arc(R, R, 13, 0, 2 * Math.PI);
        c.fill();
        c.setSourceRGBA(0.95, 0.46, 0.18, 1);
        c.arc(R, R, 4, 0, 2 * Math.PI);
        c.fill();
        c.$dispose();
    }

    _halkaCiz(a) {
        const c = a.get_context(), o = R + 12, r = R + 6;
        c.setLineWidth(3);
        c.setLineCap(1);
        // only the arc visible on screen: from the top, right, to the bottom
        const bas = -Math.PI * 0.62, son = Math.PI * 0.62;
        c.setSourceRGBA(1, 1, 1, 0.13);
        c.arc(o, o, r, bas, son);
        c.stroke();
        const n = 48, dolu = Math.round(n * this._ilerleme);
        for (let i = 0; i < dolu; i++) {        // orange to pink
            const t = i / n;
            c.setSourceRGBA(0.949 - 0.008 * t, 0.463 - 0.275 * t, 0.18 + 0.235 * t, 1);
            c.arc(o, o, r, bas + (son - bas) * t, bas + (son - bas) * (i + 1) / n);
            c.stroke();
        }
        c.$dispose();
    }

    _don() {
        const d = Math.min(this._donus.get_delta(), 100);
        this._hiz += (this._hedef - this._hiz) * Math.min(1, d / 450);     // slows down to a stop like a record
        this._donen.rotation_angle_z = (this._donen.rotation_angle_z + d * 360 / TUR * this._hiz) % 360;
        if (!this._hedef && this._hiz < 0.01) {
            this._hiz = 0;
            this._donus.stop();
        }
    }

    _donmeli() {
        this._hedef = this._caliyor && !this._ortulu ? 1 : 0;
        if (this._ortulu) {         // do not draw at all when hidden
            this._hiz = 0;
            this._donus.stop();
        } else if (this._hedef && this.mapped && !this._donus.is_playing()) {
            this._donus.start();
        }
    }

    ortulu(v) {
        if (v !== this._ortulu) {
            this._ortulu = v;
            this._donmeli();
        }
    }

    caliyor(v) {
        if (v === this._caliyor)
            return;
        this._caliyor = v;
        this._oynat.child.icon_name = v ? 'media-playback-pause-symbolic' : 'media-playback-start-symbolic';
        this._donmeli();
    }

    konum(sn) {
        if (this._yok)
            return;
        const y = this._sure ? Math.min(1, sn / this._sure) : 0;
        if (Math.round(y * 48) !== Math.round(this._ilerleme * 48)) {
            this._ilerleme = y;
            this._halka.queue_repaint();
        }
    }

    sarki(s) {
        this._sure = s.songDuration;
        if (s.videoId === this._video)
            return;
        this._video = s.videoId;
        this._kapaklar.al(s.imageSrc, 544, (_stil, yol) => {
            if (this._video !== s.videoId || this._yok)
                return;
            const eski = this._donen.get_children();
            const r = R - 7, k = new Clutter.Actor({width: 2 * r, height: 2 * r, opacity: 0});
            const y = yuzey(yol, 4 * r);
            resimle(k, 2 * r, 2 * r, c => {
                c.arc(r, r, r - 0.5, 0, 2 * Math.PI);
                c.clip();
                c.scale(0.5, 0.5);
                c.setSourceSurface(y, 0, 0);
                c.paint();
            });
            this._donen.add_child(k);
            k.ease({opacity: 255, duration: 700, mode: M.EASE_OUT_QUAD, onComplete: () => eski.forEach(x => x.destroy())});
        });
        this._uyg.iste('GET', '/like-state', null, d => { if (!this._yok) this._kalp.checked = d.state === 'LIKE'; });
        this.sirala();
    }

    sirala() {
        this._uyg.iste('GET', '/queue', null, d => {
            if (this._yok)
                return;
            const l = (d.items ?? []).map(i => i.playlistPanelVideoRenderer ??
                i.playlistPanelVideoWrapperRenderer?.primaryRenderer?.playlistPanelVideoRenderer).map((r, i) => r && {
                no: i, id: r.videoId, ad: metin(r.title), kisi: metin(r.shortBylineText), secili: !!r.selected,
                resim: r.thumbnail?.thumbnails?.at(-1)?.url,
            }).filter(Boolean);
            let simdi = l.findIndex(x => x.secili);
            if (simdi < 0)
                simdi = Math.max(0, l.findIndex(x => x.id === this._video));
            const ayni = l.length === this._sarkilar.length && l.every((x, i) => x.id === this._sarkilar[i].id);
            if (!ayni) {
                this._sarkilar.forEach(x => x.b?.destroy());
                this._sarkilar = l;
            }
            const fark = Math.abs(simdi - (this._simdi ?? simdi));
            this._simdi = simdi;
            this._sarkilar.forEach((x, i) => this._isaret(x, i === simdi));
            if (!ayni && fark > 6)
                this._kayma.value = simdi;
            if (!this._geri)        // do not pull the list away while the user is looking at it
                this._git(simdi, 700);
            this._diz();
        });
    }

    _git(n, sure) {
        this._yer = n;
        this._kayma.remove_transition('value');
        if (this.mapped)
            this._kayma.ease(n, {duration: sure, mode: M.EASE_OUT_CUBIC});
        else
            this._kayma.value = n;
    }

    _isaret(x, calan) {
        if (!x.b)
            return;
        x.calan = calan;
        this._sarkiCiz(x);
    }

    _yap(x, i) {
        x.gor = new Clutter.Actor({width: 270, height: 58});
        x.b = new St.Button({style_class: 'plak-sarki', child: x.gor, height: 58, accessible_name: `${x.ad}, ${x.kisi}`});
        x.b.set_pivot_point(0, 0.5);
        x.b.connect('clicked', () => i === this._simdi ? this._uyg.iste('POST', '/toggle-play') : this._uyg.iste('PATCH', '/queue', {index: x.no}));
        x.b.connect('notify::hover', () => this._sarkiCiz(x));
        x.b.connect('destroy', () => { x.b = null; });
        this._yay.add_child(x.b);
        if (!x.kapak) {
            this._kapaklar.al(x.resim, 96, (_stil, yol) => {
                x.kapak = yuzey(yol, 88);
                this._sarkiCiz(x);
            });
        }
        this._isaret(x, i === this._simdi);
    }

    _sarkiCiz(x) {
        if (x.b && !this._yok)
            resimle(x.gor, 270, 58, c => this._sarkiYaz(c, x));
    }

    _sarkiYaz(c, x) {
        const aile = Main.panel.get_theme_node().get_font().get_family(), uzeri = x.b.hover;
        c.save();
        c.translate(0, 7);
        for (const [mx, my, a] of [[35, 9, -Math.PI / 2], [35, 35, 0], [9, 35, Math.PI / 2], [9, 9, Math.PI]])
            c.arc(mx, my, 9, a, a + Math.PI / 2);
        c.closePath();
        c.clip();
        c.setSourceRGBA(0.16, 0.16, 0.18, 1);
        c.paint();
        if (x.kapak) {
            c.scale(0.5, 0.5);
            c.setSourceSurface(x.kapak, 0, 0);
            c.paint();
        }
        c.restore();
        const satirlar = [
            [x.ad, x.calan ? 16 : 13, x.calan ? 800 : 600, uzeri ? [1, 0.71, 0.54, 1] : [1, 1, 1, x.calan ? 1 : 0.92]],
            [x.kisi, x.calan ? 12 : 11, 400, [1, 1, 1, x.calan ? 0.72 : 0.6]],
        ];
        if (x.calan)
            satirlar.unshift(['PLAYING', 9, 700, [0.949, 0.463, 0.18, 1]]);
        const yazilar = satirlar.map(([t, boy, kalin, renk]) => {
            const l = PangoCairo.create_layout(c), f = new Pango.FontDescription();
            f.set_family(aile);
            f.set_absolute_size(boy * Pango.SCALE);
            f.set_weight(kalin);
            l.set_font_description(f);
            l.set_text(t, -1);
            l.set_width(213 * Pango.SCALE);
            l.set_ellipsize(Pango.EllipsizeMode.END);
            l.set_single_paragraph_mode(true);
            return [l, renk, l.get_pixel_size()[1]];
        });
        let y = Math.round((58 - yazilar.reduce((t, z) => t + z[2], 0)) / 2);
        for (const [l, renk, boy] of yazilar) {
            c.setSourceRGBA(0, 0, 0, 0.45);
            c.moveTo(56, y + 1);
            PangoCairo.show_layout(c, l);
            c.setSourceRGBA(...renk);
            c.moveTo(55, y);
            PangoCairo.show_layout(c, l);
            y += boy;
        }
    }

    // Places each song around the record; as the scroll value changes they all flow along the arc
    _diz() {
        const v = this._kayma.value;
        this._sarkilar.forEach((x, i) => {
            const s = i - v;
            if (s < -1 || s > 5) {
                x.b?.destroy();
                return;
            }
            if (!x.b)
                this._yap(x, i);
            const aci = ILK + s * ARA, t = aci * Math.PI / 180;
            x.b.set_position(Math.round(CX + YAY * Math.cos(t)), Math.round(CY + YAY * Math.sin(t) - 29));
            x.b.rotation_angle_z = aci * 0.42;
            const son = s < 0 ? 1 + s : s > 3 ? Math.max(0, 1 - (s - 3) * 0.62) : 1;
            x.b.opacity = 255 * son;
            const o = 1 - Math.min(1, Math.abs(s)) * 0.1;
            x.b.set_scale(o, o);
            x.b.reactive = son > 0.3;
        });
    }

    _uzerinde() {
        this._ufak.ease({opacity: this.hover ? 255 : 0, duration: 220, mode: M.EASE_OUT_QUAD});
        if (this.hover)
            this.sirala();
        this.onHover?.(this.hover);
    }

    _teker(dy) {
        const n = this._sarkilar.length;
        this._birikim = (this._birikim ?? 0) + dy;
        const d = Math.trunc(this._birikim);
        if (!d || !n)
            return;
        this._birikim = 0;
        this._git(Math.max(0, Math.min(n - 1, (this._yer ?? 0) + d)), 260);
        if (this._geri)
            GLib.source_remove(this._geri);
        this._geri = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 5000, () => {      // return to the current song after browsing
            this._geri = 0;
            this._git(this._simdi ?? 0, 700);
            return GLib.SOURCE_REMOVE;
        });
    }

    pencereAc() {
        Gio.Subprocess.new([PROGRAM], Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_SILENCE);
    }

    yokEt() {
        this._yok = true;
        this.destroy();
    }
});

// The small record in the panel
const Dugme = GObject.registerClass(class PlakDugme extends PanelMenu.Button {
    _init(klasor, tikla) {
        super._init(0.5, 'Vinyl', true);
        this._bos = new St.Icon({gicon: Gio.icon_new_for_string(`${klasor}/vinyl.svg`), style_class: 'system-status-icon'});
        this._mini = new St.Widget({style_class: 'plak-mini', visible: false,
            x_align: Clutter.ActorAlign.CENTER, y_align: Clutter.ActorAlign.CENTER});
        const k = new St.BoxLayout({x_align: Clutter.ActorAlign.CENTER, y_align: Clutter.ActorAlign.CENTER});
        k.add_child(this._bos);
        k.add_child(this._mini);
        this.add_child(k);
        this._tikla = tikla;
    }

    kapak(stil) {
        this._mini.style = stil;
        this._mini.visible = !!stil;
        this._bos.visible = !stil;
    }

    solgun(v) {
        this._mini.ease({opacity: v ? 120 : 255, duration: 300});
    }

    vfunc_event(e) {
        if (e.type() === Clutter.EventType.BUTTON_PRESS || e.type() === Clutter.EventType.TOUCH_BEGIN) {
            this._tikla(e.type() === Clutter.EventType.BUTTON_PRESS ? e.get_button() : 1);
            return Clutter.EVENT_STOP;
        }
        return Clutter.EVENT_PROPAGATE;
    }
});

export default class Plak extends Extension {
    // The demo script learns from here where to move the mouse
    Yer() {
        const orta = (a, x = 0.5, y = 0.5) => {
            const [ax, ay] = a.get_transformed_position(), [w, h] = a.get_transformed_size();
            return [Math.round(ax + w * x), Math.round(ay + h * y)];
        };
        const p = this._parca;
        return JSON.stringify({dugme: orta(this._dugme), ustte: !!this._ustte,
            ...p ? {plak: orta(p, CX / EN, CY / BOY), liste: orta(p, 0.62, CY / BOY)} : {}});
    }

    enable() {
        this._dbus = Gio.DBusExportedObject.wrapJSObject(
            '<node><interface name="local.rei.Plak"><method name="Yer"><arg type="s" direction="out"/></method></interface></node>', this);
        this._dbus.export(Gio.DBus.session, '/local/rei/Plak');
        this._uyg = new Uygulama(m => this._haber(m));
        this._kapaklar = new Kapaklar(this._uyg.oturum, this._uyg.iptal);
        this._gizli = new Set();
        this._dugme = new Dugme(this.path, d => this._tik(d));
        Main.panel.addToStatusArea('plak', this._dugme, 0, 'right');
        global.display.connectObject('window-created', (_d, w) => this._yeniPencere(w), 'workareas-changed', () => this._yerlestir(), 'restacked', () => this._ortuBak(), this);
        global.window_manager.connectObject('minimize', () => this._ortuBak(), 'unminimize', () => this._ortuBak(),
            'size-changed', () => this._ortuBak(), 'switch-workspace', () => this._ortuBak(), this);
    }

    disable() {
        this._dbus.unexport();
        GLib.unlink(GECICI);
        this._dbus = null;
        global.display.disconnectObject(this);
        global.window_manager.disconnectObject(this);
        for (const k of ['_kapan', '_bakis']) {
            if (this[k])
                GLib.source_remove(this[k]);
            this[k] = 0;
        }
        for (const d of this._gizli) {
            d.disconnectObject(this);
            d.visible = true;
        }
        this._gizli = null;
        this._uyg.birak();
        this._parcaSil();
        this._dugme.destroy();
        this._uyg = this._kapaklar = this._dugme = null;
    }

    _haber(m) {
        if (m.type === 'KAPANDI') {
            this._dugme.kapak(null);
            this._parcaKapat();
            return;
        }
        this._tepsiGizle();
        if (m.song?.videoId) {
            if (!this._parca)
                this._parcaAc();
            if (m.song.videoId !== this._video) {
                this._video = m.song.videoId;
                this._kapaklar.al(m.song.imageSrc, 96, s => this._dugme?.kapak(s));
            }
            this._parca.sarki(m.song);
        }
        // The app does not report that it is already playing at startup: if the position moves, it is playing
        const calan = m.isPlaying ?? (m.type === 'POSITION_CHANGED' && m.position === this._son + 1 ? true : undefined);
        if (m.position !== undefined)
            this._son = m.position;
        if (calan !== undefined && calan !== this._calan) {
            this._calan = calan;
            this._dugme.solgun(!calan);
        }
        if (calan !== undefined)
            this._parca?.caliyor(calan);
        if (m.position !== undefined)
            this._parca?.konum(m.position);
    }

    // The app's own tray icon would be a second music button: hide it
    _tepsiGizle() {
        for (const d of Object.values(Main.panel.statusArea)) {
            if (d?.visible && d._indicator && `${d._indicator._commandLine} ${d._indicator._appInfo?.get_id()} ${d._indicator.id}`.toLowerCase().replace(' ', '-').includes(PROGRAM)) {
                d.visible = false;
                this._gizli.add(d);
                d.connectObject('destroy', () => this._gizli.delete(d), this);
            }
        }
    }

    // Close the app's window if it appears at first start: it keeps running in the tray
    _yeniPencere(w) {
        if (this._parca)
            return;
        const bak = () => {
            if (!this._parca && w.wm_class?.includes(PROGRAM))
                w.delete(global.get_current_time());
        };
        w.get_compositor_private()?.connectObject('first-frame', bak, this);
    }

    _parcaAc() {
        this._parca = new Parca(this._uyg, this._kapaklar);
        this._parca.onHover = h => this._birakildi(h);
        this._ustte = false;
        Main.layoutManager._backgroundGroup.add_child(this._parca);
        this._yerlestir();
        this._gir();
        this._ortuBak();
    }

    _gir() {
        const p = this._parca;
        p.remove_all_transitions();
        p.set({translation_x: -EN * 0.6, opacity: 0});
        p.ease({translation_x: 0, opacity: 255, duration: 520, mode: M.EASE_OUT_CUBIC});
    }

    _parcaKapat() {
        const p = this._parca;
        this._parca = null;
        this._video = null;
        p?.ease({translation_x: -EN * 0.6, opacity: 0, duration: 350, mode: M.EASE_IN_CUBIC, onStopped: () => p.yokEt()});
    }

    _parcaSil() {
        this._parca?.yokEt();
        this._parca = this._video = null;
    }

    _yerlestir() {
        if (!this._parca || !Main.layoutManager.primaryMonitor)
            return;
        const a = Main.layoutManager.getWorkAreaForMonitor(Main.layoutManager.primaryIndex), p = this._ustte ? 12 : 0;
        this._parca.set_position(a.x + p, a.y + a.height - Math.round(BOY * OLCEK) - p);
    }

    // Do not spin for nothing while a window covers the corner
    _ortuBak() {
        if (this._bakis)
            return;
        this._bakis = GLib.timeout_add(GLib.PRIORITY_LOW, 250, () => {
            this._bakis = 0;
            const p = this._parca;
            if (p) {
                const x = p.x + CX / 2 * OLCEK, y = p.y + CY * OLCEK;
                p.ortulu(!this._ustte && global.get_window_actors().some(({meta_window: w}) => {
                    const r = w.get_frame_rect();
                    return !w.minimized && w.showing_on_its_workspace() && w.located_on_workspace(global.workspace_manager.get_active_workspace()) &&
                        r.x <= x && r.y <= y - R / 2 && r.x + r.width >= x + R && r.y + r.height >= y + R / 2;
                }));
            }
            return GLib.SOURCE_REMOVE;
        });
    }

    _tik(d) {
        if (!this._parca) {         // app is closed: start it in the background without a window
            const a = GioUnix.DesktopAppInfo.new(`${ID}.desktop`);
            if (a)
                a.launch([], global.create_app_launch_context(0, -1));
            else
                Gio.Subprocess.new([PROGRAM], Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_SILENCE);
            return;
        }
        if (d === 2)
            this._uyg.iste('POST', '/toggle-play');
        else if (d === 3)
            this._parca.pencereAc();
        else
            this._ustAl(!this._ustte);
    }

    // Raises it above the windows or puts it back on the desktop
    _ustAl(ust) {
        const p = this._parca;
        if (!p || ust === this._ustte)
            return;
        this._ustte = ust;
        if (ust)
            p.sirala();         // refresh the list
        const tasi = () => {
            if (p !== this._parca)
                return;
            if (ust) {
                Main.layoutManager._backgroundGroup.remove_child(p);
                Main.layoutManager.addTopChrome(p);
                p.add_style_class_name('ustte');
            } else {
                Main.layoutManager.removeChrome(p);
                Main.layoutManager._backgroundGroup.add_child(p);
                p.remove_style_class_name('ustte');
            }
            this._yerlestir();
            this._gir();
            this._ortuBak();
            if (ust)
                this._birakildi(false, 5000);      // goes down by itself if nobody visits
        };
        p.remove_all_transitions();
        p.ease({translation_x: -EN * 0.5, opacity: 0, duration: 180, mode: M.EASE_IN_QUAD, onStopped: tasi});
    }

    _birakildi(uzerinde, sure = 1200) {
        if (this._kapan)
            GLib.source_remove(this._kapan);
        this._kapan = 0;
        if (!uzerinde && this._ustte) {
            this._kapan = GLib.timeout_add(GLib.PRIORITY_DEFAULT, sure, () => {
                this._kapan = 0;
                this._ustAl(false);
                return GLib.SOURCE_REMOVE;
            });
        }
    }
}
