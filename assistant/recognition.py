"""Loads the speech recognition model: the large one on an NVIDIA card, otherwise the small one on the CPU."""
import ctypes
import glob
import os
import time

KOK = os.path.dirname(os.path.abspath(__file__))


def cuda_yukle():
    """Loads the CUDA libraries installed by pip before CTranslate2."""
    import nvidia
    for kok in nvidia.__path__:
        for paket in ("cublas", "cudnn"):
            for so in sorted(glob.glob(f"{kok}/{paket}/lib/*.so*")):
                try:
                    ctypes.CDLL(so, mode=ctypes.RTLD_GLOBAL)
                except OSError as e:
                    print(f"  warning: {os.path.basename(so)}: {e}")


def model_yukle():
    t, buyuk = time.time(), f"{KOK}/models/whisper-turbo"
    if os.path.exists(f"{buyuk}/model.bin"):
        try:
            cuda_yukle()
            from faster_whisper import WhisperModel
            m = WhisperModel(buyuk, device="cuda", compute_type="int8_float16", local_files_only=True)
            print(f"Whisper loaded (graphics card): {time.time() - t:.1f} s")
            return m
        except Exception as e:      # Rei should still work without a driver or card
            print("Graphics card unavailable, switching to the CPU:", repr(e)[:200], flush=True)
    from faster_whisper import WhisperModel
    m = WhisperModel(f"{KOK}/models/whisper-small", device="cpu", compute_type="int8", cpu_threads=4, local_files_only=True)
    print(f"Whisper loaded (CPU): {time.time() - t:.1f} s")
    return m
