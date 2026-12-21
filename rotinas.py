# Rotinas e comandos criados na janela (rotinas.json).
# Cada uma: {"nome", "falas": [...], "passos": [{"tipo", "valor"}], "ligada", "tipo": "rotina"|"comando"}
import json, os, time, threading
import acoes
from acoes import limpar

AQUI = os.path.dirname(os.path.abspath(__file__))
ARQ = os.path.join(AQUI, "rotinas.json")
_trava = threading.Lock()

TIPOS = ["Abrir programa", "Fechar programa", "Abrir site", "Pesquisar no Google", "Volume em",
         "Mudo", "Pausar ou tocar", "Próxima música", "Timer", "Esperar", "Falar"]

# nome falado/digitado -> como abrir e o .exe pra fechar
PROGRAMAS = {
    "cs":       ("steam://rungameid/730", "cs2.exe"),
    "cs2":      ("steam://rungameid/730", "cs2.exe"),
    "counter":  ("steam://rungameid/730", "cs2.exe"),
    "steam":    ("steam://open/main", "steam.exe"),
    "spotify":  ("spotify:", "Spotify.exe"),
    "discord":  ("discord://", "Discord.exe"),
    "chrome":   ("chrome", "chrome.exe"),
    "youtube":  ("https://www.youtube.com", None),
    "obs":      ("obs64", "obs64.exe"),   # se não abrir, escolha o .exe na janela
    "whatsapp": ("whatsapp:", "WhatsApp.exe"),
}

EXEMPLOS = [
    {"nome": "Modo jogo", "tipo": "rotina", "ligada": True, "falas": ["modo jogo", "game mode", "modo juego"],
     "passos": [{"tipo": "Fechar programa", "valor": "Chrome"}, {"tipo": "Abrir programa", "valor": "Discord"},
                {"tipo": "Abrir programa", "valor": "CS"}, {"tipo": "Volume em", "valor": "40"}]},
    {"nome": "Boa noite", "tipo": "rotina", "ligada": False, "falas": ["boa noite", "good night", "buenas noches"],
     "passos": [{"tipo": "Pausar ou tocar", "valor": ""}, {"tipo": "Volume em", "valor": "20"},
                {"tipo": "Falar", "valor": "Boa noite, Zaza"}]},
]


def ler():
    try:
        with open(ARQ, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        gravar(EXEMPLOS)
        return json.loads(json.dumps(EXEMPLOS))
    except Exception:
        return []


def gravar(lista):
    with _trava:
        tmp = ARQ + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(lista, f, ensure_ascii=False, indent=2)
        os.replace(tmp, ARQ)


def achar(frase):
    """A rotina cuja fala aparece na frase (a fala mais comprida ganha)."""
    f = f" {limpar(frase)} "
    melhor, tam = None, 0
    for r in ler():
        if not r.get("ligada", True):
            continue
        for fala in r.get("falas", []):
            fl = limpar(fala)
            if fl and f" {fl} " in f and len(fl) > tam:
                melhor, tam = r, len(fl)
    return melhor


def _numero(txt, padrao=0):
    try:
        return float(str(txt).replace("%", "").replace(",", ".").split()[0])
    except Exception:
        return padrao


def passo(p, lingua="pt", log=print):
    tipo, valor = p.get("tipo"), (p.get("valor") or "").strip()
    chave = limpar(valor)
    if tipo == "Abrir programa":
        alvo = PROGRAMAS.get(chave, (None,))[0]
        if alvo == "chrome":
            acoes.abrir_no_navegador("", "chrome")
        elif alvo and alvo.startswith("http"):
            acoes.abrir_no_navegador(alvo)
        elif alvo:
            acoes.abrir(alvo)
        elif ":" in valor or os.path.exists(valor):
            acoes.abrir(valor)
        else:
            import programas
            if not programas.abrir(valor):
                acoes.abrir(valor)
    elif tipo == "Fechar programa":
        exe = PROGRAMAS.get(chave, (None, None))[1]
        if not exe and not valor.lower().endswith(".exe"):
            import programas
            if programas.fechar(valor):
                return
        acoes.fechar(os.path.basename(exe or (valor if valor.lower().endswith(".exe") else valor + ".exe")))
    elif tipo == "Abrir site":
        acoes.abrir_no_navegador(valor if "://" in valor else "https://" + valor)
    elif tipo == "Pesquisar no Google":
        acoes.pesquisar(valor)
    elif tipo == "Volume em":
        acoes.volume_em(int(_numero(valor, 50)))
    elif tipo == "Mudo":
        acoes.mudo()
    elif tipo == "Pausar ou tocar":
        acoes.play_pause()
    elif tipo == "Próxima música":
        acoes.proxima()
    elif tipo == "Timer":
        seg = acoes.achar_tempo(valor) or int(_numero(valor, 0) * 60)
        if seg:
            acoes.timer(seg, acoes.fala(lingua, "Deu o tempo!", "Time's up!", "¡Se acabó el tiempo!"), lingua)
    elif tipo == "Esperar":
        time.sleep(min(60, _numero(valor, 1)))
    elif tipo == "Falar":
        import voz
        voz.falar(valor, lingua)
        voz.esperar_fim(20)
    else:
        log("passo desconhecido:", tipo)


def rodar(r, lingua="pt", log=print):
    for p in r.get("passos", []):
        try:
            passo(p, lingua, log)
        except Exception as e:
            log("❌ passo", p, repr(e))
        time.sleep(0.15)
