# Funções prontas que o comandos.py usa. Não precisa mexer aqui pra criar comando.
import os, re, sys, subprocess, threading, unicodedata, urllib.parse, datetime

TESTE = os.environ.get("ZAZA_TESTE") == "1"   # no teste só anota o que faria
CONFIG = {}                                     # config.json (o assistente preenche)
FEITO = []                                      # lista do que foi feito (pro teste)
_falar = None                                   # o assistente pluga a voz aqui


def _log(acao):
    FEITO.append(acao)
    try:
        print("   ->", acao, flush=True)
    except Exception:
        pass


# ---------------- texto ----------------
def limpar(txt):
    txt = unicodedata.normalize("NFD", txt.lower())
    txt = "".join(c for c in txt if unicodedata.category(c) != "Mn")
    txt = re.sub(r"[^\w\s]", " ", txt)
    return re.sub(r"\s+", " ", txt).strip()


def tem(frase, palavras):
    f = f" {limpar(frase)} "
    return any(f" {limpar(p)} " in f for p in palavras)


def fala(lingua, pt, en, es):
    """Escolhe a frase da língua; se for lista, sorteia uma."""
    import random
    x = {"pt": pt, "en": en, "es": es}.get(lingua, pt)
    return random.choice(x) if isinstance(x, (list, tuple)) else x


def depois_de(frase, gatilhos):
    """'pesquisa no google preco do ps5' -> 'preco do ps5'"""
    f = limpar(frase)
    for g in gatilhos:
        g = limpar(g)
        m = re.search(rf"(^| ){re.escape(g)} (.+)$", f)
        if m:
            resto = re.sub(r"^(no google|on google|en google|por|for|sobre|about) ", "", m.group(2))
            return resto.strip() or None
    return None


# ---------------- abrir / fechar ----------------
def abrir(alvo):
    _log(f"abrir {alvo}")
    if TESTE:
        return
    if ":" in alvo or os.path.exists(alvo):        # steam://, spotify:, C:\...\programa.exe
        os.startfile(alvo)
    else:                                           # nome solto: o Windows procura (ex.: notepad, obs64)
        subprocess.Popen(["cmd", "/c", "start", "", alvo], creationflags=0x08000000)


NAVEGADOR = "brave"          # brave | chrome | edge | padrao (as Ajustes mudam isto)
_EXES = {
    "brave": [r"%ProgramFiles%\BraveSoftware\Brave-Browser\Application\brave.exe",
              r"%ProgramFiles(x86)%\BraveSoftware\Brave-Browser\Application\brave.exe",
              r"%LocalAppData%\BraveSoftware\Brave-Browser\Application\brave.exe"],
    "chrome": [r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
               r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
               r"%LocalAppData%\Google\Chrome\Application\chrome.exe"],
    "edge": [r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
             r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"],
}
NOME_NAVEGADOR = {"brave": "Brave", "chrome": "Chrome", "edge": "Edge", "padrao": "navegador"}


def exe_navegador(qual=None):
    for c in _EXES.get(qual or NAVEGADOR, []):
        p = os.path.expandvars(c)
        if os.path.exists(p):
            return p
    return None


# ---------------- perfis (Chrome/Brave/Edge com mais de um perfil) ----------------
# Sem dizer o perfil, o Chrome abre a tela "Quem está usando o Chrome?" e o site não abre.
# Então sempre vai um perfil: o que você falou ("no chrome do isaias espanhol") ou o último que você usou.
_DADOS = {"chrome": r"%LocalAppData%\Google\Chrome\User Data",
          "brave": r"%LocalAppData%\BraveSoftware\Brave-Browser\User Data",
          "edge": r"%LocalAppData%\Microsoft\Edge\User Data"}


def _estado_local(qual):
    import json
    p = os.path.join(os.path.expandvars(_DADOS.get(qual, "")), "Local State")
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f).get("profile", {})
    except Exception:
        return {}


def perfis(qual):
    """{'Profile 2': 'isaias espanhol', 'Default': 'isaiah', ...} (nome limpo)"""
    cache = _estado_local(qual).get("info_cache", {})
    return {pasta: limpar(info.get("name") or info.get("shortcut_name") or "") for pasta, info in cache.items()}


def perfil_falado(frase, qual):
    """Acha o nome de um perfil na frase. Devolve (pasta, nome) ou (None, None)."""
    ps = {k: v for k, v in perfis(qual).items() if v}
    for pasta, nome in sorted(ps.items(), key=lambda x: len(x[1]), reverse=True):
        if tem(frase, [nome]):
            return pasta, nome
    # palavra que só um perfil tem ("no chrome do espanhol")
    for pasta, nome in ps.items():
        for w in nome.split():
            if len(w) >= 4 and sum(w in n.split() for n in ps.values()) == 1 and tem(frase, [w]):
                return pasta, w
    return None, None


def perfil_padrao(qual):
    st = _estado_local(qual)
    ultimo = st.get("last_used")
    if ultimo:
        return ultimo
    return "Default" if st.get("info_cache") else None


def abrir_no_navegador(url="", qual=None, perfil=None):
    qual = qual or NAVEGADOR
    if qual in _DADOS:
        perfil = perfil or perfil_padrao(qual)
    else:
        perfil = None
    _log(f"{qual} {url}" + (f" [perfil {perfil}]" if perfil else ""))
    if TESTE:
        return
    extra = [f"--profile-directory={perfil}"] if perfil else []
    exe = exe_navegador(qual)
    if exe:
        subprocess.Popen([exe] + extra + ([url] if url else []))
    elif qual in ("brave", "chrome", "edge"):          # não achou o .exe: o Windows procura
        nome = {"brave": "brave", "chrome": "chrome", "edge": "msedge"}[qual]
        subprocess.Popen(["cmd", "/c", "start", "", nome] + extra + ([url] if url else []), creationflags=0x08000000)
    elif url:
        os.startfile(url)


abrir_no_chrome = abrir_no_navegador     # nome antigo


# ---------------- sites ("abre o instagram no chrome") ----------------
# palavra que você fala -> (nome falado, endereço). Quer outro? Copia uma linha.
SITES = {
    "youtube": ("YouTube", "https://www.youtube.com"),
    "instagram": ("Instagram", "https://www.instagram.com"), "insta": ("Instagram", "https://www.instagram.com"),
    "gmail": ("Gmail", "https://mail.google.com"), "email": ("Gmail", "https://mail.google.com"),
    "github": ("GitHub", "https://github.com"), "git hub": ("GitHub", "https://github.com"),
    "google drive": ("Drive", "https://drive.google.com"), "drive": ("Drive", "https://drive.google.com"),
    "google docs": ("Docs", "https://docs.google.com"), "planilha": ("Planilhas", "https://sheets.google.com"),
    "agenda": ("Agenda", "https://calendar.google.com"), "calendar": ("Agenda", "https://calendar.google.com"),
    "google": ("Google", "https://www.google.com"),
    "chatgpt": ("ChatGPT", "https://chatgpt.com"), "chat gpt": ("ChatGPT", "https://chatgpt.com"),
    "gemini": ("Gemini", "https://gemini.google.com"), "claude": ("Claude", "https://claude.ai"),
    "twitter": ("X", "https://x.com"), "tiktok": ("TikTok", "https://www.tiktok.com"), "tik tok": ("TikTok", "https://www.tiktok.com"),
    "reddit": ("Reddit", "https://www.reddit.com"), "twitch": ("Twitch", "https://www.twitch.tv"),
    "facebook": ("Facebook", "https://www.facebook.com"), "linkedin": ("LinkedIn", "https://www.linkedin.com"),
    "whatsapp": ("WhatsApp", "https://web.whatsapp.com"), "whats": ("WhatsApp", "https://web.whatsapp.com"),
    "netflix": ("Netflix", "https://www.netflix.com"), "spotify": ("Spotify", "https://open.spotify.com"),
    "discord": ("Discord", "https://discord.com/app"), "hotmart": ("Hotmart", "https://app.hotmart.com"),
    "todoist": ("Todoist", "https://app.todoist.com"), "ometv": ("OmeTV", "https://ome.tv"), "ome tv": ("OmeTV", "https://ome.tv"),
}
# esses têm app no PC: sem falar o navegador, "abre o spotify" abre o app
SITES_COM_APP = {"whatsapp", "whats", "netflix", "spotify", "discord"}


def achar_site(texto):
    """'o instagram pra mim' -> ('Instagram', url). Palavra mais comprida primeiro (google drive antes de google)."""
    for k in sorted(SITES, key=len, reverse=True):
        if tem(texto, [k]):
            return k, SITES[k]
    return None, None


# ---------------- desligar / reiniciar o PC ----------------
DESLIGA_PENDENTE = None      # "desligar" ou "reiniciar" quando tem um agendado


def desligar_pc(segundos=15, reiniciar=False):
    """Agenda pelo próprio Windows (ele mostra o aviso). Cancela com cancelar_desligar()."""
    global DESLIGA_PENDENTE
    modo = "/r" if reiniciar else "/s"
    _log(f"{'reiniciar' if reiniciar else 'desligar'} pc {segundos}s")
    DESLIGA_PENDENTE = "reiniciar" if reiniciar else "desligar"
    if TESTE:
        return
    subprocess.run(["shutdown", "/a"], capture_output=True, creationflags=0x08000000)   # troca um que já tava marcado
    subprocess.run(["shutdown", modo, "/t", str(int(segundos))], capture_output=True, creationflags=0x08000000)


def cancelar_desligar():
    global DESLIGA_PENDENTE
    _log("cancelar desligar")
    tinha, DESLIGA_PENDENTE = DESLIGA_PENDENTE, None
    if not TESTE:
        r = subprocess.run(["shutdown", "/a"], capture_output=True, creationflags=0x08000000)
        return tinha is not None or r.returncode == 0
    return tinha is not None


def fechar(exe):
    _log(f"fechar {exe}")
    if not TESTE:
        subprocess.run(["taskkill", "/IM", exe], capture_output=True, creationflags=0x08000000)


def pesquisar(texto):
    abrir_no_navegador("https://www.google.com/search?q=" + urllib.parse.quote(texto))


# ---------------- mídia (teclas de mídia do Windows) ----------------
def _tecla(codigo, vezes=1):
    if TESTE:
        return
    import ctypes
    for _ in range(vezes):
        ctypes.windll.user32.keybd_event(codigo, 0, 0, 0)
        ctypes.windll.user32.keybd_event(codigo, 0, 2, 0)


def mudo():        _log("mudo");        _tecla(0xAD)
def volume_menos(): _log("volume -10"); _tecla(0xAE, 5)
def volume_mais():  _log("volume +10"); _tecla(0xAF, 5)
def volume_em(pct):
    """Zera e sobe de 2 em 2 (cada tecla de volume do Windows = 2%)."""
    pct = max(0, min(100, pct))
    _log(f"volume em {pct}%")
    _tecla(0xAE, 50)
    _tecla(0xAF, round(pct / 2))


def proxima():     _log("proxima");     _tecla(0xB0)
def anterior():    _log("anterior");    _tecla(0xB1)
def play_pause():  _log("play/pause");  _tecla(0xB3)


# ---------------- tempo ----------------
NUMEROS = {
    "um": 1, "uma": 1, "one": 1, "uno": 1, "dois": 2, "duas": 2, "two": 2, "dos": 2,
    "tres": 3, "three": 3, "quatro": 4, "four": 4, "cuatro": 4, "cinco": 5, "five": 5,
    "seis": 6, "six": 6, "sete": 7, "seven": 7, "siete": 7, "oito": 8, "eight": 8, "ocho": 8,
    "nove": 9, "nine": 9, "nueve": 9, "dez": 10, "ten": 10, "diez": 10, "quinze": 15,
    "fifteen": 15, "quince": 15, "vinte": 20, "twenty": 20, "veinte": 20, "trinta": 30,
    "thirty": 30, "treinta": 30, "quarenta": 40, "forty": 40, "cuarenta": 40,
    "cinquenta": 50, "fifty": 50, "cincuenta": 50, "meia": 0.5, "half": 0.5, "media": 0.5,
}
UNIDADES = {"seg": 1, "sec": 1, "min": 60, "hora": 3600, "hour": 3600, "hr": 3600}


def achar_tempo(frase):
    pal = limpar(frase).split()
    total = 0
    for i, p in enumerate(pal):
        n = float(p) if re.fullmatch(r"\d+", p) else NUMEROS.get(p)
        if n is None:
            continue
        for u in pal[i + 1:i + 3]:
            mult = next((v for k, v in UNIDADES.items() if u.startswith(k)), None)
            if mult:
                total += n * mult
                break
    return int(total) or None


def tempo_falado(seg, lingua):
    m, s = divmod(seg, 60)
    h, m = divmod(m, 60)
    nomes = {"pt": ("hora", "minuto", "segundo"), "en": ("hour", "minute", "second"),
             "es": ("hora", "minuto", "segundo")}[lingua]
    e = {"pt": " e ", "en": " and ", "es": " y "}[lingua]
    partes = [f"{v} {n}{'s' if v > 1 else ''}" for v, n in zip((h, m, s), nomes) if v]
    return e.join(partes)


def timer(segundos, aviso, lingua):
    _log(f"timer {segundos}s")
    if TESTE:
        return

    def tocar():
        import sons, time as _t
        for _ in range(2):
            sons.tocar("acordar", esperar=True)
            _t.sleep(0.15)
        if _falar:
            _falar(aviso, lingua)
    t = threading.Timer(segundos, tocar)
    t.daemon = True
    TIMERS.append(t)
    t.start()


TIMERS = []


def cancelar_timers():
    vivos = [t for t in TIMERS if t.is_alive()]
    _log(f"cancelar {len(vivos)} timer(s)")
    for t in vivos:
        t.cancel()
    TIMERS.clear()
    return len(vivos) if not TESTE else 1


def hora_falada(lingua):
    a = datetime.datetime.now()
    return fala(lingua, f"São {a.hour} e {a.minute:02d}", f"It's {a:%I:%M %p}", f"Son las {a.hour} y {a.minute:02d}")
