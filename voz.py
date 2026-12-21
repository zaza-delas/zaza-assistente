# Voz: fala com Edge TTS (precisa de internet) e cai pra voz do Windows se falhar.
# Enquanto fala, manda o volume (0 a 1) pro rosto mexer a boca.
import asyncio, threading, subprocess, numpy as np, os, hashlib, time

CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache_voz")
VOZES = {"pt": "pt-BR-FranciscaNeural", "en": "en-US-AndrewMultilingualNeural", "es": "es-CO-SalomeNeural"}
VELOCIDADE = "+10%"
TESTE = os.environ.get("ZAZA_TESTE") == "1"

# ganchos que o assistente pluga (rosto)
ao_volume = lambda v: None
ao_comecar = lambda texto: None
ao_terminar = lambda: None
ao_log = lambda txt: None

_ps = None          # processo da voz do Windows, se estiver falando por ela
_gen = 0            # muda a cada fala nova / parar, pra fala velha não tocar
_fim = threading.Event(); _fim.set()


def _sd():
    import sounddevice
    return sounddevice


def bip(freq=880, dur=0.12, vol=0.25):
    if TESTE:
        return
    try:
        t = np.arange(int(16000 * dur)) / 16000
        onda = (np.sin(2 * np.pi * freq * t) * vol * np.minimum(1, (dur - t) * 40)).astype(np.float32)
        _sd().play(onda, 16000, blocking=True)
    except Exception:
        pass


async def _edge(texto, voz):
    import edge_tts
    audio = b""
    async for c in edge_tts.Communicate(texto, voz, rate=VELOCIDADE).stream():
        if c["type"] == "audio":
            audio += c["data"]
    return audio


def envelope(som, sr, passo=0.04):
    """Volume de cada pedacinho de 40 ms, de 0 a 1 (é o que abre a boca)."""
    n = int(sr * passo)
    if len(som) < n:
        return np.zeros(1)
    x = som[: len(som) // n * n].astype(np.float32).reshape(-1, n) / 32768
    rms = np.sqrt((x ** 2).mean(axis=1))
    topo = np.percentile(rms, 95) + 1e-6
    return np.clip(rms / topo, 0, 1)


def mp3_de(texto, lingua):
    voz_ = VOZES.get(lingua, VOZES["pt"])
    arq = os.path.join(CACHE, hashlib.md5(f"{voz_}|{VELOCIDADE}|{texto}".encode()).hexdigest() + ".mp3")
    if os.path.exists(arq):
        return open(arq, "rb").read()          # já falou isso antes: instantâneo e sem internet
    erro = None
    for tentativa in range(3):                 # a voz boa tenta 3 vezes antes de desistir
        try:
            mp3 = asyncio.run(asyncio.wait_for(_edge(texto, voz_), 10 + 5 * tentativa))
            if mp3:
                break
            erro = RuntimeError("voz veio vazia")
        except Exception as e:
            erro = e
            ao_log(f"voz boa falhou (tentativa {tentativa + 1}): {e!r}"[:200])
    else:
        raise erro
    if len(texto) < 80:
        os.makedirs(CACHE, exist_ok=True)
        open(arq, "wb").write(mp3)
    return mp3


_wav_tmp = os.path.join(CACHE, "_falando.wav")


def _tocar(som, sr):
    """Toca pelo sounddevice; se o Windows recusar, toca pelo winsound (nunca troca de voz por isso)."""
    try:
        _sd().play(som, sr)
        return "sd"
    except Exception as e:
        ao_log("som pelo sounddevice falhou, usando winsound: " + repr(e)[:150])
    import wave, winsound
    os.makedirs(CACHE, exist_ok=True)
    with wave.open(_wav_tmp, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(som.tobytes())
    winsound.PlaySound(_wav_tmp, winsound.SND_FILENAME | winsound.SND_ASYNC)
    return "winsound"


def _voz_windows(texto, lingua, minha_vez):
    global _ps
    cultura = {"pt": "pt-BR", "en": "en-US", "es": "es"}.get(lingua, "pt-BR")
    txt = texto.replace("'", "''")
    ps = ("Add-Type -AssemblyName System.Speech; $s=New-Object System.Speech.Synthesis.SpeechSynthesizer; "
          f"$v=$s.GetInstalledVoices()|?{{$_.VoiceInfo.Culture.Name -like '{cultura}*'}}|select -First 1; "
          "if($v){$s.SelectVoice($v.VoiceInfo.Name)}; "
          f"$s.Speak('{txt}')")
    _ps = subprocess.Popen(["powershell", "-NoProfile", "-Command", ps], creationflags=0x08000000)
    ao_comecar(texto)
    t = 0
    while _ps.poll() is None and minha_vez == _gen:     # sem o som na mão: boca "de mentira"
        ao_volume(abs(np.sin(t * 11)) * (0.4 + 0.6 * abs(np.sin(t * 2.7))))
        t += 0.04; time.sleep(0.04)
    ao_volume(0.0)


def _falar(texto, lingua, minha_vez):
    try:
        try:
            mp3 = mp3_de(texto, lingua)
        except Exception as e:
            ao_log("voz do Windows (último caso, a voz boa não veio): " + repr(e)[:150])
            if minha_vez == _gen:
                _voz_windows(texto, lingua, minha_vez)
            return
        import miniaudio
        d = miniaudio.decode(mp3, output_format=miniaudio.SampleFormat.SIGNED16, nchannels=1, sample_rate=48000)
        som = np.frombuffer(d.samples, dtype=np.int16).copy()
        env = envelope(som, 48000)
        if minha_vez != _gen:
            return
        ao_comecar(texto)
        _tocar(som, 48000)
        ini = time.time()
        while minha_vez == _gen:
            i = int((time.time() - ini) / 0.04)
            if i >= len(env):
                break
            ao_volume(float(env[i]))
            time.sleep(0.04)
        ao_volume(0.0)
    except Exception as e:
        ao_log("erro na fala: " + repr(e)[:200])
    finally:
        if minha_vez == _gen:
            _fim.set()
            ao_terminar()


def falar(texto, lingua="pt"):
    """Fala sem travar o resto. Chamar de novo ou parar() corta a fala anterior."""
    global _gen
    if not texto:
        return
    if TESTE:
        print("   fala:", texto)
        return
    parar()
    _gen += 1
    _fim.clear()
    threading.Thread(target=_falar, args=(texto, lingua, _gen), daemon=True).start()


def falando():
    return not _fim.is_set()


def esperar_fim(limite=15):
    _fim.wait(limite)


def parar():
    global _ps, _gen
    _gen += 1
    _fim.set()
    if TESTE:
        return
    try:
        _sd().stop()
    except Exception:
        pass
    if _ps and _ps.poll() is None:
        _ps.kill()
    _ps = None
    try:
        import winsound
        winsound.PlaySound(None, 0)
    except Exception:
        pass
    try:
        ao_volume(0.0)
    except Exception:
        pass
