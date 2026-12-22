# Ajustes do assistente (config.json). A aba Ajustes da janela grava aqui.
import json, os, sys, threading

AQUI = os.path.dirname(os.path.abspath(__file__))
ARQ = os.path.join(AQUI, "config.json")
_trava = threading.Lock()

# dicas antigas: se o config.json salvou a de fábrica, troca pela nova
DICAS_VELHAS = {'pt': 'Abre o CS. Abre o YouTube no Chrome. Abre o Spotify. Fecha o Discord. Aumenta o volume. Próxima música. Timer de 10 minutos. Pesquisa no Google.', 'en': 'Open CS. Open YouTube in Chrome. Open Spotify. Close Discord. Turn it up. Next song. Set a timer for 10 minutes. Search Google for.', 'es': 'Abre el CS. Abre YouTube en Chrome. Abre Spotify. Cierra Discord. Sube el volumen. Siguiente canción. Temporizador de 10 minutos. Busca en Google.'}

PADRAO = {
    "lingua": "pt",                 # pt, en ou es: ouve e responde só nessa língua
    "whisper": "small",
    "whisper_threads": 4,
    "placa_de_video": True,
    "sensibilidade": 5,
    "microfone": None,
    "vozes": {"pt": "pt-BR-FranciscaNeural", "en": "en-US-AndrewMultilingualNeural", "es": "es-CO-SalomeNeural"},
    "mostrar_legenda": True,
    "posicao": "meio",              # meio, direita, esquerda ou livre (arrastado: rosto_x/rosto_y)
    "rosto_x": None,
    "rosto_y": None,
    "rosto_tamanho": 1.0,
    "iniciar_com_windows": False,
    "navegador": "brave",
    "pesquisa_abre_navegador": True,
    "sons_ligados": True,
    "volume_sons": 70,
    "atualizar_sozinho": True,
    "atalho_calar": "Ctrl+Alt+Z",
    "dica_whisper": {
        "pt": "Abre o CS. Abre o YouTube no Chrome. Abre o Instagram no Brave. Abre o Spotify. Fecha o Discord. Aumenta o volume. Próxima música. Timer de 10 minutos. Pesquisa no Google. Desliga o PC.",
        "en": "Open CS. Open YouTube in Chrome. Open Instagram in Brave. Open Spotify. Close Discord. Turn it up. Next song. Set a timer for 10 minutes. Search Google for. Shut down the PC.",
        "es": "Abre el CS. Abre YouTube en Chrome. Abre Instagram en Brave. Abre Spotify. Cierra Discord. Sube el volumen. Siguiente canción. Temporizador de 10 minutos. Busca en Google. Apaga el PC.",
    },
}

VOZES_OPCOES = {
    "pt": [["pt-BR-FranciscaNeural", "Francisca"], ["pt-BR-AntonioNeural", "Antonio"]],
    "en": [["en-US-AndrewMultilingualNeural", "Andrew"], ["en-US-AvaMultilingualNeural", "Ava"],
           ["en-US-BrianMultilingualNeural", "Brian"], ["en-US-EmmaMultilingualNeural", "Emma"]],
    "es": [["es-CO-SalomeNeural", "Salomé (Colômbia)"], ["es-CO-GonzaloNeural", "Gonzalo (Colômbia)"],
           ["es-MX-DaliaNeural", "Dalia (México)"]],
}


def ler():
    cfg = json.loads(json.dumps(PADRAO))
    try:
        with open(ARQ, encoding="utf-8") as f:
            salvo = json.load(f)
        # v0.1 usava sensibilidade_limiar: vira sensibilidade 5
        salvo.pop("sensibilidade_limiar", None); salvo.pop("frames_seguidos", None)
        for k, v in salvo.items():
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
    except FileNotFoundError:
        pass
    for lg, txt in DICAS_VELHAS.items():
        if cfg["dica_whisper"].get(lg) == txt:
            cfg["dica_whisper"][lg] = PADRAO["dica_whisper"][lg]
    return cfg


LINGUAS = ("pt", "en", "es")
NOMES_LINGUA = {"pt": "Português", "en": "English", "es": "Español"}


def lingua(cfg):
    lg = (cfg or {}).get("lingua")
    return lg if lg in LINGUAS else "pt"


def gravar(cfg):
    with _trava:
        tmp = ARQ + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        os.replace(tmp, ARQ)


def sensibilidade(n):
    """1 = quase nunca acorda à toa ... 10 = acorda fácil. Devolve (limiar, quadros seguidos)."""
    n = max(1, min(10, int(n)))
    limiar = round(0.9 - (n - 1) * 0.08, 2)          # 1 -> 0.90, 5 -> 0.58, 10 -> 0.18
    seguidos = 4 if n <= 3 else 3 if n <= 7 else 2
    return limiar, seguidos


def microfones():
    """Lista de microfones (sem repetir o mesmo aparelho em cada driver do Windows)."""
    try:
        import sounddevice as sd
        padrao = sd.default.hostapi
        lista = []
        for i, d in enumerate(sd.query_devices()):
            if d["max_input_channels"] > 0 and d["hostapi"] == padrao and d["name"] not in lista:
                lista.append(d["name"])
        return lista
    except Exception:
        return []


def achar_microfone(nome):
    if not nome:
        return None
    try:
        import sounddevice as sd
        for i, d in enumerate(sd.query_devices()):
            if d["name"] == nome and d["max_input_channels"] > 0:
                return i
    except Exception:
        pass
    return None


# ---------- ligar junto com o Windows ----------
def _atalho_inicio():
    pasta = os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs", "Startup")
    return os.path.join(pasta, "Zaza Assistente.vbs")


def iniciar_com_windows(ligar):
    if sys.platform != "win32":
        return False
    arq = _atalho_inicio()
    if ligar:
        pyw = os.path.join(AQUI, "venv", "Scripts", "pythonw.exe")
        ui = os.path.join(AQUI, "ui.py")
        with open(arq, "w", encoding="utf-8") as f:
            f.write('Set s = CreateObject("WScript.Shell")\r\n')
            f.write(f's.CurrentDirectory = "{AQUI}"\r\n')
            f.write(f's.Run """{pyw}"" ""{ui}"" --escondido", 0, False\r\n')
    elif os.path.exists(arq):
        os.remove(arq)
    return True


# ---------- chaves (Gemini, Tavily): ficam só no seu PC, fora do GitHub ----------
ARQ_CHAVES = os.path.join(AQUI, "chaves.json")


def ler_chaves():
    try:
        with open(ARQ_CHAVES, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def gravar_chaves(d):
    atual = ler_chaves()
    atual.update({k: (v or "").strip() for k, v in d.items()})
    with open(ARQ_CHAVES, "w", encoding="utf-8") as f:
        json.dump(atual, f, indent=2)
