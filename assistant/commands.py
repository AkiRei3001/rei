"""Turns text into a command and runs it. Every command returns the answer to speak."""
import configparser
import difflib
import glob
import json
import os
import re
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

KOK = os.path.dirname(os.path.abspath(__file__))
MUZIK_API = "http://127.0.0.1:26538/api/v1"

# ---------------------------------------------------------------- text helpers

_KATLA = str.maketrans("çğıöşüâîû", "cgiosuaiu")
SAYILAR = {"sifir": 0, "bir": 1, "iki": 2, "uc": 3, "dort": 4, "bes": 5, "alti": 6, "yedi": 7,
           "sekiz": 8, "dokuz": 9, "on": 10, "yirmi": 20, "otuz": 30, "kirk": 40, "elli": 50,
           "altmis": 60, "yetmis": 70, "seksen": 80, "doksan": 90, "yuz": 100}


def katla(s):
    """Simplifies Turkish letters: 'Şarkıyı' -> 'sarkiyi'."""
    return s.replace("I", "ı").replace("İ", "i").lower().translate(_KATLA)


def kelimeler(metin):
    return re.findall(r"[^\W_]+", metin)


def benzer(a, b):
    return difflib.SequenceMatcher(None, a, b).ratio()


def var(k, *kokler):
    """Does any word start with (or closely resemble) one of the given stems?

    Stems of three letters or fewer must match exactly, otherwise 'ac' is found everywhere.
    """
    for w in k:
        for kok in kokler:
            if len(kok) <= 3:
                if w == kok:
                    return True
            elif w.startswith(kok) or (len(kok) >= 5 and benzer(w[:len(kok) + 1], kok) >= 0.8):
                return True
    return False


AC = ("ac", "acar", "acsana", "acsene", "acarmisin", "acin", "acalim", "baslat", "calistir")


def sayi_bul(k):
    for w in k:
        if w.isdigit():
            return int(w)
    kalan = [w for w in k if w != "yuzde"]
    toplam, bulundu = 0, False
    for w in kalan:
        if w in SAYILAR:
            toplam, bulundu = toplam + SAYILAR[w], True
    return toplam if bulundu else None


def calistir(*arg, **kw):
    return subprocess.run(arg, capture_output=True, text=True, timeout=kw.pop("timeout", 10), **kw)


def arkada(*arg):
    """Starts an independent process that survives the assistant."""
    subprocess.run(["systemd-run", "--user", "--collect", "--quiet", "--slice=app.slice",
                    "-p", "KillMode=process", *arg],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False, timeout=10)


# ---------------------------------------------------------------- music

def api(yol, metot="POST", veri=None, sure=6):
    govde = json.dumps(veri).encode() if veri is not None else None
    ist = urllib.request.Request(MUZIK_API + yol, data=govde, method=metot,
                                 headers={"Content-Type": "application/json"} if govde else {})
    with urllib.request.urlopen(ist, timeout=sure) as c:
        ham = c.read()
    return json.loads(ham) if ham else None


def muzik_acik():
    try:
        api("/song", "GET", sure=2)
        return True
    except urllib.error.HTTPError:
        return True
    except OSError:
        return False


def muzik_hazirla():
    if muzik_acik():
        return True
    arkada("youtube-music")
    for _ in range(40):
        time.sleep(0.5)
        if muzik_acik():
            for _ in range(16):     # the player is ready a few seconds after the API
                time.sleep(0.5)
                if calan():
                    break
            time.sleep(1.5)
            return True
    return False


def calan():
    try:
        s = api("/song", "GET") or {}
    except (OSError, ValueError):
        return None
    return s if s.get("title") else None


def video_bul(d):
    """Finds the id of the first playable video in a search response."""
    if isinstance(d, dict):
        we = d.get("watchEndpoint")
        if isinstance(we, dict) and we.get("videoId"):
            return we["videoId"]
        d = list(d.values())
    if isinstance(d, list):
        for x in d:
            v = video_bul(x)
            if v:
                return v
    return None


_KOTU = ("live", "canli", "cover", "remix", "karaoke", "lyrics", "reaction", "instrumental", "piano",
         "sped", "slowed", "ライブ", "カラオケ", "nightcore", "8d", "loop", "saat", "hour",
         "orchestral", "orkestra", "version", "versiyon", "versi", "raw", "原曲", "歌ってみた", "tribute", "1080p", "interlude",
         "layered", "tour", "acoustic", "akustik", "session", "concert", "konser", "extended")


def _yazi(o):
    return "".join(r.get("text", "") for r in (o or {}).get("runs", []))


def adaylar(d):
    """Yields the (title, subtitle, videoId) results of a search response in order."""
    if isinstance(d, dict):
        for tur in ("musicCardShelfRenderer", "musicResponsiveListItemRenderer"):
            r = d.get(tur)
            if r:
                if tur == "musicCardShelfRenderer":
                    satir = [_yazi(r.get("title")), _yazi(r.get("subtitle"))]
                else:
                    satir = [_yazi(c.get("musicResponsiveListItemFlexColumnRenderer", {}).get("text"))
                             for c in r.get("flexColumns", [])]
                video = video_bul(r)
                if video and satir:
                    yield satir[0], " • ".join(satir[1:]), video
                if tur == "musicResponsiveListItemRenderer":
                    return
        d = list(d.values())
    if isinstance(d, list):
        for x in d:
            yield from adaylar(x)


def sarki_sec(sorgu, d):
    """Picks the best result for the query; prefers the original recording by the right artist."""
    q = [katla(w) for w in kelimeler(sorgu)]
    en, secilen = -9, None
    for sira, (baslik, alt, video) in enumerate(adaylar(d)):
        a, b = katla(alt), katla(baslik)
        if re.match(r"(bolum|podcast|episode|oynatma|playlist|profil|sanatci|liste)", a):
            continue
        alanlar = [x.strip() for x in alt.split("•")]
        kisi = [katla(w) for x in alanlar[:2] for w in kelimeler(x)
                if katla(x) not in ("sarki", "video", "single", "song", "album")]
        hepsi = set(kelimeler(b)) | set(kelimeler(a))
        puan = 2 * sum(w in hepsi for w in q) / max(len(q), 1)
        puan += 1.0 if kisi and all(w in q for w in kisi) else -0.4 if not any(w in q for w in kisi) else 0
        kalan = " ".join(w for w in q if w not in kisi)
        if kalan:
            puan += benzer(kalan, " ".join(kelimeler(re.sub(r"[(\[].*?[)\]]", "", b))))
        puan += 0.3 if a.startswith(("sarki", "song")) else 0.2 if a.startswith("single") else 0
        ek = set(kelimeler(b))
        puan -= 1.5 if any(k_ in ek or (ord(k_[0]) > 127 and k_ in b) for k_ in _KOTU if k_ not in q) else 0
        puan -= sira * 0.01
        if puan > en:
            en, secilen = puan, (baslik, video)
    return secilen


def muzik_ac():
    if not muzik_hazirla():
        return "YouTube Music açılmadı."
    api("/play")
    for _ in range(12):
        time.sleep(0.5)
        s = calan()
        if s and not s.get("isPaused"):
            return "Müzik açık."
    return "YouTube Music açık ama çalacak bir şarkı seçili değil. Bir şarkı adı söyle."


def muzik_ara(sorgu, dil="en"):
    if not muzik_hazirla():
        return "YouTube Music açılmadı." if dil == "tr" else "YouTube Music did not open."
    sonuc = api("/search", veri={"query": sorgu}, sure=15)
    secim = sarki_sec(sorgu, sonuc)
    video = secim[1] if secim else video_bul(sonuc)
    if not video:
        return f"{sorgu} için bir şey bulamadım." if dil == "tr" else f"I found nothing for {sorgu}."
    for _ in range(2):              # the first request can get lost when the app has just opened
        bos = calan() is None
        api("/queue", veri={"videoId": video, "insertPosition": "INSERT_AFTER_CURRENT_VIDEO"})
        if bos:
            time.sleep(1.2)
        else:
            for _ in range(12):     # skip only if it really joined the queue, otherwise the old next song plays
                if video in json.dumps(api("/queue", "GET")):
                    break
                time.sleep(0.1)
            api("/next")
        for i in range(25):         # check that it really started playing
            time.sleep(0.2)
            c = calan()
            if c and c.get("videoId") == video and not c.get("isPaused"):
                return f"{c['title']}, {c.get('artist', '')} " + ("açılıyor." if dil == "tr" else "now playing.")
            if c and c.get("isPaused") and i % 5 == 4:
                api("/play")
    return "ERROR: the song was found but did not start. Tell the user briefly, do not call the same tool again."


def muzik_komut(yol, cevap, dil="tr"):
    if not muzik_acik():
        return {"tr": "Müzik şu an açık değil.", "ja": "今、音楽ついてないよ。", "en": "No music is on right now."}[dil]
    api(yol)
    return cevap


# ---------------------------------------------------------------- system

def ses_ayarla(k, dil="tr"):
    hedef = "@DEFAULT_AUDIO_SINK@"
    n = sayi_bul(k)
    if var(k, "sessiz", "sustur"):
        calistir("wpctl", "set-mute", hedef, "1")
        return ""
    calistir("wpctl", "set-mute", hedef, "0")
    if n is not None:
        n = min(n, 100)
        calistir("wpctl", "set-volume", hedef, f"{n}%")
        return f"Ses yüzde {n}."
    if var(k, "kis", "azalt", "dusur", "indir"):
        calistir("wpctl", "set-volume", hedef, "10%-")
        return {"tr": "Kıstım.", "ja": "下げたよ。", "en": "Turned it down."}[dil]
    calistir("wpctl", "set-volume", "-l", "1.0", hedef, "10%+")
    return {"tr": "Açtım.", "ja": "上げたよ。", "en": "Turned it up."}[dil]


def parlaklik(k):
    yol = "/sys/class/backlight/intel_backlight"
    azami = int(open(f"{yol}/max_brightness").read())
    simdi = int(open(f"{yol}/brightness").read()) * 100 / azami
    n = sayi_bul(k)
    if n is None:
        n = simdi - 15 if var(k, "kis", "azalt", "dusur", "indir") else simdi + 15
    n = round(max(5, min(n, 100)))
    r = calistir("busctl", "call", "org.freedesktop.login1", "/org/freedesktop/login1/session/auto",
                 "org.freedesktop.login1.Session", "SetBrightness", "ssu", "backlight",
                 "intel_backlight", str(azami * n // 100))
    return f"Parlaklık yüzde {n}." if r.returncode == 0 else "Parlaklığı değiştiremedim."


def pil():
    yol = glob.glob("/sys/class/power_supply/BAT*")[0]
    sarj = open(f"{yol}/status").read().strip() in ("Charging", "Full", "Not charging")
    return f"Pil yüzde {open(f'{yol}/capacity').read().strip()}, şarj {'takılı' if sarj else 'takılı değil'}."


def saat():
    return time.strftime("Saat %H:%M.")


def tarih():
    aylar = "Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık".split()
    gunler = "Pazartesi Salı Çarşamba Perşembe Cuma Cumartesi Pazar".split()
    t = time.localtime()
    return f"Bugün {t.tm_mday} {aylar[t.tm_mon - 1]} {gunler[t.tm_wday]}."


# ---------------------------------------------------------------- apps

TAKMA_AD = {"tarayici": "zen", "internet": "zen", "terminal": "org.gnome.Terminal",
            "dosyalar": "org.gnome.Nautilus", "ayarlar": "org.gnome.Settings",
            "hesap makinesi": "org.gnome.Calculator", "kod": "code-oss"}


def uygulamalar():
    """{simplified name: desktop id}"""
    sonuc = {}
    for d in ("/usr/share/applications", os.path.expanduser("~/.local/share/applications")):
        for yol in glob.glob(f"{d}/*.desktop"):
            c = configparser.ConfigParser(interpolation=None, strict=False)
            try:
                c.read(yol, encoding="utf-8")
                g = c["Desktop Entry"]
            except (configparser.Error, KeyError, UnicodeDecodeError):
                continue
            if g.get("NoDisplay", "").lower() == "true" or g.get("Type") != "Application":
                continue
            kimlik = os.path.basename(yol)[:-8]
            for ad in {g.get("Name", ""), g.get("Name[tr]", "")} - {""}:
                sonuc[katla(ad)] = kimlik
    return sonuc


def uygulama_bul(k):
    """'zen tarayicisini ac' -> ('zen', id). None if unsure."""
    aday = [w for w in k if w not in AC and w not in ("bana", "lutfen", "uygulamasini", "programini", "bir")]
    if not aday or len(aday) > 4:
        return None
    soz = " ".join(aday)
    liste = uygulamalar()
    for ad, kimlik in TAKMA_AD.items():
        if soz.startswith(ad[:max(5, len(ad) - 2)]) and kimlik in liste.values():
            return ad, kimlik
    if var(aday, "tarayici") and "zen" in liste.values():
        return "zen", "zen"
    en = (0, None, None)
    for ad, kimlik in liste.items():
        ilk = ad.split()[0]
        puan = max(benzer(soz, ad), benzer(aday[0], ad), benzer(aday[0], ilk) - 0.02)
        if aday[0].startswith(ad) or (len(ilk) >= 3 and aday[0].startswith(ilk)):
            puan = max(puan, 0.95)
        if puan > en[0]:
            en = (puan, ad, kimlik)
    return en[1:] if en[0] >= 0.75 else None


# ---------------------------------------------------------------- web and typing

SITELER = {"gmail": "https://mail.google.com", "youtube": "https://www.youtube.com", "google": "https://www.google.com",
           "whatsapp": "https://web.whatsapp.com", "instagram": "https://www.instagram.com",
           "twitter": "https://x.com", "github": "https://github.com", "gemini": "https://gemini.google.com",
           "claude": "https://claude.ai", "chatgpt": "https://chatgpt.com", "netflix": "https://www.netflix.com",
           "reddit": "https://www.reddit.com", "wikipedia": "https://tr.wikipedia.org",
           "ceviri": "https://translate.google.com", "translate": "https://translate.google.com",
           "harita": "https://www.google.com/maps", "maps": "https://www.google.com/maps",
           "takvim": "https://calendar.google.com", "drive": "https://drive.google.com"}
ARAMA = {"google": "https://www.google.com/search?q=", "youtube": "https://www.youtube.com/results?search_query=",
         "maps": "https://www.google.com/maps/search/", "wikipedia": "https://tr.wikipedia.org/w/index.php?search="}


def url_ac(url):
    if not re.match(r"https?://[^\s]+$", url):
        return "invalid address"
    arkada("zen-browser", url)
    threading.Thread(target=_zen_one, daemon=True).start()
    return "page opened"


def zen_mi(p):
    return p["kimlik"].lower().startswith("zen") or p["sinif"].lower().startswith("zen")


def _zen_one():
    """The page opens as a new tab in Zen; brings Zen forward if it is behind or minimised."""
    import screen as goz
    try:
        for _ in range(16):
            time.sleep(0.5)
            z = [p for p in goz.yap("pencereler")["pencereler"] if zen_mi(p) and "Little Zen" not in p["baslik"]]
            if z:
                if not any(p["odak"] for p in z):
                    goz.yap("odakla", id=z[0]["id"])
                return
    except Exception as e:
        print("could not bring Zen forward:", e, flush=True)


def acik_pencereler():
    """So that Rei knows what is open: app names only, not titles."""
    import screen as goz
    try:
        p = goz.yap("pencereler")["pencereler"]
    except Exception:
        return ""
    return ", ".join(x["uygulama"] + (" (small separate window)" if "Little Zen" in x["baslik"] else "") +
                     (" (in front)" if x["odak"] else " (minimised)" if x["kucuk"] else "") for x in p) or "none"


def web_ara(sorgu, yer="google"):
    return url_ac(ARAMA.get(yer, ARAMA["google"]) + urllib.parse.quote_plus(sorgu))


def site_bul(k):
    for w in k:
        for ad in SITELER:
            if w == ad or (len(ad) >= 5 and w.startswith(ad)):
                return ad
    return None


SEKME_SOK = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "rei-tabs.sock")
SEKME_SOZ = {   # action: (Turkish, Japanese, English)
    "kapat": ("Kapattım.", "閉じたよ。", "Closed it."), "geri_ac": ("Geri açtım.", "また開いたよ。", "Reopened it."),
    "yeni": ("Yeni sekme açtım.", "新しいタブ開いたよ。", "New tab's open."), "sonraki": ("Geçtim.", "切り替えたよ。", "Switched."),
    "onceki": ("Geçtim.", "切り替えたよ。", "Switched."), "sec": ("Geçtim.", "切り替えたよ。", "Switched."),
    "yenile": ("Yeniledim.", "更新したよ。", "Refreshed."), "geri": ("Geri döndüm.", "戻ったよ。", "Went back.")}
DIL_SIRA = {"tr": 0, "ja": 1, "en": 2}


def sekme_iste(is_, ara=""):
    """Sends an action to the Zen extension. None without a connection."""
    try:
        with socket.socket(socket.AF_UNIX) as c:
            c.settimeout(7)
            c.connect(SEKME_SOK)
            c.sendall(json.dumps({"is": is_, "ara": ara}).encode() + b"\n")
            return json.loads(c.makefile().readline())
    except (OSError, ValueError):
        pass
    import screen as goz
    try:
        return goz.zen_tus(is_, ara)
    except goz.Bagli_degil:
        return None


def oyunlar():
    """{simplified name: Steam id}"""
    r = {}
    for y in glob.glob(os.path.expanduser("~/.local/share/Steam/steamapps/appmanifest_*.acf")):
        m = re.search(r'"name"\s+"([^"]+)"', open(y, encoding="utf-8", errors="ignore").read())
        if m and not re.match(r"Proton|Steam", m[1]):
            r[katla(m[1])] = re.search(r"_(\d+)\.acf", y)[1]
    return r


OYUN_AD = {"マインクラフト": "minecraft", "マイクラ": "minecraft"}      # Japanese name of a game: word in its Steam name


def oyun_ac(ad):
    a = katla(ad).strip()
    a = next((v for x, v in OYUN_AD.items() if a.replace("・", "").startswith(x)), a)
    en = max(((1.0 if len(a) >= 4 and a in o else benzer(a, o), o, n) for o, n in oyunlar().items()), default=(0, "", ""))
    if en[0] < 0.6:
        return "no such game is installed"
    arkada("steam", f"steam://rungameid/{en[2]}")
    return f"{en[1]} launched"


KAPAT_SOZ = {"closed": ("Kapattım.", "閉じたよ。", "Closed."), "yok": ("Açık bir pencere bulamadım.", "開いてるウィンドウ、見つからなかった。", "I couldn't find that open."),
             "asking": ("Kapatmayı denedim ama uygulama bir şey soruyor, bir bak.", "閉じようとしたけど、アプリが何か聞いてるみたい。", "I tried, but the app is asking something.")}


def pencere_kapat(ad="", dil="tr"):
    import screen as goz
    try:
        return KAPAT_SOZ[goz.kapat(ad)][DIL_SIRA[dil]]
    except goz.Bagli_degil:
        return ("Masaüstü eklentim açık değil, oturumu bir kez kapatıp aç.", "デスクトップの拡張がまだ動いてないの。一度ログアウトしてね。",
                "My desktop extension isn't running yet. Log out and in once.")[DIL_SIRA[dil]]


def sekme(is_, ara="", dil="tr"):
    i, r = DIL_SIRA[dil], sekme_iste(is_, ara)
    if r is None:
        return ("Zen'e bağlanamadım, eklentim açık olmayabilir.", "Zenに繋がらないみたい。拡張機能、オフかも。",
                "I can't reach Zen, my extension might be off.")[i]
    if r.get("hata"):
        return ("Öyle bir sekme bulamadım.", "そのタブ、見つからなかった。", "Couldn't find that tab.")[i]
    return SEKME_SOZ[is_][i]


def yabanci(metin, dil):
    """Common Japanese and English commands that run without waiting for Gemini. Otherwise None."""
    m, i = metin.lower().strip(" 。、！!?？."), DIL_SIRA[dil]
    site = next((a for a in SITELER if a in m), "")
    if dil == "ja":
        # read polite, long phrasing as a short order: "ゼンブラウザは閉じてほしいんですよ" -> "zenは閉じて"
        m = re.sub(r"^(ねえ|ねぇ|えっと|えーと|じゃあ|では|はい|ちょっと|あの)[、,\s]*", "", m)
        m = re.sub(r"(て|で)(ほしい|欲しい|もらえる|もらえます|くれる|くれない|くれます|ください|下さい|ちょうだい)?(んです|んだ|です|のです)?(けど|か)?[よねなさ]*$", r"\1", m)
        m = re.sub(r"(ゼン|レン|禅|全|前|zen)[\s・]?(の)?(ブラ[ウーッ]*[ザサ]ー?|バー?[ウ]?ザー?|browser)", "zen", m)
        if re.search(r"黙って|だまって|静かにして|しずかにして|うるさい", m):
            return "iptal", lambda: ""
        if re.fullmatch(r"(zen|ブラウザー?)(を|も)?(開い|ひらい|い|つけ|起動し|出し)て", m):
            return "uygulama: zen", lambda: arkada("gtk-launch", "zen") or "Zen開くね。"
        if re.fullmatch(r"(前|まえ|さっき)の(曲|音楽|歌)(に)?(して|戻して|もどして|かけて)?", m):
            return "previous", lambda: muzik_komut("/previous", "戻したよ。", dil)
        if re.fullmatch(r"(音楽|曲|歌)?(を|の)?(再開(して)?|続けて|つづけて|続きかけて)", m):
            return "devam", lambda: muzik_komut("/play", "はーい。", dil)
        kapat, tab = re.search(r"閉じ|とじて|消して", m), re.search(r"タブ|ページ", m)
        yeni, geri = re.search(r"新しいタブ", m), re.search(r"(もう一度|もう一回|また|さっき).*(開|ひら)", m)
        sonra = re.fullmatch(r"(次|つぎ)(の曲|の音楽|の歌)?(にして|お願い|おねがい|かけて)?|(曲|音楽|歌)(を)?(変えて|かえて|スキップして?)|スキップ(して)?", m)
        dur = re.fullmatch(r"(音楽|曲|歌)(を)?(止めて|とめて|ストップ|消して)|(止めて|とめて|ストップ)", m)
        sonraki_tab, onceki_tab = re.search(r"次のタブ", m), re.search(r"前のタブ", m)
        ac_ = re.fullmatch(r".{0,12}(開い|開け|ひらい)(て|てくれる|てほしい|てください|てちょうだい)?", m)
        ses_ = re.search(r"音量|ボリューム|音(を)?(もっと|少し|ちょっと)?(上げ|あげ|下げ|さげ|大きく|小さく)", m) and re.search(r"(?P<a>上げ|あげ|大きく|アップ)|下げ|さげ|小さく|ダウン", m)
    else:
        kapat, tab = re.search(r"\bclose\b", m), re.search(r"\b(tab|page)\b", m)
        yeni, geri = re.search(r"\bnew tab\b", m), re.search(r"\breopen\b", m)
        sonra = re.fullmatch(r"(next|skip)( (this )?(song|track|one))?|change (the )?(song|music)", m)
        dur = re.fullmatch(r"(stop|pause)( (the )?(music|song))?", m)
        sonraki_tab, onceki_tab = re.search(r"\bnext tab\b", m), re.search(r"\bprevious tab\b", m)
        ac_ = re.fullmatch(r"(please |can you )?open (up )?(my |the )?\w+( please)?", m)
        ses_ = re.fullmatch(r"(turn |make )?(the )?(volume |music |it )?((?P<a>up|louder)|down|quieter)( (the )?(volume|music))?( please)?", m)
    is_ = ("sonraki" if sonraki_tab else "onceki" if onceki_tab else "geri_ac" if geri and (tab or site) else
           "yeni" if yeni else "kapat" if kapat and (tab or site) else None)
    if is_:
        return f"sekme {is_}", lambda: sekme(is_, site if is_ == "kapat" else "", dil)
    if kapat and dil == "ja" and "じゃな" not in m and (a := re.fullmatch(r"(全部|ぜんぶ|全て|すべて|全|この(?:ウィンドウ|アプリ|画面)|.{2,14}?)(?:を|は|も)?(?:全部)?(?:閉じ|とじ)(?:て|てくれる|てほしい|てください|ちゃって)?", m)):
        ad = "" if a[1].startswith("この") else "hepsi" if re.match(r"全|ぜんぶ|すべて", a[1]) and "ブラウザ" not in a[1] else re.sub(r"^全(部の)?", "", a[1])
        return f"pencere kapat: {ad}", lambda: pencere_kapat(ad, dil)
    if dil == "en" and (a := re.fullmatch(r"(?:please )?close (?:the |my )?(.+?)(?: app| window)?(?: please)?", m)):
        ad = "hepsi" if a[1] in ("everything", "all", "all windows") else "" if a[1] in ("this", "it", "window") else a[1]
        return f"pencere kapat: {ad}", lambda: pencere_kapat(ad, dil)
    if site and ac_:
        return f"site: {site}", lambda: url_ac(SITELER[site]) and ("", f"{site.capitalize()}開くね。", f"Opening {site.capitalize()}.")[i]
    if ses_:
        return "ses", lambda: ses_ayarla(["artir" if ses_.group("a") else "kis"], dil)
    if sonra:
        return "sonraki", lambda: muzik_komut("/next", ("", "変えたよ。", "Changed it.")[i], dil)
    if dur:
        return "durdur", lambda: muzik_komut("/pause", ("", "止めたよ。", "Paused.")[i], dil)
    return None


def yaz(metin, enter=False):
    """Pastes text into the active window (the clipboard is used for Turkish and Japanese letters)."""
    subprocess.run(["wl-copy", "--", metin], check=True, timeout=5)
    time.sleep(0.15)
    tus = ["29:1", "47:1", "47:0", "29:0"] + (["28:1", "28:0"] if enter else [])
    r = calistir("ydotool", "key", "-d", "40", *tus)
    return "typed" if r.returncode == 0 else f"could not type: {r.stderr[-150:]}"


# ---------------------------------------------------------------- Claude

SISTEM = ("You are a voice assistant. Answer in the language of the question. Your answer is read aloud: at most three short sentences, "
          "no lists, headings, links or formatting. You cannot change anything on the computer; "
          "if asked to, say that this has not been added yet. The words come from speech recognition, "
          "so work out misheard words from context. Search the web if current information is needed.")


def claude_sor(soru):
    klasor = f"{KOK}/work"
    os.makedirs(klasor, exist_ok=True)
    try:
        r = calistir("claude", "-p", "--model", "haiku", "--tools", "WebSearch",
                     "--allowedTools", "WebSearch", "--strict-mcp-config", "--no-session-persistence",
                     "--append-system-prompt", SISTEM, input=soru, cwd=klasor, timeout=120)
    except subprocess.TimeoutExpired:
        return "That took too long, so I gave up."
    if r.returncode != 0:
        print("claude error:", (r.stderr or r.stdout)[-500:])
        return "I couldn't reach Claude."
    return re.sub(r"[*_#`]", "", r.stdout).strip()


# ---------------------------------------------------------------- router

def gosteri_mi(metin):
    """「テストやろう」 or "let's do the test": same as the Turkish "test yapalım"."""
    m = re.sub(r"[\s、。！!？?,.]", "", metin.lower())
    return len(m) <= 26 and bool(
        re.search(r"(テスト|デモ)(を|の|も)?(動画)?(を)?(もう一回|もう一度|もっかい|また|一緒に)?"
                  r"(やろ|やって(?!な|る|た|み?ない)|やりま(しょ|す)|やる(よ|ね|ぞ)?$|しよ|しま(しょ|す)|して(?!な|る|た)|始め|はじめ|開始|スタート|お願い|おねがい|いこう|行こう|いくよ|行くよ)", m)
        or re.fullmatch(r"(ok|okay)?(lets|let's|please)?(do|run|start|begin)(the|a|our)?(test|demo)(again|now|please)*", m))


def gosteri():
    """A 15-second show for video; Rei stays quiet."""
    arkada(os.path.join(os.path.dirname(os.path.abspath(__file__)), "demo.py"))
    return ""


def yonlendir(metin, dil="tr"):
    """Returns (command name, function to run). Runs nothing itself."""
    if re.search(r"\btest\w* (yapalim|baslat|basla|yap)\b", katla(metin)) or gosteri_mi(metin):
        return "demo", gosteri
    if dil != "tr":
        return yabanci(metin, dil) or ("brain", None)
    metin = re.sub(r"\b[Zz]en[iı]? ?aç", "Zen aç", metin)      # the Turkish "Zen'i aç" is heard as one word
    asil = kelimeler(metin)
    k = [katla(w) for w in asil]
    if not k:
        return "empty", lambda: ""
    if k[0] in ("iptal", "vazgec", "tamam", "sus") and len(k) <= 2:
        return "iptal", lambda: ""

    ac = var(k, *AC)
    muzik = var(k, "muzik", "muzig", "sarki", "parca")
    if "degil" in k or "neden" in k or "niye" in k:
        return "brain", None        # "this is not the previous song" is not a command

    # Turkish forms of "open Gmail in Zen", "search Google for ramen", "search YouTube for cat videos"
    site = site_bul(k)
    sek = any(w == "tab" or re.match(r"(tabi$|tabin|tablar|sekme|sayfa)", w) for w in k)
    kapa = any(re.match(r"kapa(t|r|y|$)", w) for w in k)
    if sek or (site and kapa and not muzik):
        ad = site or next((w for w in k if len(w) > 2 and not re.match(
            r"(tab|sekme|sayfa|kapa|zen|deki$|daki$|browser|tarayici|su|bu|acik|olan|rica|lutfen|misin|bana|hemen|simdi|bir|son|artik|hadi|da$|de$|dan$|den$|yi$|ni$)", w)), "")
        is_ = ("geri_ac" if var(k, "geri", "tekrar", "yeniden") and ac else
               "kapat" if kapa else "yeni" if var(k, "yeni") and ac else "yenile" if var(k, "yenile") else
               "geri" if var(k, "geri") else "onceki" if var(k, "onceki") else
               "sonraki" if var(k, "sonraki", "degistir", "diger") else "sec" if ad and var(k, "gec", "git") else None)
        if is_ == "sec" and not any(w.startswith(("sekme", "tab")) for w in k):
            is_ = None          # "go to the community page" may be meant inside an app: let Rei look at the screen
        if is_:
            hedef = ad if is_ in ("kapat", "sec") else ""
            return f"sekme {is_}" + (f": {hedef}" if hedef else ""), lambda: sekme(is_, hedef)
    if kapa and not muzik and len(k) <= 5 and not var(k, "ses", "sesi", "sesini", "ekran", "ekrani", "bilgisayar", "bilgisayari", "wifi", "internet", "interneti"):
        kalan = [a for a, w in zip(asil, k) if not re.match(r"(kapa|rica|lutfen|bana|hemen|simdi|misin|hadi|artik|su$|bu$|sunu$|bunu$|uygulama|program|pencere|i$|yi$|u$|yu$)", w)]
        if kalan or var(k, "pencereyi", "uygulamayi", "sunu", "bunu"):
            ad = "hepsi" if kalan and re.match(r"(hepsi|her|tum|butun)", katla(kalan[0])) else " ".join(kalan)
            ad = re.sub(r"['’].*", "", ad) if len(kalan) < 2 else ad
            return f"pencere kapat: {ad}", lambda: pencere_kapat(ad)
    ara = any(w in ("ara", "arasana", "arar", "arat", "aratsana", "aratir") or w.startswith("arastir") for w in k)
    tarayici = var(k, "zen", "zenden", "zende", "tarayici", "browser", "internette", "internetten")
    if ara and (site in ("google", "youtube", "maps", "wikipedia") or tarayici):
        yer = site if site in ARAMA else "google"
        at = {"ara", "arasana", "arar", "arat", "aratsana", "misin", "bana", "lutfen", "zen", "zenden", "zende",
              "browser", "browserdan", "browserda", "internette", "internetten", "da", "de", "dan", "den", "ta", "te",
              "tan", "ten", "sunu", "bir"}
        sorgu = " ".join(a for a, w in zip(asil, k) if w not in at and not w.startswith(("arastir", "aratir", "tarayici"))
                         and not (site and site in ARAMA and w.startswith(site)))
        if site and site not in ARAMA and katla(sorgu).startswith(site) and len(kelimeler(sorgu)) == 1:
            return f"site: {site}", lambda: url_ac(SITELER[site]) and f"{site.capitalize()} açılıyor."
        if sorgu:
            return f"web search ({yer}): {sorgu}", lambda: web_ara(sorgu, yer) and f"{sorgu}, hemen arıyorum."
    if site and len(k) <= 6 and not muzik and (ac or var(k, "gir", "girsene", "yapsana")):
        return f"site: {site}", lambda: url_ac(SITELER[site]) and f"{site.capitalize()} açılıyor."

    if any(w.startswith("arastir") for w in k):
        return "brain", None

    if var(k, "parlaklik", "parlaklig"):
        return "brightness", lambda: parlaklik(k)

    if (muzik or len(k) <= 2) and var(k, "degistir", "sonraki", "siradaki", "gec", "atla"):
        return "sonraki", lambda: muzik_komut("/next", "Değiştirdim.")
    if (muzik or len(k) <= 2) and var(k, "onceki"):
        return "previous", lambda: muzik_komut("/previous", "Önceki şarkı.")
    if (muzik or len(k) == 1) and var(k, "durdur", "duraklat", "kapat", "dur"):
        return "durdur", lambda: muzik_komut("/pause", "Durdurdum.")
    if var(k, "devam") and len(k) <= 3:
        return "devam", lambda: muzik_komut("/play", "")
    if (muzik or len(k) <= 2) and var(k, "caliyor", "calan"):
        def ne():
            s = calan()
            return f"{s['title']}, {s.get('artist', '')}." if s else "Şu an bir şey çalmıyor."
        return "now playing", ne

    if any(w in ("ses", "sesi", "sesini") for w in k[:3]) or var(k, "sessiz", "sustur"):      # "turn the music up a little more"
        if sayi_bul(k) is not None or ac or var(k, "kis", "azalt", "dusur", "indir", "yukselt",
                                                "arttir", "artir", "sessiz", "sustur"):
            return "ses", lambda: ses_ayarla(k)

    # "play <artist>", "open a <band> song"
    cal = var(k, "cal", "calsana", "calar")
    if cal or (muzik and ac):
        atla = {"cal", "calsana", "calar", "bana", "bir", "biraz", "lutfen", "muzik", "muzigi", "sarki",
                "sarkiyi", "sarkisi", "sarkisini", "sarkilari", "youtube", "youtubedan", "dan", "da", *AC}
        sorgu = " ".join(a for a, w in zip(asil, k) if w not in atla)
        tarif = {"baska", "yeni", "farkli", "guzel", "sakin", "hareketli", "huzunlu", "mutlu", "tatli", "sey", "bisey", "birsey",
                 "seyler", "tane", "daha", "bizim", "sevdigim", "japonca", "ingilizce", "yavas", "hizli", "acaba", "hadi", "simdi", "su", "an"}
        if sorgu and all(katla(w) in tarif for w in kelimeler(sorgu)):
            return "brain", None        # "play another song" is not a song title: let Rei choose
        if sorgu:
            return f"music search: {sorgu}", lambda: muzik_ara(sorgu, "tr")
        return "play music", muzik_ac

    if ac:
        u = uygulama_bul(k)
        if u:
            ad, kimlik = u

            def baslat():
                arkada("gtk-launch", kimlik)
                return f"{ad.capitalize()} açılıyor."
            return f"uygulama: {kimlik}", baslat

    if var(k, "saat") and var(k, "kac") and len(k) <= 4:
        return "saat", saat
    if len(k) <= 5 and (var(k, "tarih") or (var(k, "gun", "gunlerden") and var(k, "ne", "hangi"))):
        return "tarih", tarih
    if var(k, "pil", "pilim", "batarya", "sarj", "sarjim") and len(k) <= 5:
        return "pil", pil

    return "brain", None


def isle(metin, beyin=None, dil="tr", cikti=None):
    # Ready-made commands are Turkish; in another language Rei answers in that language
    ad, is_ = yonlendir(metin, dil)
    if ad == "play music" and beyin and beyin.hazir and not (calan() or {}).get("title"):
        ad, is_ = "brain", None     # nothing to resume: let Rei choose by taste
    if is_ is None and dil == "ja" and re.search(r"(音楽|曲|歌).{0,4}(開|ひら|かけ|流し|つけ|聴き|聞き|聞か|聴か|ほしい|欲しい)", metin):
        metin += "（アプリを開くだけじゃなく、好みに合う曲を一曲選んで muzik_cal で流して）"
    try:
        if is_ is None:
            return ad, beyin.sor(metin, dil, cikti) if beyin and beyin.hazir else claude_sor(metin)
        return ad, is_()
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        print(f"error ({ad}): {e!r}")
        return ad, {"tr": "Bunu yaparken bir hata oldu.", "ja": "ごめん、うまくいかなかった。", "en": "Something went wrong with that."}[dil]
