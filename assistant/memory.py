"""Local memory that lets Rei know you: notes, music history, settings."""
import json
import os
import threading
import time

YOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "memory.json")
_kilit = threading.RLock()


def oku():
    with _kilit:
        try:
            with open(YOL, encoding="utf-8") as f:
                d = json.load(f)
        except FileNotFoundError:
            d = {}
        except ValueError:          # a broken file must not stop Rei, and its content must not be lost
            os.replace(YOL, YOL + ".broken")
            d = {}
        return {"ses": "F1", "notlar": [], "sarkilar": {}, "sohbetler": [], "son_calinan": [], **d}


def _yaz(d):
    with open(YOL + ".new", "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.chmod(YOL + ".new", 0o600)
    os.replace(YOL + ".new", YOL)


def ayarla(ad, deger):
    with _kilit:
        d = oku()
        d[ad] = deger
        _yaz(d)


KATEGORILER = {"kimlik": "Who they are", "sevdikleri": "Likes", "sevmedikleri": "Dislikes",
               "insanlar": "People in their life", "planlar": "Plans and goals",
               "aliskanlik": "Habits", "uslup": "How to talk to them", "diger": "Other"}


def not_ekle(bilgi, kategori="diger"):
    with _kilit:
        d = oku()
        if bilgi.lower() not in [n["bilgi"].lower() for n in d["notlar"]]:
            d["notlar"] = (d["notlar"] + [{"tarih": time.strftime("%Y-%m-%d"), "bilgi": bilgi,
                                           "kategori": kategori if kategori in KATEGORILER else "diger"}])[-200:]
            _yaz(d)


def guncelle(ekle, sil, sohbet_ozeti):
    """Applies what was learned from a chat. sil: full text of notes that no longer hold."""
    with _kilit:
        d = oku()
        eski = {x.strip().lower() for x in sil}
        d["notlar"] = [n for n in d["notlar"] if n["bilgi"].lower() not in eski]
        if sohbet_ozeti:
            d["sohbetler"] = (d["sohbetler"] + [f"{time.strftime('%Y-%m-%d %H:%M')}: {sohbet_ozeti}"])[-15:]
        _yaz(d)
        for e in ekle:
            not_ekle(e["bilgi"], e.get("kategori", "diger"))


def not_sil(parca):
    with _kilit:
        d = oku()
        kalan = [n for n in d["notlar"] if parca.lower() not in n["bilgi"].lower()]
        silinen = len(d["notlar"]) - len(kalan)
        d["notlar"] = kalan
        _yaz(d)
        return silinen


def sarki_kaydet(baslik, sanatci, saniye, sure):
    """A song heard past the middle scores up; one skipped in the first 30 seconds scores down."""
    puan = 1 if saniye >= min(sure * 0.5, 120) else (-1 if saniye < 30 else 0)
    if not puan:
        return
    with _kilit:
        d = oku()
        k = f"{sanatci} - {baslik}"
        d["sarkilar"][k] = d["sarkilar"].get(k, 0) + puan
        if len(d["sarkilar"]) > 500:
            d["sarkilar"] = dict(sorted(d["sarkilar"].items(), key=lambda x: -abs(x[1]))[:400])
        _yaz(d)


def calindi(ad):
    with _kilit:
        d = oku()
        d["son_calinan"] = ([x for x in d["son_calinan"] if x != ad] + [ad])[-30:]
        _yaz(d)


def ozet():
    d = oku()
    s = sorted(d["sarkilar"].items(), key=lambda x: -x[1])
    seven = [k for k, p in s if p > 0][:25]
    gecen = [k for k, p in reversed(s) if p < 0][:15]
    satir = []
    for kat, ad in KATEGORILER.items():
        n = [f"{x['bilgi']} ({x['tarih']})" for x in d["notlar"] if x.get("kategori", "diger") == kat]
        if n:
            satir.append(f"- {ad}: " + "; ".join(n))
    return "\n".join(["WHAT YOU KNOW ABOUT THE USER", *(satir or ["- nothing yet"]),
                      "YOUR EARLIER CHATS", *([f"- {x}" for x in d["sohbetler"][-8:]] or ["- none yet"]),
                      "MUSIC", "- Listened to the end: " + ("; ".join(seven) or "none yet"),
                      "- Recently played (do not repeat these or their artists): " + ("; ".join(d["son_calinan"]) or "none yet"),
                      "- Skipped right away: " + ("; ".join(gecen) or "none yet")])


def muzik_izle(calan):
    """Watches the current song in the background. calan(): commands.calan"""
    def dongu():
        son, saniye = None, 0
        while True:
            time.sleep(5)
            s = calan()
            if s is None:
                continue
            kimlik = (s["title"], s.get("artist", ""), s.get("songDuration") or 200)
            if son and kimlik[:2] != son[:2]:
                sarki_kaydet(son[0], son[1], saniye, son[2])
                saniye = 0
            son = kimlik
            if not s.get("isPaused"):
                saniye += 5
    threading.Thread(target=dongu, daemon=True).start()
