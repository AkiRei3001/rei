"""Removes the speaker's sound from the microphone (partitioned frequency-domain Kalman filter).
Only removes what correlates with the speaker; it does not suppress the person talking."""
import numpy as np

L = 512                     # 32 ms
F = L + 1


class YankiGider:
    def __init__(self, bolum=10):       # 10 x 32 ms: room echo + drift between the two streams
        self.isindi = False
        self.X = np.zeros((bolum, F), np.complex64)
        self.W = np.zeros((bolum, F), np.complex64)
        self.P = np.ones((bolum, F), np.float32)
        self.S = np.full(F, 1e-3, np.float32)
        self.eski = np.zeros(L, np.float32)
        n = np.arange(-128, 129)            # high-pass filter that cuts hum below 150 Hz
        self.h = (np.sinc(n) - 2 * 150 / 16000 * np.sinc(2 * 150 / 16000 * n) * 1.0) * np.hamming(257)
        self.gm = self.gh = np.zeros(256, np.float32)

    def blok(self, d, x):
        self.X = np.roll(self.X, 1, 0)
        self.X[0] = np.fft.rfft(np.concatenate([self.eski, x]))
        self.eski = x
        y = np.fft.irfft((self.X * self.W).sum(0))[L:]
        e = d - y
        E = np.fft.rfft(np.concatenate([np.zeros(L, np.float32), e]))
        G = np.abs(self.X) ** 2
        self.S = 0.8 * self.S + 0.2 * np.abs(E) ** 2
        mu = self.P / (0.5 * (self.P * G).sum(0) + 2 * self.S + 1e-6)
        g = np.fft.irfft(mu * self.X.conj() * E, axis=1)
        g[:, L:] = 0
        self.W += np.fft.rfft(g, axis=1).astype(np.complex64)
        self.P = np.clip((1 - 0.5 * mu * G) * self.P * 0.9998 + 0.0002 * np.abs(self.W) ** 2 + 1e-7, 1e-7, 10).astype(np.float32)
        # if the filter learned wrongly it must not make the sound worse
        return e.astype(np.float32) if (e @ e) <= 1.5 * (d @ d) + 1e-9 else d

    def isle(self, mik, hop):
        m, h = np.concatenate([self.gm, mik]), np.concatenate([self.gh, hop])
        self.gm, self.gh = m[-256:], h[-256:]
        mik = np.convolve(m, self.h, "valid").astype(np.float32)
        hop = np.convolve(h, self.h, "valid").astype(np.float32)
        return np.concatenate([self.blok(mik[i:i + L], hop[i:i + L]) for i in range(0, len(mik), L)])
