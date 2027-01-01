"""Rei's voice: local speech that can mix Turkish, Japanese and English in one sentence."""
import os
import re
import wave

import numpy as np

# Parts with kana/kanji are read in Japanese, "[en]...[/en]" in English, the rest in the main language.
_JA = r"[\u3040-\u30ff\u3400-\u9fff々〆ー][\u3040-\u30ff\u3400-\u9fff々〆ー、。！？!?~〜・ ]*"
_BOL = re.compile(rf"(\[(?:en|ja)\].*?\[/(?:en|ja)\]|{_JA})", re.S)


def bolumler(metin, ana="tr"):
    """ana: language of the answer. In a Japanese answer everything is read in Japanese."""
    for p in ([metin] if ana == "ja" else _BOL.split(metin)):
        dil = ana
        if p.startswith(("[en]", "[ja]")):
            p, dil = p[4:-5], p[1:3]
        elif re.match(_JA, p):
            dil = "ja"
        p = re.sub(r"\[/?\w+\]", "", p)      # an unmatched tag must not be read aloud
        # Produced sentence by sentence: the first starts playing without waiting for the rest
        for c in re.findall(r".{6,}?(?:[.!?…]+(?=\s|$)|[。！？]+|$)|.+$", p.strip(), re.S):
            if re.search(r"\w", c):
                yield c.strip(), dil


def _kirp(x, esik=0.01, pay=600):
    i = np.flatnonzero(np.abs(x) > esik)
    return x[max(i[0] - pay, 0):i[-1] + pay * 2] if len(i) else x[:0]


class Ses:
    def __init__(self, ad="F1", hiz=1.08, adim=5):
        from supertonic import TTS

        self.tts = TTS(intra_op_num_threads=6)      # fastest on a 12-thread CPU
        self.hz = getattr(self.tts, "sample_rate", 44100)
        self.hiz, self.adim = hiz, adim
        self.bellek = {}
        self.sec(ad)

    def sec(self, ad):
        self.ad, self.stil = ad, self.tts.get_voice_style(ad)

    def akis(self, metin, dil="tr"):
        for p, dil in bolumler(re.sub(r"[*_#`]", "", metin), dil):
            if (self.ad, p, dil) in self.bellek:
                yield self.bellek[self.ad, p, dil]
                continue
            x, _ = self.tts.synthesize(p, voice_style=self.stil, lang=dil, speed=self.hiz,
                                       total_steps=self.adim)
            x = np.concatenate([_kirp(np.asarray(x, np.float32).reshape(-1)), np.zeros(int(self.hz * 0.08), np.float32)])
            if len(p) < 25 and len(self.bellek) < 200:      # frequent phrases such as "Changed it." should play instantly
                self.bellek[self.ad, p, dil] = x
            yield x

    def hazirla(self, sozler):
        """Loads frequent phrases from disk, creates and stores them if missing. sozler: [(text, language)]"""
        yol = os.path.join(os.path.dirname(os.path.abspath(__file__)), "voices", f"ready-{self.ad}.npz")
        anahtar = lambda p, d: f"{d}|{self.hiz}|{self.adim}|{p}"
        var = dict(np.load(yol)) if os.path.exists(yol) else {}
        yeni = False
        for metin, dil in sozler:
            for p, d in bolumler(metin, dil):
                if anahtar(p, d) not in var:
                    self.uret(p, d)
                    if (self.ad, p, d) in self.bellek:
                        var[anahtar(p, d)], yeni = self.bellek[self.ad, p, d], True
                else:
                    self.bellek[self.ad, p, d] = var[anahtar(p, d)]
        if yeni:
            np.savez(yol, **var)

    def uret(self, metin, dil="tr"):
        parca = list(self.akis(metin, dil))
        return np.concatenate(parca) if parca else np.zeros(1, np.float32)

    def kaydet(self, metin, yol, dil="en"):
        x = self.uret(metin, dil)
        with wave.open(yol, "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(self.hz)
            w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())
        return len(x) / self.hz
