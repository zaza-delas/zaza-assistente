# Zaza Assistente v0.2 (o motor)
# Fica ouvindo "hey / yo / sup zaza"; quando ouve, grava o pedido, transcreve
# com o Whisper (no seu PC) e manda pras rotinas e pro comandos.py.
#
#   pythonw ui.py                        -> com rosto, ícone e janela (normal)
#   python assistente.py                 -> só a janela preta, sem interface
#   python assistente.py --arquivo x.wav -> testa com um áudio (16 kHz mono)
import os, sys, json, time, queue, threading, collections, numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
os.chdir(AQUI)
for _s in (sys.stdout, sys.stderr):              # emoji no log não pode derrubar nada
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
sys.path.insert(0, AQUI)

import config as C
import acoes, voz, comandos, rotinas, sons
from openwakeword.model import Model
from openwakeword.vad import VAD

BLOCO = 1280                  # 80 ms de áudio a 16 kHz
LINGUAS = ("pt", "en", "es")
INICIO_WAKE = {"hey", "hei", "ei", "yo", "sup", "zaza", "sasa", "zazza", "zasa"}
HISTORICO = collections.deque(maxlen=300)
ARQ_HIST = os.path.join(AQUI, "historico.jsonl")     # fica salvo: sobrevive ao fechar (e é a base pra ele aprender)


def carregar_historico():
    try:
        with open(ARQ_HIST, encoding="utf-8") as f:
            linhas = f.readlines()
    except FileNotFoundError:
        return
    for l in linhas[-300:]:
        try:
            HISTORICO.appendleft(json.loads(l))
        except Exception:
            pass
    if len(linhas) > 5000:                          # arquivo não cresce sem fim: guarda as 3000 últimas
        with open(ARQ_HIST, "w", encoding="utf-8") as f:
            f.writelines(linhas[-3000:])


carregar_historico()
_log_arq = None


def log(*a):
    global _log_arq
    linha = time.strftime("%H:%M:%S") + " " + " ".join(str(x) for x in a)
    try:
        print(linha, flush=True)
    except Exception:
        pass                                   # pythonw não tem console
    try:
        if _log_arq is None:
            _log_arq = open(os.path.join(AQUI, "app.log"), "a", encoding="utf-8")
        _log_arq.write(linha + "\n"); _log_arq.flush()
    except Exception:
        pass


class SemTela:
    """Interface vazia (modo janela preta). A ui.py troca por uma de verdade."""
    def estado(self, e, texto=""): pass
    def volume(self, v): pass
    def historico(self, item): pass


def carregar_whisper(cfg):
    """Placa de vídeo (NVIDIA) primeiro; se não der, processador."""
    from faster_whisper import WhisperModel
    if cfg.get("placa_de_video", True):
        try:
            import glob, site
            for base in site.getsitepackages() + [site.getusersitepackages()]:
                for d in glob.glob(os.path.join(base, "nvidia", "*", "bin")):
                    os.add_dll_directory(d)
                    os.environ["PATH"] = d + os.pathsep + os.environ["PATH"]
            w = WhisperModel(cfg["whisper"], device="cuda", compute_type="float16")
            w.transcribe(np.zeros(16000, np.float32), language="pt")   # testa de verdade
            log("🎮 Whisper na placa de vídeo")
            return w, "placa de vídeo"
        except Exception as e:
            log("💻 placa de vídeo não deu (", type(e).__name__, str(e)[:120], "), usando o processador")
    w = WhisperModel(cfg["whisper"], device="cpu", compute_type="int8",
                     cpu_threads=cfg.get("whisper_threads", 4))
    return w, "processador"


class Assistente:
    def __init__(self, tela=None):
        self.tela = tela or SemTela()
        self.cfg = C.ler()
        def m(n):
            p = os.path.join(AQUI, "modelos", n)
            if os.path.exists(p):
                return p
            import openwakeword                     # os modelos padrão ficam dentro do openwakeword
            return os.path.join(os.path.dirname(openwakeword.__file__), "resources", "models", n)
        self.oww = Model(wakeword_models=[m("hey_zaza.onnx")], inference_framework="onnx",
                         melspec_model_path=m("melspectrogram.onnx"),
                         embedding_model_path=m("embedding_model.onnx"))
        self.vad = VAD(model_path=m("silero_vad.onnx"))
        log("carregando o Whisper", self.cfg["whisper"], "(1ª vez baixa o modelo, demora)...")
        self.whisper, self.onde = carregar_whisper(self.cfg)
        voz.ao_volume = self.tela.volume
        voz.ao_comecar = lambda txt: self.tela.estado("falando", txt)
        voz.ao_terminar = self._fala_acabou
        voz.ao_log = log
        acoes._falar = voz.falar
        self.aplicar_config(self.cfg)
        self.estado = "esperando"
        self.run = 0
        self.gravado = []
        self.ocupado = False
        self.pausado = False
        self.reabrir_mic = False
        self.ultima = None
        self.seguidas = 0

    def aplicar_config(self, cfg):
        """Muda na hora o que dá pra mudar sem reiniciar."""
        self.cfg = cfg
        self.limiar, self.seguidos = C.sensibilidade(cfg.get("sensibilidade", 5))
        voz.VOZES.update(cfg.get("vozes", {}))
        acoes.CONFIG = cfg
        acoes.NAVEGADOR = cfg.get("navegador", "brave")
        sons.LIGADO = cfg.get("sons_ligados", True)
        sons.VOLUME = max(0, min(100, cfg.get("volume_sons", 70))) / 100

    def _fala_acabou(self):
        if self.estado == "esperando" and not self.ocupado:
            self.tela.estado("esperando")

    def registrar(self, ouviu, lingua, fez, resposta):
        item = {"dia": time.strftime("%d/%m"), "hora": time.strftime("%H:%M"), "ouviu": ouviu, "lingua": lingua,
                "fez": fez, "resposta": resposta or ""}
        HISTORICO.appendleft(item)
        try:
            with open(ARQ_HIST, "a", encoding="utf-8") as f:
                f.write(json.dumps(item, ensure_ascii=False) + "\n")
        except Exception as e:
            log("histórico: " + repr(e)[:100])
        self.tela.historico(item)

    # ---------- uma fatia de 80 ms de áudio ----------
    def ouvir(self, bloco):
        if self.pausado:
            return
        nota = list(self.oww.predict(bloco).values())[0]
        self.run = self.run + 1 if nota > self.limiar else 0

        if self.run >= self.seguidos and self.estado == "esperando" and not self.ocupado:
            self.run = 0
            self.acordou()
            return

        if self.estado == "gravando":
            self.gravado.append(bloco)
            rms = float(np.sqrt(np.mean((bloco.astype(np.float32) / 32768) ** 2)))
            self.tela.volume(min(1.0, rms * 12))
            fala = self.vad.predict(bloco, frame_size=640) > 0.5
            agora = len(self.gravado) * 0.08
            if fala:
                self.ultimo_som = agora
                self.ja_falou = True
            silencio = agora - self.ultimo_som
            if (self.ja_falou and silencio > 0.9) or agora > 8 or (not self.ja_falou and agora > 3.5):
                self.terminou()

    def acordou(self):
        log("👂 acordei")
        voz.parar()
        self.tela.estado("ouvindo", "")
        sons.tocar("acordar")
        self.estado = "gravando"
        self.gravado, self.ultimo_som, self.ja_falou = [], 0, False
        self.vad.reset_states()

    def cancelar(self):
        """Atalho de calar: para a fala e descarta o que estava gravando."""
        voz.parar()
        self.estado = "esperando"
        self.oww.reset()
        self.tela.estado("esperando")

    def terminou(self):
        self.estado = "esperando"
        self.oww.reset()
        if not self.ja_falou:
            log("… nada falado, voltei a esperar")
            self.tela.estado("esperando")
            self.seguidas = 0
            return
        audio = np.concatenate(self.gravado).astype(np.float32) / 32768
        self.ocupado = True
        self.tela.estado("pensando", "…")
        threading.Thread(target=self.entender, args=(audio,), daemon=True).start()

    # ---------- Whisper + rotinas + comandos ----------
    def entender(self, audio):
        perguntou = False
        try:
            t = time.time()
            _, _, probs = self.whisper.detect_language(audio)
            lingua = max((p for p in probs if p[0] in LINGUAS), key=lambda p: p[1])[0]
            dica = self.cfg.get("dica_whisper", {}).get(lingua, "")
            falas = [f for r in rotinas.ler() if r.get("ligada", True) for f in r.get("falas", [])]
            if falas:                                   # ajuda o Whisper a acertar as suas frases
                dica = (dica + " " + ". ".join(falas[:40]) + ".").strip()
            segs, _ = self.whisper.transcribe(audio, language=lingua, beam_size=1, without_timestamps=True,
                                              initial_prompt=dica or None)
            texto = " ".join(s.text for s in segs).strip()
            frase = acoes.limpar(texto)
            pal = frase.split()
            while pal and pal[0] in INICIO_WAKE:
                pal.pop(0)
            frase = " ".join(pal)
            log(f"📝 ({lingua}, {time.time() - t:.1f}s) {texto!r} -> {frase!r}")
            self.ultima = (lingua, frase)
            if not frase:
                self.tela.estado("esperando")
                return
            self.tela.estado("pensando", frase)

            acoes.FEITO.clear()
            r = rotinas.achar(frase)
            if r:
                log("⚙ rotina:", r["nome"])
                self.registrar(frase, lingua, "Rotina: " + r["nome"], "")
                rotinas.rodar(r, lingua, log)
                return

            resposta = comandos.responder(frase, lingua)
            self.registrar(frase, lingua, ", ".join(acoes.FEITO) or ("respondeu" if resposta else "nada"), resposta)
            for x in acoes.FEITO:
                if x.startswith("pesquisa") or "duckduckgo" in x or "tavily" in x:
                    log("   " + x)
            if resposta:
                voz.falar(resposta, lingua)
                if resposta.endswith("?") and self.seguidas < 2:   # perguntou algo: ouve a resposta sem wake word
                    voz.esperar_fim(12)
                    perguntou = True
                    self.seguidas += 1
            if not perguntou:
                self.seguidas = 0
        except Exception as e:
            log("❌ erro:", repr(e))
        finally:
            self.ocupado = False
            if perguntou:
                self.acordou()
            elif not voz.falando():
                time.sleep(1.2)                       # deixa ler a legenda
                if self.estado == "esperando" and not voz.falando() and not self.ocupado:
                    self.tela.estado("esperando")

    # ---------- fontes de áudio ----------
    def microfone(self):
        import sounddevice as sd
        primeira = True
        while True:
            fila = queue.Queue()
            disp = C.achar_microfone(self.cfg.get("microfone"))
            self.reabrir_mic = False
            try:
                with sd.InputStream(samplerate=16000, channels=1, dtype="int16", blocksize=BLOCO,
                                    device=disp, callback=lambda d, f, t, s: fila.put(d[:, 0].copy())):
                    if primeira:
                        log(f"✅ pronto ({self.onde}). Fala \"hey zaza\", \"yo zaza\" ou \"sup zaza\".")
                        primeira = False
                    else:
                        log("🎙 microfone trocado")
                    while not self.reabrir_mic:
                        try:
                            self.ouvir(fila.get(timeout=1))
                        except queue.Empty:
                            pass
            except Exception as e:
                log("❌ microfone:", repr(e), "(tentando de novo em 3 s)")
                time.sleep(3)

    def arquivo(self, caminho):
        import soundfile as sf
        a, sr = sf.read(caminho, dtype="int16")
        assert sr == 16000, "o teste precisa de áudio 16 kHz"
        if a.ndim > 1:
            a = a[:, 0]
        a = np.concatenate([a, np.zeros(16000 * 2, np.int16)])
        for i in range(0, len(a) - BLOCO, BLOCO):
            self.ouvir(a[i:i + BLOCO])
            while self.ocupado:
                time.sleep(0.05)


if __name__ == "__main__":
    z = Assistente()
    try:
        if "--arquivo" in sys.argv:
            z.arquivo(sys.argv[sys.argv.index("--arquivo") + 1])
        else:
            z.microfone()
    except KeyboardInterrupt:
        log("tchau")
