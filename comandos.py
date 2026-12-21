# =====================================================================
#  COMANDOS DO ZAZA  ->  esta é a SUA parte. Mexa à vontade.
#
#  Como funciona:
#    - `frase` chega minúscula, sem acento e sem pontuação.
#        "Abre o CS, por favor!"  ->  "abre o cs por favor"
#    - `lingua` é "pt", "en" ou "es" (a língua que você falou).
#    - tem(frase, [...])  -> True se a frase tem QUALQUER uma das palavras.
#    - fala(lingua, pt, en, es) -> escolhe a resposta na sua língua.
#      Cada uma pode ser uma frase ou uma LISTA de frases: ele sorteia uma.
#    - O que a função devolver, o assistente fala em voz alta.
#      Devolver None = ele fica quieto.
#
#  Pra criar um comando novo: copie um bloco `if` e troque as palavras.
#  Salvou o arquivo? Reinicie o assistente (ícone perto do relógio > Sair, e abre de novo).
# =====================================================================

import threading
from acoes import *
import acoes, programas, pesquisa

ABRIR = ["abre", "abrir", "abra", "open", "abri", "abrime", "inicia", "start", "launch", "bota", "coloca"]
FECHAR = ["fecha", "fechar", "feche", "close", "cierra", "cerrar", "mata", "kill"]
PERGUNTA = ["o que e", "o que significa", "quem", "qual e", "quanto", "quantos", "quantas", "qual", "quais",
            "quando", "onde", "por que", "porque", "como", "what", "who", "how", "when", "where", "why", "which",
            "que es", "quien", "cuanto", "whats", "whos", "hows", "cuantos", "cual", "cuando", "donde", "por que", "como"]

# navegador falado -> nome no código (a frase mais comprida vem antes)
NAVEGADORES = {"google chrome": "chrome", "chrome": "chrome", "crome": "chrome", "brave": "brave",
               "microsoft edge": "edge", "edge": "edge"}
DESLIGAR = ["desliga", "desligar", "desligue", "turn off", "shut down", "shutdown", "power off",
            "apaga", "apagar", "apague"]
REINICIAR = ["reinicia", "reiniciar", "reinicie", "restart", "reboot"]
PC = ["pc", "computador", "computer", "notebook", "maquina", "computadora", "compu", "ordenador"]
# "para" sozinho não entra: "desliga o pc para mim" é pedido, não cancelamento
CANCELAR = ["cancela", "cancelar", "cancel", "aborta", "abortar", "para de", "parar", "stop", "nao desliga",
            "nao desligue", "dont", "don t", "no apagues", "no lo apagues"]

esperando = None   # quando ele faz uma pergunta, guarda aqui o que tá esperando


# ---------- jeito de responder (sorteia uma) ----------
def ok_abrir(l, x):
    return fala(l, [f"Fechou, abrindo o {x}", f"Já é, {x} na tela", f"Bora, abrindo o {x}"],
                   [f"Bet, opening {x}", f"Say less, {x} coming up", f"I got you, opening {x}"],
                   [f"Listo, abriendo {x}", f"De una, parce, abriendo {x}", f"Dale, ya te abro {x}"])


def ok_fechar(l, x):
    return fala(l, [f"Fechei o {x}", f"Pronto, {x} fechado", f"Tchau, {x}"],
                   [f"Done, closed {x}", f"Bet, {x} is gone", f"Aight, {x} closed"],
                   [f"Listo, cerré {x}", f"Hecho, parce, {x} cerrado"])


def ok_curto(l):
    return fala(l, ["Fechou", "Feito", "Já é", "Pronto"], ["Bet", "Got you", "Done", "Say less"],
                   ["Listo", "Dale", "De una", "Hecho"])


def navegador_falado(frase):
    """'abre o insta no google chrome' -> 'chrome' (None se não falou navegador)."""
    for k in NAVEGADORES:
        if tem(frase, [k]):
            return NAVEGADORES[k]
    return None


def o_que_abrir(frase):
    """Tira 'abre', o navegador e enfeite: 'abre o g1 ponto com no chrome pra mim' -> 'g1 ponto com'."""
    f = " " + limpar(frase) + " "
    for k in sorted(NAVEGADORES, key=len, reverse=True):
        f = f.replace(f" {k} ", " ")
    for w in ABRIR + ["no", "na", "in", "on", "en", "pelo", "pela", "with", "using", "con", "o", "a", "the", "el", "la",
                      "um", "uma", "site", "do", "da", "pra", "mim", "me", "por", "favor", "please", "ai", "aqui", "porfa"]:
        f = f.replace(f" {w} ", " ").replace(f" {w} ", " ")
    return f.strip()


def endereco(texto):
    """'g1 ponto com' / 'g1 com br' -> 'https://g1.com.br'. Não parece site: None."""
    t = texto.replace(" ponto ", " ").replace(" dot ", " ").replace(" punto ", " ").split()
    fins = {"com", "br", "net", "org", "io", "gg", "tv", "dev", "app", "ai", "me", "co"}
    if len(t) >= 2 and t[-1] in fins:
        return "https://" + ".".join(t)
    return None


def abrir_site(frase, lingua, qual):
    """Abre o que ele falou no navegador `qual` (None = o padrão). Devolve a fala, ou None se não tinha site."""
    nome_nav = NOME_NAVEGADOR.get(qual or acoes.NAVEGADOR, "navegador")
    perfil, nome_perfil = perfil_falado(frase, qual or acoes.NAVEGADOR)
    resto = o_que_abrir(frase)
    if nome_perfil:                                # "no chrome do isaias espanhol": o nome não é o site
        resto = " ".join(w for w in resto.split() if w not in nome_perfil.split())
    _, site = achar_site(resto) if resto else (None, None)
    if site:
        abrir_no_navegador(site[1], qual, perfil)
        return ok_abrir(lingua, site[0]) if not qual else \
            fala(lingua, [f"Fechou, {site[0]} no {nome_nav}", f"Já é, abrindo o {site[0]} no {nome_nav}"],
                         [f"Bet, {site[0]} in {nome_nav}", f"Say less, opening {site[0]} in {nome_nav}"],
                         [f"Listo, {site[0]} en {nome_nav}", f"De una, abriendo {site[0]} en {nome_nav}"])
    if not qual:
        return None
    if not resto:                                  # "abre o chrome"
        abrir_no_navegador("", qual, perfil)
        return ok_abrir(lingua, nome_nav)
    url = endereco(resto)
    if url:
        abrir_no_navegador(url, qual, perfil)
        return ok_abrir(lingua, url.replace("https://", ""))
    abrir_no_navegador("https://www.google.com/search?q=" + acoes.urllib.parse.quote(resto), qual, perfil)
    return fala(lingua, f"Não conheço esse site, pesquisei {resto} no {nome_nav}",
                        f"Don't know that site, I searched {resto} in {nome_nav}",
                        f"No conozco ese sitio, busqué {resto} en {nome_nav}")


def pesquisar_e_falar(busca, lingua, ja_abriu):
    """Fala um "deixa eu ver" na hora, pesquisa e devolve a resposta. Busca falhou: abre no navegador."""
    navegador = NOME_NAVEGADOR.get(acoes.NAVEGADOR, "navegador")
    if not pesquisa.eh_clima(busca) and acoes._falar:
        acoes._falar(fala(lingua, ["Pera, deixa eu ver", "Só um segundo", "Deixa eu ver aqui"],
                                  ["Hold up, lemme check", "One sec", "Lemme look that up"],
                                  ["Déjame ver, parce", "Un segundo", "Ya te busco"]), lingua)
    r = pesquisa.responder(busca, lingua, log=lambda t: FEITO.append(t))
    if r:
        return r
    if not ja_abriu:
        pesquisar(busca)
    return fala(lingua, f"A busca não respondeu agora, abri no {navegador} pra você",
                        f"Search ain't responding right now, I pulled it up in {navegador}",
                        f"La búsqueda no respondió, te lo abrí en {navegador}")


def responder(frase, lingua):
    global esperando
    navegador = NOME_NAVEGADOR.get(acoes.NAVEGADOR, "navegador")

    # ---------- RESPOSTA DO "QUER CANCELAR?" (ouve sem precisar do "hey zaza") ----------
    resposta_desligar = esperando == "desligar" and len(frase.split()) <= 3 and \
        not tem(frase, ["timer", "temporizador", "alarme", "alarm"])   # resposta curta; o resto é outro pedido
    if esperando == "desligar":
        esperando = None
    if resposta_desligar:
        if tem(frase, ["sim", "cancela", "cancelar", "yes", "yeah", "yep", "si", "cancel", "para", "stop", "espera", "wait"]):
            cancelar_desligar()
            return fala(lingua, ["Cancelei, o PC fica ligado", "Fechou, não vou mais desligar"],
                                ["Bet, canceled", "Aight, PC stays on"], ["Listo, cancelado", "De una, no lo apago"])
        if tem(frase, ["nao", "no", "nope", "nah", "pode", "go ahead", "dale"]):
            return fala(lingua, "Fechou, falou", "Aight, peace", "Listo, chao")
        # falou outra coisa: segue o fluxo normal

    # ---------- DESLIGAR / REINICIAR O PC ----------
    # Só com "pc/computador" na frase, pra "desliga o timer" não apagar o PC.
    falou_pc = tem(frase, PC) or tem(frase, ["shutdown", "shut down", "reboot", "desligamento"])
    eh_timer = tem(frase, ["timer", "temporizador", "alarme", "alarm"])
    # com desligamento marcado, "cancela" sozinho já cancela; "stop"/"parar" sozinhos só calam a voz
    cancela_seco = tem(frase, ["cancela", "cancelar", "cancel", "aborta", "abortar"])
    if tem(frase, CANCELAR) and not eh_timer and \
       ((acoes.DESLIGA_PENDENTE and (cancela_seco or falou_pc)) or (falou_pc and tem(frase, DESLIGAR + REINICIAR))):
        if cancelar_desligar():
            return fala(lingua, ["Cancelei, o PC fica ligado", "Fechou, não vou mais desligar"],
                                ["Bet, shutdown canceled", "Aight, PC stays on"],
                                ["Listo, cancelé, el PC sigue prendido", "De una, ya no lo apago"])
        return fala(lingua, "Não tinha nada marcado pra desligar", "Nothing was set to shut down", "No había nada para apagar")

    if falou_pc and tem(frase, DESLIGAR + REINICIAR):
        reiniciar = tem(frase, REINICIAR)
        seg = achar_tempo(frase)
        desligar_pc(seg or 15, reiniciar)
        if seg:
            t = {k: tempo_falado(seg, k) for k in ("pt", "en", "es")}
            if reiniciar:
                return fala(lingua, f"Fechou, o PC reinicia daqui {t['pt']}", f"Bet, PC restarts in {t['en']}",
                                    f"Listo, el PC se reinicia en {t['es']}")
            return fala(lingua, f"Fechou, o PC desliga daqui {t['pt']}", f"Bet, PC shuts down in {t['en']}",
                                f"Listo, el PC se apaga en {t['es']}")
        esperando = "desligar"         # termina com "?": ele ouve o "cancela" sem o "hey zaza"
        if reiniciar:
            return fala(lingua, "Reiniciando em 15 segundos. Quer cancelar?",
                                "Restarting in 15 seconds. Wanna cancel?",
                                "Reinicio en 15 segundos. ¿Quieres cancelar?")
        return fala(lingua, "Desligando em 15 segundos. Quer cancelar?",
                            "Shutting down in 15 seconds. Wanna cancel?",
                            "Apago en 15 segundos. ¿Quieres cancelar?")

    # ---------- TIMER (vem antes porque "para o timer" tem "para") ----------
    pergunta_timer, esperando = esperando == "timer", None

    if tem(frase, ["timer", "temporizador", "alarme", "alarm"]) and \
       tem(frase, ["para", "parar", "stop", "cancela", "cancelar", "cancel", "desliga", "apaga", "deten", "quita"]):
        if cancelar_timers():
            return fala(lingua, ["Timer cancelado", "Fechou, cancelei o timer"],
                                ["Bet, timer's off", "Timer canceled"], ["Listo, cancelé el temporizador"])
        return fala(lingua, "Não tem timer rodando", "No timer running, my boy", "No hay temporizador, parce")

    if pergunta_timer or tem(frase, ["timer", "timing", "temporizador", "me lembra", "me avisa",
                                     "remind me", "recuerdame", "avisame"]):
        segundos = achar_tempo(frase)
        if segundos:
            timer(segundos, fala(lingua, ["Ó, deu o tempo!", "Zaza, acabou o tempo!"],
                                         ["Yo, time's up!", "Ayo, timer's done!"],
                                         ["¡Parce, se acabó el tiempo!", "¡Oye, ya es la hora!"]), lingua)
            t = {k: tempo_falado(segundos, k) for k in ("pt", "en", "es")}
            return fala(lingua, [f"Fechou, timer de {t['pt']}", f"Tá marcado, {t['pt']}"],
                                [f"Bet, I'll get it for ya. {t['en']} on the clock", f"Say less, {t['en']} timer"],
                                [f"De una, temporizador de {t['es']}", f"Listo, parce, {t['es']}"])
        if not pergunta_timer:
            esperando = "timer"          # a próxima fala vira a resposta, sem precisar do "hey zaza"
            return fala(lingua, "De quanto tempo?", "For how long?", "¿De cuánto tiempo?")

    # ---------- ABRIR ----------
    if tem(frase, ABRIR):
        # "abre o instagram no chrome": falou o navegador, abre nele (site, endereço ou pesquisa)
        qual = navegador_falado(frase)
        if qual:
            return abrir_site(frase, lingua, qual)

        if tem(frase, ["cs", "counter", "csgo", "cs2", "counter strike"]):
            abrir("steam://rungameid/730")
            return ok_abrir(lingua, "CS")

        if tem(frase, ["youtube"]):
            abrir_no_navegador("https://www.youtube.com")
            return ok_abrir(lingua, "YouTube")

        if tem(frase, ["spotify"]):
            abrir("spotify:")
            return ok_abrir(lingua, "Spotify")

        if tem(frase, ["discord"]):
            abrir("discord://")
            return ok_abrir(lingua, "Discord")

        if tem(frase, ["brave"]):
            abrir_no_navegador("", "brave")
            return ok_abrir(lingua, "Brave")

        if tem(frase, ["chrome"]):
            abrir_no_navegador("", "chrome")
            return ok_abrir(lingua, "Chrome")

        if tem(frase, ["navegador", "browser", "internet"]):
            abrir_no_navegador("")
            return ok_abrir(lingua, navegador)

        # site conhecido sem app ("abre o instagram") -> navegador padrão
        chave, _ = achar_site(o_que_abrir(frase))
        if chave and chave not in SITES_COM_APP:
            return abrir_site(frase, lingua, None)

        # qualquer outro programa do menu Iniciar ("abre o obs", "abre o premiere")
        resto = depois_de(frase, ABRIR)
        if resto:
            nome = programas.abrir(resto)
            if nome:
                return ok_abrir(lingua, nome)
            if chave:                                   # tem site mas não tem o app ("abre o netflix")
                return abrir_site(frase, lingua, None)
            r = programas._pedido(resto)
            return fala(lingua, f"Não achei {r} no PC", f"Couldn't find {r} on this PC", f"No encontré {r} en el PC")

    # ---------- FECHAR ----------
    if tem(frase, FECHAR):
        fixos = {"brave": ("brave.exe", "Brave"), "chrome": ("chrome.exe", "Chrome"), "spotify": ("Spotify.exe", "Spotify"),
                 "discord": ("Discord.exe", "Discord"), "cs": ("cs2.exe", "CS"), "counter": ("cs2.exe", "CS"),
                 "edge": ("msedge.exe", "Edge")}
        for palavra, (exe, nome) in fixos.items():
            if tem(frase, [palavra]):
                fechar(exe)
                return ok_fechar(lingua, nome)
        if tem(frase, ["navegador", "browser"]):
            fechar({"brave": "brave.exe", "chrome": "chrome.exe", "edge": "msedge.exe"}.get(acoes.NAVEGADOR, "brave.exe"))
            return ok_fechar(lingua, navegador)
        resto = depois_de(frase, FECHAR)
        if resto:
            nome = programas.fechar(resto)
            if nome:
                return ok_fechar(lingua, nome)
            r = programas._pedido(resto)
            return fala(lingua, f"Não achei {r} aberto", f"{r} ain't open", f"{r} no está abierto")

    # ---------- MÍDIA ----------
    if tem(frase, ["mudo", "mute", "silencia", "silenciar", "unmute", "desmuta"]):
        mudo()
        return ok_curto(lingua)

    if tem(frase, ["aumenta", "sobe", "volume up", "louder", "turn it up", "sube", "subele"]):
        volume_mais()
        return fala(lingua, ["Aumentei", "Subindo o som"], ["Turned it up", "Bet, louder"], ["Subido, parce", "Listo, más duro"])

    if tem(frase, ["abaixa", "diminui", "volume down", "lower", "turn it down", "baja", "bajale"]):
        volume_menos()
        return fala(lingua, ["Abaixei", "Baixando"], ["Turned it down", "Got you, quieter"], ["Listo, más bajito", "Bajado"])

    if tem(frase, ["proxima", "next", "skip", "pula", "siguiente"]):
        proxima()
        return fala(lingua, ["Próxima", "Pulando"], ["Skipped", "Next one"], ["Siguiente", "Listo, la otra"])

    if tem(frase, ["anterior", "previous", "volta a musica", "go back"]):
        anterior()
        return ok_curto(lingua)

    if tem(frase, ["pausa", "pause", "play", "continua", "resume", "despausa"]):
        play_pause()
        return ok_curto(lingua)

    # ---------- PESQUISA (fala a resposta e abre no navegador) ----------
    busca = depois_de(frase, ["pesquisa no google", "pesquisa", "procura", "search google for", "google",
                              "search for", "look up", "busca en google", "busca"])
    if busca:
        if acoes.CONFIG.get("pesquisa_abre_navegador", True):
            threading.Thread(target=pesquisar, args=(busca,), daemon=True).start()
        return pesquisar_e_falar(busca, lingua, ja_abriu=acoes.CONFIG.get("pesquisa_abre_navegador", True))

    # ---------- HORA ----------
    if tem(frase, ["que horas", "what time", "que hora"]):
        return hora_falada(lingua)

    # ---------- PARAR ----------
    if tem(frase, ["para", "parar", "stop", "cala", "silencio", "chega", "cancela", "deja", "nevermind", "never mind"]):
        return None

    # ---------- PERGUNTA SOLTA ("quem ganhou a copa de 2022") ----------
    if any(frase.startswith(p + " ") for p in PERGUNTA) or tem(frase, ["clima", "weather", "temperatura"]):
        return pesquisar_e_falar(frase, lingua, ja_abriu=False)

    # Nada bateu (termina com ? = ele já fica ouvindo de novo)
    return fala(lingua, ["Não peguei essa, fala de novo?", "Hmm, não entendi. Repete?"],
                        ["My bad, didn't catch that. Come again?", "Huh? Say that again?"],
                        ["Perdón, no te entendí. ¿Repites?", "¿Cómo así? ¿Otra vez?"])
