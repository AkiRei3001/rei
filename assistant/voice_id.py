"""Decides locally whether the speaker is the user. No recordings are kept, only a numeric voice print."""
import os

import numpy as np

KOK = os.path.dirname(os.path.abspath(__file__))
YOL = f"{KOK}/voice_print.npz"
MODEL = f"{KOK}/models/speaker/eres2net.onnx"
KARARSIZ = 0.06             # this far below the threshold: accepted only if "Rei" was called


class Kimlik:
    def __init__(self, yol=YOL):
        import sherpa_onnx
        self.yol, self.iz, self.esik = yol, None, 0.5
        self.model = sherpa_onnx.SpeakerEmbeddingExtractor(
            sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=MODEL, num_threads=2))
        if os.path.exists(yol):
            d = np.load(yol)
            self.iz, self.esik = d["iz"], float(d["esik"])

    @property
    def hazir(self):
        return self.iz is not None

    def cikar(self, x):
        x = np.asarray(x, np.float32)
        x = x * min(0.5 / max(float(np.abs(x).max()), 1e-4), 20)
        s = self.model.create_stream()
        s.accept_waveform(16000, x)
        s.input_finished()
        v = np.array(self.model.compute(s), np.float32)
        return v / (np.linalg.norm(v) + 1e-9)

    def skor(self, *sesler):
        """Highest similarity among the raw and filtered versions of the same speech (-1..1)."""
        return max(float(self.cikar(x) @ self.iz) for x in sesler)

    def karar(self, skor, sure):
        """'evet' (yes), 'belki' (maybe) or 'hayır' (no). The threshold is looser for very short speech, where the print is weak."""
        e = self.esik - (0.05 if sure < 1.0 else 0)
        return "evet" if skor >= e else "belki" if skor >= e - KARARSIZ else "hayır"

    def kaydet(self, sesler):
        """Builds a voice print from samples; returns (similarities, threshold)."""
        v = np.stack([self.cikar(x) for x in sesler])
        benzer = np.array([v[i] @ self._orta(np.delete(v, i, 0)) for i in range(len(v))])
        iyi = benzer >= max(0.35, np.median(benzer) - 0.2)      # samples such as coughs or other voices are left out
        if iyi.sum() < 6:
            return benzer, None
        self.iz = self._orta(v[iyi])
        self.esik = float(np.clip(np.percentile(benzer[iyi], 10) - 0.06, 0.42, 0.66))
        with open(os.open(self.yol, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
            np.savez(f, iz=self.iz, esik=self.esik)
        return benzer, self.esik

    def ogren(self, *sesler, gerek=12):
        """Learns the voice from everyday speech that calls "Rei". (state, number of samples)"""
        yol = self.yol + ".aday.npy"
        v = max((self.cikar(x) for x in sesler), key=lambda e: 0 if self.iz is None else float(e @ self.iz))
        eski = np.load(yol) if os.path.exists(yol) else np.zeros((0, len(v)), np.float32)
        v = np.vstack([eski, v[None]])[-40:]
        with open(os.open(yol, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
            np.save(f, v)
        if len(v) < gerek or (self.hazir and len(v) % 5):
            return "collecting", len(v)
        b = v @ v.T                             # if several people called, the largest group of similar voices is the user
        grup = b[int(np.argmax((b > 0.5).sum(1)))] > 0.5
        if grup.sum() < gerek - 2 or grup.sum() < 0.6 * len(v):
            return "collecting", len(v)
        g, yeni = v[grup], not self.hazir
        benzer = np.array([g[i] @ self._orta(np.delete(g, i, 0)) for i in range(len(g))])
        self.iz = self._orta(g)
        self.esik = float(np.clip(np.percentile(benzer, 10) - 0.06, 0.42, 0.62))
        with open(os.open(self.yol, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
            np.savez(f, iz=self.iz, esik=self.esik)
        return ("learned" if yeni else "refreshed"), len(v)

    @staticmethod
    def _orta(v):
        m = v.mean(0)
        return m / np.linalg.norm(m)
