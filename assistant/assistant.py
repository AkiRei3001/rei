"""Rei: a voice assistant (Turkish, Japanese, English). Wakes up when you say "Rei, play some music".

  assistant.py               start listening
  assistant.py --test        show everything it hears and the sound level, run nothing
  assistant.py --text "..."  take a typed command, no microphone
  assistant.py --learn       learn your voice
"""
import collections
import ctypes
import gc
import glob
import os
import queue
import re
import select
import socket
import subprocess
import sys
import threading
import time
import traceback

import numpy as np

import brain as beyin
import screen as goz
import memory as hafiza
import commands as komutlar
from voice_id import Kimlik
from echo import YankiGider

KOK = os.path.dirname(os.path.abspath(__file__))
HIZ = 16000
KARE = 512
PARCA = KARE * 5            # 160 ms
ON_KAYIT = 4                # chunks kept from before speech starts
BITIS = 4                   # this many silent chunks (0.64 s) end a sentence
EN_UZUN = 15 * HIZ
GECIKME = 960               # 60 ms
ADLAR = {"ryi", "rayi", "reiyi", "reiye", "reyim", "rei", "rey", "ray", "rei̇", "reyi", "reii", "rai", "reiy", "rej"}
# Names only: if example commands are listed here, Whisper invents them from noise
IPUCU = {"tr": "Rei, selam. Rei, Gmail, YouTube, Zen.", "ja": "レイ、テストやろう。レイ、音楽を止めて。次の曲。ゼンブラウザ開いて。", "en": "Rei, hello. Rei, Gmail, YouTube."}
DOLGU = {"tr": ("Hmm...", "Bir saniye...", "Dur bakayım..."), "ja": ("えっとね…", "うーん…", "ちょっと待ってね"),
         "en": ("Hmm...", "Let me see...", "One sec...")}     # said at once while waiting for Gemini
TANI = os.environ.get("REI_DEBUG") == "1"   # when on, everything heard is logged (temporary setting)
MIK_SEVIYE = os.environ.get("REI_MIC_LEVEL", "0.18")          # if the sound clips, the microphone is set to this level
UYDURMA = ("izlediğiniz için teşekkür", "altyazı", "abone ol", "bir sonraki videoda", "ご視聴ありがとう", "チャンネル登録",
           "thanks for watching", "thank you for watching", "subscribe")   # Whisper makes these up from noise
SOHBET = 20                 # seconds it keeps listening without the name after an answer
ISIN, YEDEK, EMIN = 3, (0.2, 0.4), 0.97     # recognition settings
DOLGU_SURE = 1.1            # says "Hmm..." if the answer is later than this
CEVAP_BEKLE = 8             # seconds to wait for a command when only "Rei" is said


def uyandirma_sonrasi(metin):
    """'Hey Rei, play music' -> 'play music'. None if there is no wake word."""
    ja = re.match(r"^(?:ねえ、?|ねぇ、?|ヘイ、?|ハイ、?|hey,? ?)?(?:レイ(?![ンーヤアズプ])|(?:れい|玲|零|麗|怜)(?=ちゃん|さん|、|。|！|？|,|\s|$))(?:ちゃん|さん)?", metin, re.I)
    if ja:
        return metin[ja.end():].strip(" ,.!?、。！？")
    parcalar = metin.replace(',', ', ').split()
    for i, p in enumerate(parcalar[:3]):
        w = "".join(komutlar.kelimeler(komutlar.katla(p)))
        if w in ADLAR:
            return " ".join(parcalar[i + 1:]).strip(" ,.!?")
    if len(parcalar) > 1:
        w, kalan = "".join(komutlar.kelimeler(komutlar.katla(parcalar[0]))), " ".join(parcalar[1:]).strip(" ,.!?")
        if re.fullmatch(r"[a-z]{0,2}(ey|ei|ay|ai)[a-z]?", w) and len(w) <= 4 and w not in ("hey", "bey", "sey", "ay", "ey") \
                and komutlar.yonlendir(kalan)[1] is not None:
            return kalan
    # If lyrics or other speech got mixed in, look for the name mid-sentence too
    orta = re.search(r"(?:^|[\s,.!?、。])(?:rei|レイ(?:ちゃん)?)[\s,、。!！]+(\S.*)$", metin, re.I)
    return orta.group(1).strip(" ,.!?、。！？") if orta else None


HAZIR = [("Efendim?", "tr"), ("なあに？", "ja"), ("Yeah?", "en"), ("Müzik açık.", "tr"), ("Durdurdum.", "tr"), ("Kıstım.", "tr"),
         ("Açtım.", "tr"), ("Değiştirdim.", "tr"), ("Gmail açılıyor.", "tr"), ("Zen açılıyor.", "tr"), ("Gmail開くね。", "ja"),
         ("変えたよ。", "ja"), ("止めたよ。", "ja"), ("上げたよ。", "ja"), ("下げたよ。", "ja"), ("Changed it.", "en"), ("Paused.", "en"),
         ("Hi, I'm Rei! I'm listening.", "en"),
         *((x, d) for d, s in DOLGU.items() for x in s),
         *((x, d) for s in komutlar.SEKME_SOZ.values() for x, d in zip(s, ("tr", "ja", "en")))]


class Mikrofon:
    def __init__(self):
        self.kuyruk, self.aksama = queue.Queue(), 0
        threading.Thread(target=self._oku, daemon=True).start()

    @staticmethod
    def _kayit(*ek):
        return subprocess.Popen(["pw-record", "--latency", "40ms", *ek, "--rate", str(HIZ), "--channels", "1",
                                 "--format", "s16", "--raw", "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    @staticmethod
    def _mikrofon():
        """The laptop's own microphone. A Bluetooth headset mic distorts the voice (the voice print fails) and drops music to phone quality."""
        r = subprocess.run(["pactl", "list", "short", "sources"], capture_output=True, text=True).stdout
        return next((x.split("\t")[1] for x in r.splitlines() if "\talsa_input" in x), None)

    @staticmethod
    def _hoparlor():
        r = subprocess.run(["pactl", "list", "short", "sinks"], capture_output=True, text=True).stdout
        return next((x.split("\t")[1] for x in r.splitlines() if "alsa_output" in x), None)

    def _oku(self):
        aksama = 0              # if speaker capture keeps failing, go on without it: Rei must not go deaf
        while True:
            try:
                aksama = self._akis(aksama < 3)
            except Exception as e:
                print("microphone error:", repr(e), flush=True)
            time.sleep(1)       # reconnect if the sound service restarts

    def _akis(self, yanki):
        n = PARCA * 2
        cevir = lambda b: np.frombuffer(b, np.int16).astype(np.float32) / 32768
        hop_ad = self._hoparlor() if yanki else None
        mik = self._mikrofon()
        p = self._kayit("-P", "{ node.dont-move = true node.dont-reconnect = true }", "--target", mik) if mik else self._kayit()
        h = self._kayit("-P", "{ stream.capture.sink = true }", "--target", hop_ad) if hop_ad else None
        suzgec, kuyruk, sayi = YankiGider(), np.zeros(GECIKME, np.float32), 0
        try:
            while len(ham := p.stdout.read(n)) == n:
                m = np.concatenate([kuyruk, cevir(ham)])     # delay the microphone slightly so the speaker capture is always ahead
                m, kuyruk = m[:PARCA], m[PARCA:]
                temiz, pay = m, 1.0
                if h:
                    x = h.stdout.read(n) if select.select([h.stdout], [], [], 0.5)[0] else b""
                    if len(x) != n:
                        self.aksama += 1
                        self.kuyruk.put((time.time(), m, 1.0, m))
                        return self.aksama
                    x = cevir(x)
                    if float(np.abs(x).max()) > 1e-4 or suzgec.isindi:      # skip the maths while the speaker is silent
                        temiz = suzgec.isle(m, x)
                        pay = float(temiz @ temiz) / (float(m @ m) + 1e-9)
                        suzgec.isindi = float(np.abs(x).max()) > 1e-4
                sayi += 1
                if sayi == 200:
                    self.aksama = 0
                self.kuyruk.put((time.time(), temiz, pay, m))
            return self.aksama
        finally:
            for x in (p, h):
                if x:
                    x.kill()
                    x.wait()

    def temizle(self):
        kalan = []
        while not self.kuyruk.empty():
            kalan.append(self.kuyruk.get_nowait())
        return kalan


def hazir_bildir():
    """Tells systemd 'ready'; the panel button stops blinking then."""
    yol = os.environ.get("NOTIFY_SOCKET")
    if yol:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
            s.sendto(b"READY=1", "\0" + yol[1:] if yol[0] == "@" else yol)


def oyun_acik():
    """Is a game started from Steam running?"""
    for y in glob.glob("/proc/[0-9]*/cmdline"):
        try:
            with open(y, "rb") as f:
                a = f.read(4096).split(b"\0")
        except OSError:
            continue
        if b"SteamLaunch" in a and any(x.startswith(b"AppId=") for x in a):
            return True
    return False


class Asistan:
    def __init__(self):
        from faster_whisper.vad import get_vad_model
        from speech import Ses
        from recognition import model_yukle

        self.whisper = self.buyuk = model_yukle()
        self.model_kilit = threading.Lock()
        self.vad = get_vad_model()
        self.ses = Ses(hafiza.oku()["ses"])
        self.ses.hazirla(HAZIR)
        self.sira, self.son_dil, self.belirtec = 0, "en", {}
        self.kimlik = Kimlik()
        self.agiz, self.calinan = threading.Lock(), collections.deque(maxlen=60)      # moments when Rei herself is speaking
        self.is_, self.is_dil, self.onay, self.acik = None, "en", 0, 0
        beyin.ISLER["ekran_is"] = self.ekran_baslat
        self.beyin = beyin.Beyin()
        self.beyin.ogrenme_baslat()
        hafiza.muzik_izle(komutlar.calan)
        self.mik = Mikrofon()
        threading.Thread(target=self._oyun_izle, daemon=True).start()

    @staticmethod
    def _ram_birak():
        gc.collect()
        ctypes.CDLL(None).malloc_trim(0)        # give memory left over from loading back to the system

    def _oyun_izle(self):
        """Frees the graphics card while a game runs: a small model works on the CPU, the large one returns afterwards."""
        while True:
            try:
                oyun = oyun_acik()
                if oyun and self.whisper is self.buyuk:
                    from faster_whisper import WhisperModel
                    kucuk = WhisperModel(f"{KOK}/models/whisper-small", device="cpu", compute_type="int8",
                                         cpu_threads=4, local_files_only=True)
                    with self.model_kilit:
                        self.whisper, self.belirtec = kucuk, {}
                        self.buyuk.model.unload_model()
                    del kucuk
                    self._ram_birak()
                    print("game mode: on, graphics card freed", flush=True)
                elif not oyun and self.whisper is not self.buyuk:
                    self.buyuk.model.load_model()       # fails if memory is still full; tried again next round
                    with self.model_kilit:
                        self.whisper, self.belirtec = self.buyuk, {}
                    self._ram_birak()
                    print("game mode: off", flush=True)
            except Exception as e:
                print("game mode error:", repr(e), flush=True)
            time.sleep(4)

    def soyle(self, metinler, dil="tr"):
        """Speaks a text (or a stream of sentences); starts as soon as the first sentence is ready."""
        with self.agiz:
            p, bitis = None, 0
            try:
                for metin in ([metinler] if isinstance(metinler, str) else metinler):
                    for x in self.ses.akis(metin, dil):
                        if p is None:
                            p = subprocess.Popen(["pw-play", "--raw", "--latency", "60ms", "--rate", str(self.ses.hz), "--channels", "1",
                                                  "--format", "s16", "-"], stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
                        bas = max(time.time(), bitis)
                        bitis = bas + len(x) / self.ses.hz
                        self.calinan.append((bas - 0.1, bitis + 0.5))       # cumle() skips the sound of these moments
                        p.stdin.write((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())
                        p.stdin.flush()
                if p:
                    p.stdin.close()
            except BrokenPipeError:
                pass
            if p:
                p.wait()

    def ekran_baslat(self, gorev):
        """Runs a screen task in the background; Rei keeps listening so you can say "stop"."""
        if self.is_:
            return "a screen task is already running"
        goz.yap("pencereler")       # without the extension, report the error to the model at once
        self.is_dil = self.son_dil
        self.is_ = goz.Ekran_isi(self.beyin.istemci, beyin.MODEL, gorev, self.is_dil)
        self._ekran_yurut()
        return "started"

    def _ekran_yurut(self):
        is_ = self.is_

        def calis():
            durum, soz = is_.calistir()
            print(f"  screen task: {durum}, {is_.adim} steps: {soz}", flush=True)
            if durum == "soru":
                self.soyle(soz, self.is_dil)
                self.onay = time.time() + 30
                self.acik = max(self.acik, self.onay)
                return
            self.is_ = None
            if durum != "durdu":
                self.beyin.haber(is_.gorev, soz)
                self.soyle(soz, self.is_dil)
                self.acik = max(self.acik, time.time() + SOHBET)
        threading.Thread(target=calis, daemon=True).start()

    def ekran_sozu(self, komut, dil):
        """Handles 'yes / no / stop' during a screen task. True if the words were meant for it."""
        if self.is_ is None:
            return False
        if self.onay:
            if time.time() > self.onay:
                self.is_, self.onay = None, 0       # no answer: do not do it
                return False
            if HAYIR.search(komut):
                self.is_, self.onay = None, 0
                self.soyle({"tr": "Tamam, dokunmadım.", "ja": "わかった、やめとくね。", "en": "Okay, I left it alone."}[dil], dil)
                return True
            if EVET.search(komut):
                self.onay = 0
                self.is_.onayla()
                self._ekran_yurut()
                return True
            return False
        if DUR.search(komut) or HAYIR.search(komut):
            self.is_.dur.set()
            self.soyle({"tr": "Durdum.", "ja": "止めたよ。", "en": "Stopped."}[dil], dil)
            return True
        return False

    def cumle(self, sure=None):
        """Waits for one piece of speech. None on timeout."""
        son = time.time() + sure if sure else None
        pencere = collections.deque(maxlen=6)
        once = collections.deque(maxlen=ON_KAYIT)
        kayit, sessiz, oran = [], 0, []
        while True:
            try:
                an, p, pay, ham = self.mik.kuyruk.get(timeout=1)
            except queue.Empty:
                p = None
            if p is not None and any(a <= an <= b for a, b in list(self.calinan)):
                p = ham = np.zeros(PARCA, np.float32)       # do not take its own voice for a command
            if p is not None:
                pencere.append(p)
                konusma = float(np.max(self.vad(np.concatenate(pencere))[-5:])) > 0.5
                if konusma:
                    oran.append(pay)
                if kayit:
                    kayit.append((ham, p))
                    sessiz = 0 if konusma else sessiz + 1
                    if sessiz >= BITIS or len(kayit) * PARCA > EN_UZUN:
                        self.pay = float(np.median(oran))     # 1: someone speaking, 0: music from the speaker
                        self.temiz = np.concatenate([t for _, t in kayit])
                        return np.concatenate([h for h, _ in kayit])
                elif konusma:
                    kayit = [*once, (ham, p)]
                else:
                    once.append((ham, p))
            if son and not kayit and time.time() > son:
                return None

    def anla(self, x):
        """Decodes the filtered sound if music dominates, otherwise the raw one; tries the other if the name was not heard."""
        with self.model_kilit:      # the model must not change mid-decode
            return self._anla(x)

    def _anla(self, x):
        sira = [self.temiz, x] if self.pay < 0.5 else [x, self.temiz]
        ilk = self.coz(sira[0])
        if self.pay > 0.8 or uyandirma_sonrasi(ilk[0]) is not None:
            return ilk
        iki = self.coz(sira[1])
        return iki if uyandirma_sonrasi(iki[0]) is not None else ilk

    def _coz_dil(self, kod, dil, sn):
        """Writes already encoded sound in the given language. (text, score)"""
        from faster_whisper.tokenizer import Tokenizer
        from faster_whisper.transcribe import get_suppressed_tokens
        w = self.whisper
        if dil not in self.belirtec:
            tk = Tokenizer(w.hf_tokenizer, True, task="transcribe", language=dil)
            self.belirtec[dil] = (tk, w.get_prompt(tk, [], without_timestamps=True, hotwords=IPUCU[dil]), get_suppressed_tokens(tk, [-1]))
        tk, istem, yasak = self.belirtec[dil]
        ayar = dict(return_scores=True, return_no_speech_prob=True, suppress_tokens=yasak,
                    max_length=min(448, len(istem) + 25 + int(sn * 12)))        # limit: no endless repetition in noise
        en = ("", -9.0)
        for sicaklik in (0, *YEDEK):            # when unsure, produce several different readings and keep the likeliest
            r = w.model.generate(kod, [istem], **ayar, **(dict(beam_size=ISIN) if not sicaklik else dict(
                beam_size=1, num_hypotheses=5, sampling_topk=0, sampling_temperature=sicaklik)))[0]
            b = r.sequences_ids[0]
            puan = r.scores[0] * len(b) / (len(b) + 1) if b else -9.0
            if b and r.no_speech_prob <= 0.8 and not (r.no_speech_prob > 0.6 and puan < -1) and puan > en[1]:
                en = (tk.decode(b).strip(), puan)
            if puan >= -1:
                break
        return en

    def coz(self, x):
        from faster_whisper.audio import pad_or_trim
        if (np.abs(x) > 0.99).mean() > 0.02:
            print("microphone was clipping, level corrected", flush=True)
            subprocess.run(["pactl", "set-source-volume", Mikrofon._mikrofon() or "@DEFAULT_SOURCE@", f"{float(MIK_SEVIYE):.0%}"], check=False)
        x = x * min(0.6 / max(float(np.abs(x).max()), 1e-4), 20)    # boost quiet speech
        kod = self.whisper.encode(pad_or_trim(self.whisper.feature_extractor(x)))    # the most expensive step: done once
        o = {d.strip("<|>"): p for d, p in self.whisper.model.detect_language(kod)[0]}
        o = {d: o.get(d, 0) + 0.02 for d in ("tr", "ja", "en")}
        top = sum(o.values())
        sirali = sorted(o, key=o.get, reverse=True)
        # Language detection can be wrong on short speech: when unsure, decode in two languages and keep the better one
        denenecek = sirali[:1] if o[sirali[0]] / top > EMIN else sirali[:2]
        en = None
        for d in denenecek:
            metin, puan = self._coz_dil(kod, d, len(x) / HIZ)
            puan += 0.25 * float(np.log(o[d] / top)) + (0.15 if d == self.son_dil else 0)
            komut = uyandirma_sonrasi(metin)
            if komut is not None:
                puan += 0.4 + (0.4 if komut and komutlar.yonlendir(komut, d)[1] is not None else 0)
            if en is None or puan > en[0]:
                en = (puan, metin, d)
        _, metin, dil = en
        metin = "" if any(u in metin.lower() for u in UYDURMA) else metin
        kelime = komutlar.kelimeler(metin.lower())
        kalan = set(kelime) - {"rei", "レイ"}
        if len(kelime) >= 6 and len(set(kelime)) <= len(kelime) / 3:    # "hello. Rei, hello. Rei, hello..."
            metin = ""
        if kalan and kalan <= {"gmail", "youtube", "zen"}:      # made up from the hint
            metin = ""
        if dil == "ja":     # "音楽かけて" is often heard like this
            metin = re.sub(r"(音楽|曲|歌)(を)? ?[書描]いて", r"\1\2かけて", metin)
        return metin, dil

    def kim(self, x):
        """Who is speaking? (decision, score). Everyone is accepted without a voice print."""
        if not self.kimlik.hazir:
            return "evet", None
        kes = int(BITIS * PARCA * 0.75)         # trailing silence weakens the print
        sesler = [x[:-kes]] + ([self.temiz[:-kes]] if self.pay < 0.8 else [])
        skor = self.kimlik.skor(*sesler)
        return self.kimlik.karar(skor, (len(x) - kes) / HIZ - 0.3), skor

    def test(self):
        print("\nTEST: no commands are run. Talk and I will write what I hear. Exit: Ctrl+C\n", flush=True)
        while True:
            x = self.cumle()
            t = time.time()
            karar, skor = self.kim(x)
            m, dil = self.anla(x)
            sn = time.time() - t
            tepe = 20 * np.log10(max(float(np.abs(x).max()), 1e-6))
            k = uyandirma_sonrasi(m)
            ne = "no wake word" if k is None else (komutlar.yonlendir(k, dil)[0] if k else "waits for a command")
            sen = "no voice print" if skor is None else f"is it you: {karar} ({skor:.2f}, threshold {self.kimlik.esik:.2f})"
            print(f"heard ({dil}): {m}\n  command: {ne} | {sen} | peak {tepe:.0f} dB, recognition {sn:.2f} s", flush=True)

    def dinle(self):
        print(f"Ready. Say 'Rei, ...'. Brain: {'Gemini' if self.beyin.hazir else 'Claude (no Gemini key)'}, "
              f"voice print: {'yes, threshold %.2f' % self.kimlik.esik if self.kimlik.hazir else 'will be learned as you talk'}", flush=True)
        hazir_bildir()
        sessiz = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "rei-quiet")
        if os.path.exists(sessiz):      # turned on with the button: do not announce it to the room
            os.remove(sessiz)
        else:
            self.soyle("Hi, I'm Rei! I'm listening.", "en")
        self.acik = getattr(self, "acik", 0)     # until this moment commands are accepted without the name
        while True:
            x = self.cumle()
            try:
                self.tur(x)
            except Exception as e:      # one error must not silence Rei
                print("unexpected error:", traceback.format_exc(limit=-3), flush=True)

    def tur(self, x):
        t0 = time.time()
        suruyor = t0 - len(x) / HIZ < self.acik
        karar, skor = self.kim(x)
        if karar == "hayır":
            print(f"another voice, skipped ({skor:.2f})", flush=True)
            return              # not even transcribed
        metin, dil = self.anla(x)
        komut = uyandirma_sonrasi(metin)
        uyandi = bool(komut)
        if TANI:
            print(f"debug ({dil}): {metin!r}, {karar} {skor}, "
                  f"{'woke up' if komut is not None else 'chat continues' if suruyor else 'name not said'}", flush=True)
        if komut is None and suruyor and metin and karar == "evet":
            # Keep lyrics away from the brain: sound from the speaker only passes if it is a known command
            if self.pay > 0.4 or komutlar.yonlendir(metin, dil)[1] is not None:
                komut = metin
        if komut and len(re.sub(r"[\W_]", "", komut)) < 3 and not re.search(r"[\u3040-\u9fff]", komut):
            komut = None        # scraps such as "VE."
        if komut is None:
            return              # not meant for Rei: dropped without being stored
        self.son_dil = dil
        if not komut:
            self.soyle({"tr": "Efendim?", "ja": "なあに？", "en": "Yeah?"}[dil], dil)
            self.acik = time.time() + CEVAP_BEKLE
            return
        if self.ekran_sozu(komut, dil):
            return
        t1, ilk = time.time(), []
        kuyruk = queue.Queue()

        def ver(soz):
            if soz:
                ilk.append(time.time())
                kuyruk.put(soz)

        def dolgu():
            if not ilk:
                self.sira += 1
                kuyruk.put(DOLGU[dil][self.sira % len(DOLGU[dil])])
        zaman = threading.Timer(DOLGU_SURE, dolgu)
        konusan = threading.Thread(target=self.soyle, args=(iter(kuyruk.get, None), dil), daemon=True)
        if komutlar.yonlendir(komut, dil)[1] is None:
            zaman.start()
        konusan.start()
        try:
            ad, cevap = komutlar.isle(komut, self.beyin, dil, ver)
            if not ilk:
                ver(cevap)
        finally:
            zaman.cancel()
            kuyruk.put(None)
        print(f"[{time.strftime('%H:%M:%S')}] {komut!r} -> {ad} (recognition {t1 - t0:.1f}, first word {(ilk or [time.time()])[0] - t1:.1f}, "
              f"total {time.time() - t1:.1f} s{'' if skor is None else f', voice {skor:.2f}'}): {cevap}", flush=True)
        konusan.join()
        self.acik = max(self.acik, time.time() + SOHBET)
        if uyandi and self.pay > 0.6 and 1.0 < len(x) / HIZ < 9 and karar == "evet":
            durum, n = self.kimlik.ogren(x[:-int(BITIS * PARCA * 0.75)])
            print(f"  voice print: {durum} ({n} samples{f', threshold {self.kimlik.esik:.2f}' if self.kimlik.hazir else ''})", flush=True)
            if durum == "learned":
                self.soyle(OGRENDI[dil], dil)


EVET = re.compile(r"^(evet|tamam|olur|yap|onay|aynen|tabii?|hadi|he|hı ?hı|はい|うん|いいよ|お願い|おねがい|オッケー|オーケー|やって|yes|yeah|yep|sure|ok(ay)?|do it|go ahead)\b|^(はい|うん|いいよ|お願い|オッケー|やって)", re.I)
HAYIR = re.compile(r"^(hayır|yok|yapma|olmaz|boş ?ver|vazgeç|iptal|dur|istemiyorum|no|nope|don't|cancel|stop)\b|^(いや|いいえ|だめ|ダメ|やめて|やめ|止めて|キャンセル)", re.I)
DUR = re.compile(r"^(dur|durdur|iptal|vazgeç|bırak|yeter|stop|cancel)\b|^(止めて|やめて|ストップ|待って|キャンセル)", re.I)
OGRENDI = {"tr": "Bu arada, artık sesini tanıyorum. Bundan sonra yalnız seni dinleyeceğim.", "ja": "ちなみに、もう声覚えたよ。これからはあなたの声だけ聞くね。",
           "en": "By the way, I know your voice now. I'll only listen to you from here on."}
SES_CUMLE = ["Rei, play me a nice song", "Rei, skip this song", "Rei, turn it down a little", "Rei, I'm so tired, I just got home",
             "I don't know what to eat tonight, what do you think", "Rei, put on some music", "Rei, open Gmail", "I'm a bit tired today so I'll go to bed early",
             "Rei, open YouTube and play something nice", "Rei, can you tell me the weather", "next song", "Rei, close this tab"]


def sesimi_ogren():
    """Has you read a few sentences and builds a voice print. Recordings are never written to disk."""
    from faster_whisper.vad import get_vad_model
    a = Asistan.__new__(Asistan)
    a.vad, a.kimlik, a.mik = get_vad_model(), Kimlik(), Mikrofon()
    if komutlar.calan() and not komutlar.calan().get("isPaused"):
        komutlar.api("/pause")
        print("I paused the music so that only your voice is heard.")
    print("\nFind a quiet place where only you are talking. Read each sentence the way you would say it to Rei.\n")
    time.sleep(1.5)
    sesler = []
    for i, c in enumerate(SES_CUMLE, 1):
        uzak = "   (say it from one metre away)" if i in (4, 8, 10) else ""
        for _ in range(3):
            print(f"[{i}/{len(SES_CUMLE)}] {c}{uzak}", flush=True)
            a.mik.temizle()
            x = a.cumle(20)
            if x is None:
                print("   did not hear it, once more")
            elif len(x) / HIZ < (0.9 if i == 11 else 1.4):
                print("   too short, once more")
            else:
                sesler.append(x[:-int(BITIS * PARCA * 0.75)])
                print("   ✓")
                break
    if len(sesler) < 8:
        print("\nNot enough samples, your voice was not saved. Try again: rei learn")
        return 1
    benzer, esik = a.kimlik.kaydet(sesler)
    if esik is None:
        print("\nThe samples do not match each other (noise or another person?). Not saved, please try again.")
        return 1
    print(f"\nI know your voice now. Sample similarity {benzer.min():.2f}-{benzer.max():.2f}, threshold {esik:.2f}.")
    return 0


if __name__ == "__main__":
    if "--text" in sys.argv:
        yazi = sys.argv[sys.argv.index("--text") + 1]
        dil = "ja" if re.search(r"[\u3040-\u30ff\u4e00-\u9fff]", yazi) else "tr" if re.search(r"[çğıöşüÇĞİÖŞÜ]", yazi) else "en"
        print(*komutlar.isle(yazi, beyin.Beyin(), dil), sep=": ")
        sys.exit()
    try:
        if "--learn" in sys.argv:
            sys.exit(sesimi_ogren())
        a = Asistan()
        a.test() if "--test" in sys.argv else a.dinle()
    except KeyboardInterrupt:
        print("\nClosed.")
