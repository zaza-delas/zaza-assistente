# Efeitos sonoros (pasta sons/). Volume e liga/desliga nas Ajustes.
import os, threading, numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
PASTA = os.path.join(AQUI, "sons")
TESTE = os.environ.get("ZAZA_TESTE") == "1"
LIGADO = True
VOLUME = 0.7          # 0 a 1
_cache = {}


def _carregar(nome):
    if nome in _cache:
        return _cache[nome]
    som = None
    for ext in (".ogg", ".wav", ".mp3"):
        arq = os.path.join(PASTA, nome + ext)
        if os.path.exists(arq):
            import miniaudio
            d = miniaudio.decode_file(arq, output_format=miniaudio.SampleFormat.FLOAT32, nchannels=1, sample_rate=48000)
            som = np.frombuffer(d.samples, dtype=np.float32).copy()
            break
    _cache[nome] = som
    return som


def tocar(nome, esperar=False):
    """Toca sons/<nome>.ogg (ou .wav/.mp3). Sem o arquivo, fica quieto."""
    if TESTE or not LIGADO or VOLUME <= 0:
        return
    try:
        som = _carregar(nome)
        if som is None:
            return
        import sounddevice as sd
        sd.play(som * VOLUME, 48000, blocking=esperar)
    except Exception:
        pass


def tem(nome):
    return _carregar(nome) is not None
