#!/usr/bin/python3 -I
"""A 15-second show for video: the record opens, songs scroll, "hello there" is typed and erased in Zen, Zen closes, the music stops.

Start it by saying "let's do the test" or with "rei demo". Option: seconds to wait first (default 3).
"""
import json, math, os, subprocess, sys, time, urllib.request
from gi.repository import Gio, GLib

YER = os.path.dirname(os.path.realpath(__file__))
API = "http://127.0.0.1:26538/api/v1"
YAZI = "hello there"
SARKILAR = ["lofi hip hop beat", "ambient study music", "chillhop instrumental", "synthwave instrumental", "jazz piano instrumental",
            "downtempo electronic", "city pop instrumental", "acoustic guitar instrumental", "deep focus music", "dream pop instrumental"]
LISTE = os.path.expanduser("~/.cache/rei/demo-list.json")
BUS = Gio.bus_get_sync(Gio.BusType.SESSION)
T0 = 0
fare = [960, 540]
geri = []                   # windows to reopen at the end


def cagri(yol, ad, *a, bekle=True):
    v = GLib.Variant("(s)", a) if a else None
    if not bekle:
        BUS.call("org.gnome.Shell", yol, *ad.rsplit(".", 1), v, None, 0, 3000, None, None)
        return None
    return json.loads(BUS.call_sync("org.gnome.Shell", yol, *ad.rsplit(".", 1), v, None, 0, 5000).unpack()[0])


def yap(bekle=True, **m):
    return cagri("/local/rei/Rei", "local.rei.Rei.Yap", json.dumps(m), bekle=bekle)


def yer():
    try:
        return cagri("/local/rei/Plak", "local.rei.Plak.Yer")
    except GLib.Error:
        return {}


def api(yol, metot="POST"):
    with urllib.request.urlopen(urllib.request.Request(API + yol, method=metot), timeout=3) as c:
        ham = c.read()
    return json.loads(ham) if ham else {}


def caliyor():
    try:
        return not api("/song", "GET").get("isPaused", True)
    except (OSError, ValueError):
        return None


def uyar(yazi):
    print(yazi, flush=True)
    subprocess.run(["notify-send", "-a", "Rei demo", "The demo did not start", yazi], check=False)


def sirada():
    try:
        return len(api("/queue", "GET").get("items", []))
    except (OSError, ValueError):
        return 0


def liste_doldur():
    """Adds songs if the queue is too short to scroll; the current song stays."""
    if sirada() >= 8:
        return
    sys.path.insert(0, YER)
    import commands as k
    try:
        idler = json.load(open(LISTE))
    except (OSError, ValueError):
        idler = []
        for s in SARKILAR:
            try:
                a = next((v for _, alt, v in k.adaylar(k.api("/search", veri={"query": s}, sure=10))
                          if not k.katla(alt).startswith(("bolum", "podcast", "oynatma", "playlist", "profil", "sanatci", "album"))), None)
            except (OSError, ValueError):
                a = None
            if a and a not in idler:
                idler.append(a)
        if len(idler) >= 8:
            os.makedirs(os.path.dirname(LISTE), exist_ok=True)
            json.dump(idler, open(LISTE, "w"))
    bos = not k.calan()
    for v in idler:
        k.api("/queue", veri={"videoId": v, "insertPosition": "INSERT_AT_END"})
        time.sleep(0.15)
        if bos:                         # there was no song at all: start the first so the record appears
            for i in range(30):
                time.sleep(0.3)
                if k.calan():
                    break
                if i % 6 == 5:
                    k.api("/play")
            bos = False
    for _ in range(20):
        if sirada() >= 8:
            break
        time.sleep(0.2)
    time.sleep(1.5)                     # let the covers download
    print("in the queue:", sirada(), "songs", flush=True)


def an(sn):
    """Waits until the given second of the show so steps always start at the same time."""
    time.sleep(max(0, T0 + sn - time.monotonic()))


def adim(ad):
    print(f"{time.monotonic() - T0:5.1f} s  {ad}", flush=True)


def git(hedef, sure):
    """Moves the mouse along a smooth curve."""
    x0, y0 = fare
    n = max(2, int(sure * 90))
    bas = time.monotonic()
    for i in range(1, n + 1):
        t = i / n
        e = t * t * (3 - 2 * t)
        x, y = x0 + (hedef[0] - x0) * e, y0 + (hedef[1] - y0) * e - math.sin(math.pi * t) * 28
        yap(False, **{"is": "kaydir", "x": round(x), "y": round(y), "yon": "asagi", "adim": 0})
        BUS.flush_sync()
        time.sleep(max(0, bas + sure * i / n - time.monotonic()))
    fare[:] = hedef


def tikla():
    yap(**{"is": "tikla", "x": fare[0], "y": fare[1]})


def pencereler():
    return yap(**{"is": "pencereler"})["pencereler"]


def zenler():
    return {p["id"] for p in pencereler() if "zen" in (p["kimlik"] + p["sinif"]).lower()}


def main():
    global T0
    try:
        bekleme = float(sys.argv[1])
    except (IndexError, ValueError):
        bekleme = 3
    # Preparation: the part that is not filmed
    if not yer():
        return uyar("The vinyl player is not loaded. Log out and back in once, then try again.")
    if caliyor() is None:
        subprocess.Popen(["youtube-music"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        for _ in range(40):
            time.sleep(0.5)
            if caliyor() is not None:
                break
        time.sleep(3)
    liste_doldur()
    if caliyor():
        api("/pause")
    subprocess.run(["fcitx5-remote", "-c"], check=False)      # "hello" breaks if Japanese input is on
    acik = [p for p in pencereler() if not p["kucuk"]]
    for p in acik:
        yap(**{"is": "kucult", "id": p["id"]})
    geri.extend(p["id"] for p in sorted(acik, key=lambda p: p["odak"]))
    eski = zenler()
    zen = os.environ.get("REI_DEMO_ZEN") or next((z for z in ("/opt/zen-browser-bin/zen-bin", "zen-browser") if os.path.exists(z)), "zen-browser")
    yap(**{"is": "kaydir", "x": fare[0], "y": fare[1], "yon": "asagi", "adim": 0})
    time.sleep(bekleme)

    T0 = time.monotonic()
    y = yer()
    adim("opening the record")
    git(y["dugme"], 0.8)
    if not yer().get("ustte"):
        tikla()
    try:
        api("/play")
    except OSError as e:
        print("could not start the music:", e, flush=True)
    an(1.8)
    y = yer()
    liste = y.get("liste") or [360, 850]
    git(liste, 0.6)
    adim("scrolling songs")
    for i, yon in enumerate(["asagi"] * 5 + ["yukari"] * 3):
        an(2.5 + i * 0.36)
        yap(False, **{"is": "kaydir", "yon": yon, "adim": 1})
        BUS.flush_sync()
    an(5.5)
    adim("opening Zen")
    ortam = {k: v for k, v in os.environ.items()}
    subprocess.Popen([zen, "--private-window", f"file://{YER}/demo.html"], env=ortam,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    git([960, 640], 0.7)
    yeni = None
    while time.monotonic() - T0 < 14 and not yeni:
        yeni = next(iter(zenler() - eski), None)
        time.sleep(0.05)
    if yeni:
        adim("Zen appeared")
        an(8.3)
        for _ in range(30):         # do not type before the page has really loaded
            p = next((p for p in pencereler() if p["id"] == yeni), None)
            if p and p["baslik"].startswith("hello"):
                break
            time.sleep(0.1)
        if p and not p["odak"]:
            yap(**{"is": "odakla", "id": yeni})
            time.sleep(0.2)
        odakta = any(p["id"] == yeni and p["odak"] for p in pencereler())
        adim("typing" if odakta else "Zen did not come forward, nothing typed")
        for h in YAZI if odakta else "":
            yap(**{"is": "tus", "tus": "space" if h == " " else h})
            time.sleep(0.06)
        time.sleep(0.6)
        adim("erasing")
        for _ in YAZI if odakta else "":
            yap(**{"is": "tus", "tus": "backspace"})
            time.sleep(0.02)
        time.sleep(0.2)
        adim("closing Zen")
        yap(**{"is": "kapat", "id": yeni})
    git(yer()["dugme"], 0.7)            # keep the record from ending up behind the window: bring it forward again
    if not yer().get("ustte"):
        tikla()
        time.sleep(0.75)
    git(yer()["plak"], 0.6)
    an(12.8)
    adim("stopping the music")
    tikla()
    time.sleep(0.5)
    if caliyor():
        api("/pause")
    an(13.6)
    git([960, 540], 0.8)
    an(15)
    adim("done")
    time.sleep(8)           # keep the chat from coming back before the recording stops


bildirim = Gio.Settings.new("org.gnome.desktop.notifications")
acikti = bildirim.get_boolean("show-banners")
bildirim.set_boolean("show-banners", False)     # no notifications in the video
Gio.Settings.sync()
try:
    main()
finally:
    for p in geri:
        try:
            yap(**{"is": "odakla", "id": p})
        except GLib.Error:
            pass
    bildirim.set_boolean("show-banners", acikti)
    Gio.Settings.sync()
